"""OUR CONTRIBUTION: robust critical-first allocation for stop-time migration (RCF), v2.

Setting (stop-time formulation, model.simulate.run_stop): VM i stops at the start of a
step once its residual is <= theta_i; its bandwidth is then freed. The objective is the
worst-case makespan (last stop time) under budgeted uncertainty: each step the
adversary picks delta_i in [d_min_i, d_max_i] with total excess sum(delta - d_min) <= Gamma.

Rule, applied every step to the VMs that are still running:

  1. Remaining budget. G = upper bound on the adversary's unspent budget, computed
     from the dirtying observed so far (policies.base.remaining_budget_upper).
  2. Finish need. need_i = the smallest b_i that guarantees VM i stops next step even
     if the adversary puts min(d_max_i, d_min_i + G) on it. It is None if no b_i can.
  3. Robust standalone time. tau_i = the number of steps VM i would need alone on the
     whole link if the adversary front-loaded its remaining budget onto it (as much
     excess per step as the width allows).
  4. If every running VM can be guaranteed to stop and the needs fit in B, give each
     VM exactly its need. Everyone stops next step.
  5. Otherwise serve the VMs in priority order, each up to its residual, in two passes.
     The first pass gives pages only where they lower the residual even under minimum
     dirtying. The second pass hands out anything left, so the rule is work-conserving.
     The priority order is lexicographic:
       a. closed last: a VM that has not started (nothing sent yet) and is not a
          hostage waits behind every open VM;
       b. commit: last step's lead VM first;
       c. larger tau_i;
       d. hostage first: worst one-step dirt min(d_max_i, d_min_i + G) > theta_i;
       e. larger d_min_i, then larger excess residual R_i - theta_i, then index.

Why:
  * Every started VM re-dirties its sent working-set pages every step until it stops,
    while an unstarted VM costs nothing. So the rule keeps as few VMs open as it can
    (a and b), which minimizes re-sent pages. v1 ordered by tau alone. At calibrated
    scale this kept all three VMs open for about 115 s, because longest-first
    equalizes progress. It re-sent 152k pages, against 101k for the proportional rule,
    and lost to it on makespan.
  * Hostages are the exception to (a): the adversary can keep a hostage above its
    threshold while budget remains. Opening it early forces the burst out while there
    is still time to recover. On the hand-worked case in tests/test_stopping.py
    (online optimum 4, best fixed plan 5), committing without this exception gives 5.
  * tau (c) picks the lead VM: it accounts for dirtying and for the remaining budget.
  * Step 4: when everything can finish now, guaranteed-finish packing beats
    longest-first, which may overserve one VM and leave another one burst short.
  * Useful-pages pass (step 5): added after X4 instance 387, where giving a leftover
    page to a VM whose single page is re-dirtied every step wasted it.

Evidence. Exact worst case vs the online minimax optimum on tiny instances (2-3 VMs,
T=5, Gamma 1..3; design seeds), and the worst makespan (s) over the heuristic
adversaries at calibrated scale (configs/x5_calibrated.json, theta = 2457 pages):

                         tiny: seed 2   seed 7   seed 11  | calibrated, Gamma = 2% / 5% / 20%
    v2 (this rule)              286      295      285     |  103 / 107 / 124
    v1 (tau first)              286      293      286     |  114 / 116 / 127
    proportional                240      259      246     |  107 / 110 / 127

v2 has one 2-step gap on seed 2 (v1 had none on these sets).

Known miss (X4 instance 387, 5 vs the optimum 4): at t=0 the optimum sends a small
hostage's unsent pages so that it would stop next step under minimum dirtying, which
forces the adversary to burn budget early. A "force" rule fixes it but loses 9-13
instances per 300 elsewhere. The move needs lookahead that this one-step rule lacks.

Held-out protocol: seeds 2, 7, 11 (tiny), 2024 and 99 (X4 checks) and the calibrated
scenario informed the design. v1 was held out on seed 777 (391/400). v2 is held out
on seed 31415 (X4), chosen after v2 was frozen and run once: optimal in 387/400, mean
gap 0.035, max gap 2 (12 instances 1 step off, 1 instance 2 steps off). In 273 of the 400
instances the optimum itself does not finish (T+1), which a failing policy matches
trivially. Restricted to the 127 where it finishes, v2 is optimal in 114 (90%), against
65 for the best baseline (VMbuddies-like). On X4's seed 2024
v2 scores 384 vs v1's 387. That is the small price on tiny instances for the
large-scale gain (X5S: the lowest worst-case makespan of all policies at every finite
Gamma). A worst-case bound is not proved yet.

Cost per step: O(n * (T + log R)) model evaluations, where n is the number of VMs.
"""
from __future__ import annotations

