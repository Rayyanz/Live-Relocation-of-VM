"""Exact game-tree solvers for SMALL instances (the independent reference, guidelines §4).

Each step is a game: the controller picks an allocation, then the adversary, having seen
it, picks dirtying within the uncertainty set. The value is the residual at the horizon
(objective 'max' or 'sum'), which the controller minimizes and the adversary maximizes.

    online_minimax       best adaptive (closed-loop) controller vs worst adversary
    clairvoyant          best controller that knows the whole dirtying sequence (oracle)
    open_loop_minimax    best allocation sequence fixed in advance vs worst adversary
    static_split_minimax best constant split (same every step) vs worst adversary

By definition: online <= open_loop <= static_split, and clairvoyant(seq) <= online
for every allowed seq. The solvers enumerate every allocation with sum <= B, without
assuming that using the full bandwidth is optimal.
Cost grows exponentially; keep n, B, T and (d_max - d_min) small.
"""
from __future__ import annotations

from itertools import product

from model.state import initial_states, objective, step
from model.uncertainty import enumerate_deltas, excess


class TooLarge(RuntimeError):
    pass


def allocations(n, bandwidth, caps=None):
    """All integer vectors b with b_i >= 0, sum(b) <= bandwidth, and b_i <= caps[i] if caps is given."""
    caps = [bandwidth] * n if caps is None else [min(c, bandwidth) for c in caps]

    def rec(i, left):
        if i == n:
            yield ()
            return
        for b in range(0, min(left, caps[i]) + 1):
            for rest in rec(i + 1, left - b):
                yield (b,) + rest
    return list(rec(0, bandwidth))


def _key(t, states, used, inst):
    return (t, tuple((s.unsent, s.dirty) for s in states), used if inst.budget is not None else 0)


def online_minimax(inst, kind="max", node_limit=3_000_000):
    memo = {}
    counter = [0]

    def V(t, states, used):
        if t == inst.horizon:
            return objective(states, kind)
        k = _key(t, states, used, inst)
        if k in memo:
            return memo[k]
        counter[0] += 1
        if counter[0] > node_limit:
            raise TooLarge("online_minimax: instance too large")
        best = float("inf")
        for b in allocations(inst.n, inst.bandwidth, [s.residual for s in states]):
            worst = -1
            for d in enumerate_deltas(inst, used):
                ns, _, _ = step(inst, states, b, d)
                worst = max(worst, V(t + 1, ns, used + excess(inst, d)))
                if worst >= best:  # this allocation cannot beat the best found: prune
                    break
            best = min(best, worst)
        memo[k] = best
        return best

    return V(0, initial_states(inst), 0)


def clairvoyant(inst, deltas_seq, kind="max"):
    """Best value achievable when the full dirtying sequence is known in advance (not implementable)."""
    memo = {}

    def V(t, states):
        if t == inst.horizon:
            return objective(states, kind)
        k = (t, tuple((s.unsent, s.dirty) for s in states))
        if k in memo:
            return memo[k]
        best = min(V(t + 1, step(inst, states, b, deltas_seq[t])[0])
                   for b in allocations(inst.n, inst.bandwidth, [s.residual for s in states]))
        memo[k] = best
        return best

    return V(0, initial_states(inst))


def adversary_value(inst, plan, kind="max"):
    """Worst-case value of a fixed (open-loop) allocation plan: one allocation per step."""
    memo = {}

    def W(t, states, used):
        if t == inst.horizon:
            return objective(states, kind)
        k = _key(t, states, used, inst)
        if k in memo:
            return memo[k]
        v = max(W(t + 1, step(inst, states, plan[t], d)[0], used + excess(inst, d))
                for d in enumerate_deltas(inst, used))
        memo[k] = v
        return v

    return W(0, initial_states(inst), 0)


def open_loop_minimax(inst, kind="max", plan_limit=200_000):
    allocs = allocations(inst.n, inst.bandwidth)
    if len(allocs) ** inst.horizon > plan_limit:
        raise TooLarge(f"open_loop_minimax: {len(allocs)}^{inst.horizon} plans")
    best, best_plan = float("inf"), None
    for plan in product(allocs, repeat=inst.horizon):
        v = adversary_value(inst, plan, kind)
        if v < best:
            best, best_plan = v, plan
    return best, best_plan


def static_split_minimax(inst, kind="max"):
    best, best_split = float("inf"), None
    for a in allocations(inst.n, inst.bandwidth):
        v = adversary_value(inst, (a,) * inst.horizon, kind)
        if v < best:
            best, best_split = v, a
    return best, best_split
