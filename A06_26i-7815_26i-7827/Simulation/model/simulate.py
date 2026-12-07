"""Closed-loop simulation: controller (policy) versus dirtying (adversary).

The policy receives an Observation that contains only the present state and the past:
the realized new dirty pages of past steps. It cannot see future dirtying, and the API
enforces that.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .state import Instance, VMState, check_invariants, initial_states, objective, step
from .uncertainty import check_deltas


@dataclass(frozen=True)
class Observation:
    t: int
    instance: Instance
    states: tuple            # VMState per VM at the start of step t
    history: tuple           # realized new dirty pages per past step: tuple of tuples
    sent_history: tuple      # pages actually sent per past step
    thetas: tuple | None = None  # stop-time mode: downtime thresholds (pages); None = fixed horizon
    stopped: tuple = ()          # stop-time mode: True for VMs already stopped and copied

    @property
    def residuals(self):
        return tuple(s.residual for s in self.states)

    @property
    def active_residuals(self):
        """Residuals, with 0 for VMs that are already stopped (they need no bandwidth)."""
        if not self.stopped:
            return self.residuals
        return tuple(0 if d else s.residual for s, d in zip(self.states, self.stopped))

    @property
    def active(self):
        return tuple(not d for d in self.stopped) if self.stopped else (True,) * self.instance.n

    @property
    def steps_left(self):
        return self.instance.horizon - self.t


@dataclass
class Trajectory:
    instance: Instance
    policy: str
    adversary: str
    allocations: list = field(default_factory=list)
    deltas: list = field(default_factory=list)
    realized: list = field(default_factory=list)
    states: list = field(default_factory=list)   # states[0] is the initial state

    @property
    def final(self):
        return self.states[-1]

    def value(self, kind="max"):
        return objective(self.final, kind)

    def wasted_bandwidth(self):
        """Allocated but unused pages (an allocation larger than the residual)."""
        total = 0
        for alloc, s in zip(self.allocations, self.states[:-1]):
            total += sum(max(0, b - st.residual) for b, st in zip(alloc, s))
        return total


@dataclass
class StopTrajectory(Trajectory):
    thetas: tuple = ()
    completion: list = field(default_factory=list)  # step at which each VM stopped; horizon+1 = never
    converged: list = field(default_factory=list)
    wasted: int = 0                                 # bandwidth given to already-stopped VMs

    @property
    def makespan(self):
        return max(self.completion)

    @property
    def sum_completion(self):
        return sum(self.completion)


def run_stop(inst: Instance, thetas, policy, adversary, check: bool = True) -> StopTrajectory:
    """Stop-time semantics (solvers/stopping.py has the same rules):
    at the start of step t, every VM with residual <= theta_i is stopped and copied.
    Its completion time is t, it is frozen (no transfer, no dirtying), and any
    bandwidth the policy still gives it is counted as wasted. A VM not stopped by the
    horizon gets completion horizon + 1 and converged = False."""
    thetas = tuple(thetas)
    states = initial_states(inst)
    policy.reset(inst)
    adversary.reset(inst)
    traj = StopTrajectory(inst, policy.name, adversary.name, states=[states], thetas=thetas)
    completion = [None] * inst.n
    used, history, sent_hist = 0, [], []
    for t in range(inst.horizon + 1):
        done = tuple(s.residual <= th for s, th in zip(states, thetas))
        for i, d in enumerate(done):
            if d and completion[i] is None:
                completion[i] = t
        if all(done) or t == inst.horizon:
            break
        obs = Observation(t, inst, states, tuple(history), tuple(sent_hist), thetas, done)
        alloc = list(policy.allocate(obs))
        if len(alloc) != inst.n or sum(alloc) > inst.bandwidth or any(
                not isinstance(b, int) or b < 0 for b in alloc):
            raise ValueError(f"illegal allocation {alloc}")
        traj.wasted += sum(b for b, d in zip(alloc, done) if d)
        alloc = tuple(0 if d else b for b, d in zip(alloc, done))
        deltas = list(adversary.choose(obs, alloc, used))
        deltas = tuple(vm.d_min if d else x for vm, d, x in zip(inst.vms, done, deltas))
        used = check_deltas(inst, deltas, used)
        new_states, realized, sent = step(inst, states, alloc, deltas)
        states = tuple(old if d else new for old, new, d in zip(states, new_states, done))
        realized = tuple(0 if d else r for r, d in zip(realized, done))
        if check:
            check_invariants(inst, states)
        history.append(realized)
        sent_hist.append(sent)
        traj.allocations.append(alloc)
        traj.deltas.append(deltas)
        traj.realized.append(realized)
        traj.states.append(states)
    traj.converged = [c is not None for c in completion]
    traj.completion = [inst.horizon + 1 if c is None else c for c in completion]
    return traj


def run(inst: Instance, policy, adversary, check: bool = True) -> Trajectory:
    states = initial_states(inst)
    policy.reset(inst)
    adversary.reset(inst)
    traj = Trajectory(inst, policy.name, adversary.name, states=[states])
    used = 0
    history, sent_hist = [], []
    for t in range(inst.horizon):
        obs = Observation(t, inst, states, tuple(history), tuple(sent_hist))
        alloc = tuple(policy.allocate(obs))
        deltas = tuple(adversary.choose(obs, alloc, used))
        used = check_deltas(inst, deltas, used)
        states, realized, sent = step(inst, states, alloc, deltas)
        if check:
            check_invariants(inst, states)
        history.append(realized)
        sent_hist.append(sent)
        traj.allocations.append(alloc)
        traj.deltas.append(deltas)
        traj.realized.append(realized)
        traj.states.append(states)
    return traj
