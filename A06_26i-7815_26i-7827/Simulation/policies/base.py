"""Policy interface and shared helpers."""
from __future__ import annotations

from model.state import apply_dirtying, transfer


class Policy:
    name = "policy"

    def reset(self, inst):
        self.inst = inst

    def allocate(self, obs):
        """Return a list of non-negative ints, one per VM, summing to <= bandwidth."""
        raise NotImplementedError


def water_fill(caps, total, weights=None):
    """Integer split of `total` across entries, roughly proportional to `weights`,
    with entry i <= caps[i]. Hands out min(total, sum(caps)) pages in all (work-conserving)."""
    n = len(caps)
    alloc = [0] * n
    weights = [1] * n if weights is None else list(weights)
    remaining = min(total, sum(caps))
    active = [i for i in range(n) if caps[i] > 0 and weights[i] > 0]
    while remaining > 0 and active:
        wsum = sum(weights[i] for i in active)
        progress = 0
        for i in active:
            give = min(remaining * weights[i] // wsum, caps[i] - alloc[i])
            alloc[i] += give
            progress += give
        remaining -= progress
        active = [i for i in active if alloc[i] < caps[i]]
        if progress == 0:  # leftover smaller than one share: one page at a time
            for i in sorted(active, key=lambda i: (-weights[i], i)):
                if remaining == 0:
                    break
                alloc[i] += 1
                remaining -= 1
            active = [i for i in active if alloc[i] < caps[i]]
    for i in range(n):  # entries with weight 0 that still have capacity
        if remaining == 0:
            break
        give = min(remaining, caps[i] - alloc[i])
        alloc[i] += give
        remaining -= give
    return alloc


def project_residual(vm, state, b, steps, delta, order):
    """Residual of one VM after `steps` steps with constant allocation b and constant dirtying delta."""
    s = state
    for _ in range(steps):
        s, _ = transfer(s, b)
        s, _ = apply_dirtying(vm, s, delta, order)
    return s.residual


def min_max_constant_split(vms, states, bandwidth, steps, deltas, order):
    """Constant split b minimizing max_i projected residual, assuming VM i dirties
    deltas[i] every step for `steps` steps. Binary search on the target residual, then
    the smallest b_i meeting it for each VM. Leftover bandwidth is shared equally.
    Assumes the projected residual is non-increasing in b_i; tests/test_policies.py
    checks the result against brute force on small instances."""
    n = len(vms)
    proj = lambda i, b: project_residual(vms[i], states[i], b, steps, deltas[i], order)

    def need(i, r):
        if proj(i, bandwidth) > r:
            return None
        lo, hi = 0, bandwidth
        while lo < hi:
            mid = (lo + hi) // 2
            if proj(i, mid) <= r:
                hi = mid
            else:
                lo = mid + 1
        return lo

    def feasible(r):
        needs = [need(i, r) for i in range(n)]
        if any(x is None for x in needs) or sum(needs) > bandwidth:
            return None
        return needs

    lo_r = 0
    hi_r = max(proj(i, bandwidth) for i in range(n))
    # Raise the target until it is feasible (needed when sum of needs exceeds B).
    while feasible(hi_r) is None:
        hi_r = max(1, hi_r * 2)
    while lo_r < hi_r:
        mid = (lo_r + hi_r) // 2
        if feasible(mid) is not None:
            hi_r = mid
        else:
            lo_r = mid + 1
    split = feasible(hi_r)
    extra = water_fill([bandwidth] * n, bandwidth - sum(split))
    return [a + e for a, e in zip(split, extra)]


def remaining_budget_upper(obs):
    """Upper bound on the burst budget the adversary has left (None for a box set).
    Conservative, because the budget is charged on chosen deltas and we only see
    realized (possibly capped) ones."""
    inst = obs.instance
    if inst.budget is None:
        return None
    spent_lb = sum(max(0, r - vm.d_min) for step in obs.history for vm, r in zip(inst.vms, step))
    return max(0, inst.budget - spent_lb)


def work_conserving(alloc, residuals, bandwidth, weights=None):
    """Cap each entry at the VM's residual and give the freed bandwidth to VMs that can still use it."""
    base = [min(a, r) for a, r in zip(alloc, residuals)]
    extra = water_fill([r - b for r, b in zip(residuals, base)], bandwidth - sum(base), weights)
    return [b + e for b, e in zip(base, extra)]
