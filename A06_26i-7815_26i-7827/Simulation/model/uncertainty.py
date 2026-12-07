"""Uncertainty sets for dirtying, and adversaries that pick dirtying within them.

Box set:       d_min,i <= delta_i(t) <= d_max,i, independently for each VM and step.
Budgeted set:  the box constraint, plus
               sum over i and t of (delta_i(t) - d_min,i) <= Gamma.
               Bursts above d_min share one budget across VMs and time, so the
               adversary cannot make every VM burst all the time.

The budget is charged on the delta the adversary *chooses*. The controller only
observes the *realized* new dirty pages, which can be smaller because of the WWS cap.
policies.base.remaining_budget_upper() therefore gives a conservative (upper) estimate
of the budget left.
"""
from __future__ import annotations

import random
from itertools import product


def excess(inst, deltas) -> int:
    return sum(d - vm.d_min for vm, d in zip(inst.vms, deltas))


def budget_left(inst, used: int):
    return None if inst.budget is None else inst.budget - used


def check_deltas(inst, deltas, used: int) -> int:
    """Check that deltas lie in the uncertainty set given the budget used so far.
    Returns the new budget used."""
    if len(deltas) != inst.n:
        raise ValueError(f"expected {inst.n} deltas, got {len(deltas)}")
    for vm, d in zip(inst.vms, deltas):
        if not (isinstance(d, int) and vm.d_min <= d <= vm.d_max):
            raise ValueError(f"{vm.name}: delta {d!r} outside [{vm.d_min}, {vm.d_max}]")
    new_used = used + excess(inst, deltas)
    if inst.budget is not None and new_used > inst.budget:
        raise ValueError(f"burst budget exceeded: {new_used} > {inst.budget}")
    return new_used


def enumerate_deltas(inst, used: int):
    """All delta vectors allowed in the current step (for exact solvers, small instances only)."""
    left = budget_left(inst, used)
    for d in product(*(range(vm.d_min, vm.d_max + 1) for vm in inst.vms)):
        if left is None or excess(inst, d) <= left:
            yield d


class Adversary:
    name = "adversary"

    def reset(self, inst):
        self.inst = inst

    def choose(self, obs, alloc, used: int):
        raise NotImplementedError


class FixedSequence(Adversary):
    """Replays a given delta sequence: one tuple per step."""
    name = "fixed"

    def __init__(self, seq):
        self.seq = [tuple(d) for d in seq]

    def choose(self, obs, alloc, used):
        return self.seq[obs.t]


def _clip_to_budget(inst, wanted_excess, used):
    """Grant burst excess in VM index order until the budget runs out."""
    left = budget_left(inst, used)
    out = []
    for vm, e in zip(inst.vms, wanted_excess):
        if left is not None:
            e = min(e, left)
            left -= e
        out.append(vm.d_min + e)
    return tuple(out)


class GreedyMax(Adversary):
    """Always d_max (box). With a budget: d_max until the budget runs out."""
    name = "greedy_max"

    def choose(self, obs, alloc, used):
        return _clip_to_budget(self.inst, [vm.d_max - vm.d_min for vm in self.inst.vms], used)


class RandomAdversary(Adversary):
    """Uniform excess in [0, d_max - d_min] per VM and step, clipped to the budget.
    It ignores the allocation, so every policy sees the same sequence for the same seed
    (paired comparison)."""
    name = "random"

    def __init__(self, seed: int):
        self.seed = seed

    def reset(self, inst):
        super().reset(inst)
        self.rng = random.Random(self.seed)

    def choose(self, obs, alloc, used):
        want = [self.rng.randint(0, vm.d_max - vm.d_min) for vm in self.inst.vms]
        return _clip_to_budget(self.inst, want, used)


class EndBurst(Adversary):
    """Holds the burst budget back and spends it as late as possible, so the controller
    has no time to react before stop-and-copy. Each step it bursts only the part of the
    budget that would not fit into the remaining steps, giving it first to the VMs with
    the widest [d_min, d_max] range. With a box set this is the same as always d_max."""
    name = "end_burst"

    def choose(self, obs, alloc, used):
        inst = self.inst
        widths = [vm.d_max - vm.d_min for vm in inst.vms]
        left = budget_left(inst, used)
        if left is None:
            return tuple(vm.d_max for vm in inst.vms)
        per_step = sum(widths)
        later = (inst.horizon - obs.t - 1) * per_step
        spend = max(0, min(per_step, left - later))
        out = [vm.d_min for vm in inst.vms]
        for i in sorted(range(inst.n), key=lambda i: (-widths[i], i)):
            e = min(widths[i], spend)
            out[i] += e
            spend -= e
        return tuple(out)


class LateBurst(Adversary):
    """d_min everywhere, except VM `vm_index`, which bursts at d_max from step `start`
    (the brief's 'VM 2 experiences a subsequent burst')."""
    name = "late_burst"

    def __init__(self, vm_index: int, start: int):
        self.vm_index, self.start = vm_index, start

    def choose(self, obs, alloc, used):
        want = [0] * self.inst.n
        if obs.t >= self.start:
            vm = self.inst.vms[self.vm_index]
            want[self.vm_index] = vm.d_max - vm.d_min
        return _clip_to_budget(self.inst, want, used)
