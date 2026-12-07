"""Heuristic adversaries for the stop-time setting (model.simulate.run_stop).

They see the observation (including thetas and which VMs have stopped) and the
allocation for the current step, like every adversary here. They spend burst budget
only on VMs that are still running, because run_stop forces d_min on stopped VMs and
does not charge them.

These are heuristics: at scale they give an empirical worst case (a lower bound on
a policy's true worst case), not the exact one. On tiny instances, the exact worst case
comes from solvers.stopping.policy_worst_stop.

FrontLoad    d_max on every running VM until the budget is gone (stop-aware GreedyMax).
Blocker      spends nothing unless a running VM would stop after this step. Then it
             adds the smallest burst that keeps that VM above its threshold, cheapest
             VM first, while budget lasts ("target the finisher").
LastBlocker  like Blocker, but it only blocks when the step would otherwise finish the
             last running VM(s). It saves the whole budget to delay the final
             completion, which is what sets the makespan ("hold until last").
"""
from __future__ import annotations

from .state import apply_dirtying, transfer
from .uncertainty import Adversary, budget_left


def _post_residual(inst, i, state, b, dirt):
    s1, _ = transfer(state, b)
    s2, _ = apply_dirtying(inst.vms[i], s1, dirt, inst.wws_order)
    return s2.residual


def block_cost(inst, i, state, b, theta):
    """Smallest excess e (over d_min) that keeps VM i above theta after this step,
    0 if it does not stop anyway, None if no allowed burst can stop it from stopping.
    The post-step residual is non-decreasing in the dirtying, so a binary search is valid."""
    vm = inst.vms[i]
    above = lambda e: _post_residual(inst, i, state, b, vm.d_min + e) > theta
    if above(0):
        return 0
    if not above(vm.d_max - vm.d_min):
        return None
    lo, hi = 1, vm.d_max - vm.d_min
    while lo < hi:
        mid = (lo + hi) // 2
        if above(mid):
            hi = mid
        else:
            lo = mid + 1
    return lo


def _running(obs):
    return [i for i in range(obs.instance.n) if not (obs.stopped and obs.stopped[i])]


class FrontLoad(Adversary):
    name = "front_load"

    def choose(self, obs, alloc, used):
        inst = self.inst
        left = budget_left(inst, used)
        out = [vm.d_min for vm in inst.vms]
        for i in _running(obs):
            e = inst.vms[i].d_max - inst.vms[i].d_min
            if left is not None:
                e = min(e, left)
                left -= e
            out[i] += e
        return tuple(out)


class Blocker(Adversary):
    name = "blocker"
    only_last = False

    def choose(self, obs, alloc, used):
        inst = self.inst
        out = [vm.d_min for vm in inst.vms]
        run = _running(obs)
        costs = {i: block_cost(inst, i, obs.states[i], alloc[i], obs.thetas[i]) for i in run}
        stopping = [i for i in run if costs[i] is not None and costs[i] > 0]
        unblockable = [i for i in run if costs[i] is None]
        if self.only_last:
            # act only if every running VM stops this step unless blocked
            if len(stopping) + len(unblockable) < len(run) or not stopping:
                return tuple(out)
            stopping = [min(stopping, key=lambda i: (costs[i], i))]  # one survivor is enough
        left = budget_left(inst, used)
        for i in sorted(stopping, key=lambda i: (costs[i], i)):
            if left is not None and costs[i] > left:
                continue
            out[i] += costs[i]
            if left is not None:
                left -= costs[i]
        return tuple(out)


class LastBlocker(Blocker):
    name = "last_blocker"
    only_last = True