from model.state import apply_dirtying, transfer

from .base import Policy, remaining_budget_upper


def worst_dirt(vm, gamma_left):
    """Largest dirtying the adversary can still put on this VM in one step."""
    return vm.d_max if gamma_left is None else min(vm.d_max, vm.d_min + gamma_left)


def started(vm, state):
    """True once any page of the VM has been sent (only sent pages can be re-dirtied)."""
    return state.unsent < vm.memory or state.dirty > 0


def post_residual(inst, vm, state, b, dirt):
    """Residual after one step with b pages sent and `dirt` pages dirtied."""
    s1, _ = transfer(state, b)
    s2, _ = apply_dirtying(vm, s1, dirt, inst.wws_order)
    return s2.residual


def finish_need(inst, vm, state, theta, gamma_left):
    """Smallest b that guarantees residual <= theta after one step against any allowed
    dirtying; None if even b = residual cannot guarantee it. The post-step residual
    is non-increasing in b, so a binary search is valid."""
    dw = worst_dirt(vm, gamma_left)

    def ok(b):
        s1, _ = transfer(state, b)
        s2, _ = apply_dirtying(vm, s1, dw, inst.wws_order)
        return s2.residual <= theta

    if not ok(state.residual):
        return None
    lo, hi = 0, state.residual
    while lo < hi:
        mid = (lo + hi) // 2
        if ok(mid):
            hi = mid
        else:
            lo = mid + 1
    return lo


def robust_time(inst, vm, state, theta, bandwidth, gamma_left, cap):
    """Steps this VM alone on the full link needs to reach residual <= theta when the
    adversary front-loads its remaining budget onto it. Returns cap if it cannot get
    there within cap steps, or if it gets stuck."""
    left = gamma_left
    s, t = state, 0
    while s.residual > theta and t < cap:
        e = (vm.d_max - vm.d_min) if left is None else min(vm.d_max - vm.d_min, left)
        prev = s
        s, _ = transfer(s, bandwidth)
        s, _ = apply_dirtying(vm, s, vm.d_min + e, inst.wws_order)
        if left is not None:
            left -= e
        t += 1
        if s == prev and (left is None or e == 0):
            return cap  # a fixed point above theta: never stops
    return t


class Ours(Policy):
    name = "ours"

    def __init__(self):
        self.last = None

    def reset(self, inst):
        super().reset(inst)
        self.last = None

    def allocate(self, obs):
        inst = obs.instance
        if obs.thetas is None:
            raise ValueError("Ours is a stop-time policy: run it with model.simulate.run_stop")
        res = obs.active_residuals
        act = [i for i in range(inst.n) if res[i] > 0]
        alloc = [0] * inst.n
        if not act:
            return alloc
        g = remaining_budget_upper(obs)
        cap = obs.steps_left + 1
        tau = {i: robust_time(inst, inst.vms[i], obs.states[i], obs.thetas[i],
                              inst.bandwidth, g, cap) for i in act}
        hostage = {i: worst_dirt(inst.vms[i], g) > obs.thetas[i] for i in act}
        opened = {i: started(inst.vms[i], obs.states[i]) for i in act}
        order = sorted(act, key=lambda i: (not (opened[i] or hostage[i]), i != self.last,
                                           -tau[i], -hostage[i], -inst.vms[i].d_min,
                                           -(res[i] - obs.thetas[i]), i))
        self.last = order[0]
        needs = {i: finish_need(inst, inst.vms[i], obs.states[i], obs.thetas[i], g)
                 for i in act}
        left = inst.bandwidth
        if all(needs[i] is not None for i in act) and sum(needs.values()) <= left:
            for i in act:                      # step 4: everyone can be guaranteed to stop
                alloc[i] = needs[i]
            left -= sum(needs.values())
        later = []                             # step 5 (and leftover after step 4)
        for i in order:                        # first pass: only pages that make progress
            vm, st = inst.vms[i], obs.states[i]
            extra = min(left, res[i] - alloc[i])
            if extra > 0 and (post_residual(inst, vm, st, alloc[i] + extra, vm.d_min)
                              < post_residual(inst, vm, st, alloc[i], vm.d_min)):
                alloc[i] += extra
                left -= extra
            else:
                later.append(i)
        for i in later:                        # second pass: keep the rule work-conserving
            extra = min(left, res[i] - alloc[i])
            alloc[i] += extra
            left -= extra
        return alloc
