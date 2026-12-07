"""Count-based model of concurrent pre-copy live migration over a shared link (A06).

Units: pages and unit time steps. Time is *modelled* time, not Python run time.

State of VM i
    unsent  U_i : pages never transferred yet (initially the whole memory M_i)
    dirty   D_i : pages already transferred at least once and written again since
    residual R_i = U_i + D_i (pages that would still have to be sent at stop-and-copy)

Order of events in step t (t = 0 .. T-1)
    1. The controller chooses integer b_i(t) >= 0 with sum_i b_i(t) <= B, using only
       the current state and the history of past steps.
    2. Transfer: VM i sends min(b_i, R_i) pages. Never-sent pages go first, in
       ascending address order, then dirty pages.
    3. Dirtying: the adversary chooses delta_i(t) within the uncertainty set (see
       uncertainty.py). delta_i is the number of distinct *sent-and-clean* pages of the
       writable working set (WWS) that the guest writes in this step. The realized
       number of new dirty pages is min(delta_i, clean WWS pages available). Writes to
       never-sent pages or to pages that are already dirty do not change the residual.

Physical meaning (see the brief: "ensure that the modeled state remains physically
meaningful"): D_i can never exceed the number of WWS pages already sent, so it never
exceeds W_i. This is the cap that GeoMig (Eq. 2) and the basic VMbuddies model
(Eqs. 1-5) do not have.

Assumption to state in the report: where the WWS lies in the address space determines
when its pages become re-dirtiable. wws_order = "first" puts the WWS at the lowest
addresses, so it is sent first and can be re-dirtied earliest (the conservative case).
"last" puts it at the highest addresses.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

WWS_ORDERS = ("first", "last")


def _is_nonneg_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


@dataclass(frozen=True)
class VMSpec:
    name: str
    memory: int  # M_i, pages
    wws: int     # W_i, pages, 0 <= W_i <= M_i
    d_min: int   # lower bound on delta_i per step
    d_max: int   # upper bound on delta_i per step

    def __post_init__(self):
        for f in ("memory", "wws", "d_min", "d_max"):
            if not _is_nonneg_int(getattr(self, f)):
                raise ValueError(f"{self.name}: {f} must be a non-negative int, got {getattr(self, f)!r}")
        if self.wws > self.memory:
            raise ValueError(f"{self.name}: wws ({self.wws}) > memory ({self.memory})")
        if self.d_min > self.d_max:
            raise ValueError(f"{self.name}: d_min ({self.d_min}) > d_max ({self.d_max})")


@dataclass(frozen=True)
class Instance:
    vms: tuple
    bandwidth: int              # B, pages per step, shared by all migrations
    horizon: int                # T, number of steps before stop-and-copy
    budget: int | None = None   # Gamma; None = box uncertainty
    wws_order: str = "first"

    def __post_init__(self):
        object.__setattr__(self, "vms", tuple(self.vms))
        if not self.vms:
            raise ValueError("instance needs at least one VM")
        if not _is_nonneg_int(self.bandwidth):
            raise ValueError(f"bandwidth must be a non-negative int, got {self.bandwidth!r}")
        if not _is_nonneg_int(self.horizon):
            raise ValueError(f"horizon must be a non-negative int, got {self.horizon!r}")
        if self.budget is not None and not _is_nonneg_int(self.budget):
            raise ValueError(f"budget must be None or a non-negative int, got {self.budget!r}")
        if self.wws_order not in WWS_ORDERS:
            raise ValueError(f"wws_order must be one of {WWS_ORDERS}")

    @property
    def n(self) -> int:
        return len(self.vms)


@dataclass(frozen=True)
class VMState:
    unsent: int
    dirty: int

    @property
    def residual(self) -> int:
        return self.unsent + self.dirty


def initial_states(inst: Instance) -> tuple:
    return tuple(VMState(vm.memory, 0) for vm in inst.vms)


def sent_wws(vm: VMSpec, unsent: int, order: str) -> int:
    """Number of WWS pages that have been transferred at least once."""
    sent = vm.memory - unsent  # pages are sent in ascending address order
    if order == "first":
        return min(vm.wws, sent)
    return max(0, sent - (vm.memory - vm.wws))


def clean_available(vm: VMSpec, s: VMState, order: str) -> int:
    """WWS pages that are sent and currently clean, i.e. the pages that can become dirty."""
    return sent_wws(vm, s.unsent, order) - s.dirty


def transfer(s: VMState, b: int):
    """Send up to b pages: never-sent pages first, then dirty ones. Returns (state, pages sent)."""
    from_unsent = min(b, s.unsent)
    from_dirty = min(b - from_unsent, s.dirty)
    return VMState(s.unsent - from_unsent, s.dirty - from_dirty), from_unsent + from_dirty


def apply_dirtying(vm: VMSpec, s: VMState, delta: int, order: str):
    """Guest writes delta distinct clean WWS pages (capped). Returns (state, realized new dirty)."""
    new = min(delta, clean_available(vm, s, order))
    return VMState(s.unsent, s.dirty + new), new


def validate_allocation(inst: Instance, alloc: Sequence[int]) -> None:
    if len(alloc) != inst.n:
        raise ValueError(f"allocation has {len(alloc)} entries, expected {inst.n}")
    for b in alloc:
        if not _is_nonneg_int(b):
            raise ValueError(f"allocation entries must be non-negative ints, got {b!r}")
    if sum(alloc) > inst.bandwidth:
        raise ValueError(f"allocation {tuple(alloc)} exceeds bandwidth {inst.bandwidth}")


def step(inst: Instance, states: Sequence[VMState], alloc: Sequence[int], deltas: Sequence[int]):
    """One time step. Returns (new_states, realized_new_dirty, pages_sent).

    This checks that the allocation is legal. Whether the deltas lie in the
    uncertainty set is checked by the caller (simulate.run / the solvers), because
    the budget depends on history.
    """
    validate_allocation(inst, alloc)
    if len(deltas) != inst.n or not all(_is_nonneg_int(d) for d in deltas):
        raise ValueError(f"deltas must be {inst.n} non-negative ints, got {tuple(deltas)!r}")
    new_states, realized, sent = [], [], []
    for vm, s, b, d in zip(inst.vms, states, alloc, deltas):
        s1, snt = transfer(s, b)
        s2, nw = apply_dirtying(vm, s1, d, inst.wws_order)
        new_states.append(s2)
        realized.append(nw)
        sent.append(snt)
    return tuple(new_states), tuple(realized), tuple(sent)


def check_invariants(inst: Instance, states: Sequence[VMState]) -> None:
    """Raise AssertionError if the state is not physically meaningful."""
    for vm, s in zip(inst.vms, states):
        if not (0 <= s.unsent <= vm.memory):
            raise AssertionError(f"{vm.name}: unsent={s.unsent} outside [0, {vm.memory}]")
        sw = sent_wws(vm, s.unsent, inst.wws_order)
        if not (0 <= s.dirty <= sw):
            raise AssertionError(f"{vm.name}: dirty={s.dirty} outside [0, sent WWS={sw}]")
        if sw > vm.wws:
            raise AssertionError(f"{vm.name}: sent WWS {sw} > WWS {vm.wws}")


def objective(states: Sequence[VMState], kind: str = "max") -> int:
    """Residual pages at stop-and-copy: worst VM ('max') or total ('sum')."""
    r = [s.residual for s in states]
    if kind == "max":
        return max(r)
    if kind == "sum":
        return sum(r)
    raise ValueError(f"unknown objective {kind!r}")
