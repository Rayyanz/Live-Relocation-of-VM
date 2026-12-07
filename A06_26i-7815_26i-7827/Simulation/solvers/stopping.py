"""Exact solvers for the STOP-TIME reformulation (small instances only).

Semantics
  * VM i has a downtime threshold theta_i (pages). At the start of every step, any VM
    with residual <= theta_i is stopped and copied: its completion time is the current
    step, it is frozen (no more transfer or dirtying), and its bandwidth is freed.
    Downtime is therefore guaranteed by construction.
  * Stopping as soon as residual <= theta_i is weakly optimal: waiting cannot finish
    that VM earlier, and freeing its bandwidth cannot hurt the others.
  * The horizon T is a cap. A VM not stopped by T is charged completion T + 1 and
    flagged as "not converged" in the experiments.
  * Cost: 'makespan' = completion time of the last VM; 'sum' = sum of completion times.

Value of observation = open_loop - online, where
  online      the allocation adapts to the observed state (closed loop),
  open_loop   the allocation sequence is fixed in advance. Stopping is still automatic
              at the threshold, but a stopped VM's share is simply wasted.
A frozen (stopped) VM is charged d_min, which costs no burst budget and has no effect.
"""
from __future__ import annotations

from itertools import product

from model.state import initial_states, step
from model.uncertainty import budget_left, excess

from .minimax import TooLarge, allocations


def done_mask(states, thetas):
    return tuple(s.residual <= th for s, th in zip(states, thetas))


def step_frozen(inst, states, alloc, deltas, done):
    ns, _, _ = step(inst, states, alloc, deltas)
    return tuple(old if d else new for old, new, d in zip(states, ns, done))


def deltas_active(inst, used, done):
    left = budget_left(inst, used)
    ranges = [(vm.d_min,) if d else range(vm.d_min, vm.d_max + 1) for vm, d in zip(inst.vms, done)]
    for dl in product(*ranges):
        if left is None or excess(inst, dl) <= left:
            yield dl


def _step_cost(done, kind):
    return 1 if kind == "makespan" else sum(1 for d in done if not d)


def _key(t, states, used, inst):
    return (t, tuple((s.unsent, s.dirty) for s in states), used if inst.budget is not None else 0)


def online_stop(inst, thetas, kind="makespan", node_limit=3_000_000):
    memo, counter = {}, [0]

    def V(t, states, used):
        done = done_mask(states, thetas)
        if all(done):
            return 0
        if t == inst.horizon:
            return _step_cost(done, kind)  # completion T + 1 for each unfinished VM
        k = _key(t, states, used, inst)
        if k in memo:
            return memo[k]
        counter[0] += 1
        if counter[0] > node_limit:
            raise TooLarge("online_stop: instance too large")
        caps = [0 if d else s.residual for s, d in zip(states, done)]
        best = float("inf")
        for b in allocations(inst.n, inst.bandwidth, caps):
            worst = -1
            for dl in deltas_active(inst, used, done):
                ns = step_frozen(inst, states, b, dl, done)
                worst = max(worst, V(t + 1, ns, used + excess(inst, dl)))
                if worst >= best:
                    break
            best = min(best, worst)
        memo[k] = _step_cost(done, kind) + best
        return memo[k]

    return V(0, initial_states(inst), 0)


def adversary_value_stop(inst, thetas, plan, kind="makespan"):
    memo = {}

    def W(t, states, used):
        done = done_mask(states, thetas)
        if all(done):
            return 0
        if t == inst.horizon:
            return _step_cost(done, kind)
        k = _key(t, states, used, inst)
        if k in memo:
            return memo[k]
        alloc = tuple(0 if d else b for b, d in zip(plan[t], done))  # stopped VM: share wasted
        v = max(W(t + 1, step_frozen(inst, states, alloc, dl, done), used + excess(inst, dl))
                for dl in deltas_active(inst, used, done))
        memo[k] = _step_cost(done, kind) + v
        return memo[k]

    return W(0, initial_states(inst), 0)


def open_loop_stop(inst, thetas, kind="makespan", plan_limit=300_000):
    allocs = [a for a in allocations(inst.n, inst.bandwidth) if sum(a) == inst.bandwidth]
    # Using the full bandwidth is weakly better for a fixed plan (dynamics are monotone
    # in b), so only full allocations are enumerated. tests/test_stopping.py checks this
    # against an unrestricted enumeration on tiny instances.
    if len(allocs) ** inst.horizon > plan_limit:
        raise TooLarge(f"open_loop_stop: {len(allocs)}^{inst.horizon} plans")
    best, best_plan = float("inf"), None
    for plan in product(allocs, repeat=inst.horizon):
        v = adversary_value_stop(inst, thetas, plan, kind)
        if v < best:
            best, best_plan = v, plan
    return best, best_plan


def open_loop_stop_unrestricted(inst, thetas, kind="makespan", plan_limit=300_000):
    allocs = allocations(inst.n, inst.bandwidth)
    if len(allocs) ** inst.horizon > plan_limit:
        raise TooLarge("open_loop_stop_unrestricted: too many plans")
    return min(adversary_value_stop(inst, thetas, plan, kind)
               for plan in product(allocs, repeat=inst.horizon))


def static_split_stop(inst, thetas, kind="makespan"):
    best, best_split = float("inf"), None
    for a in allocations(inst.n, inst.bandwidth):
        v = adversary_value_stop(inst, thetas, (a,) * inst.horizon, kind)
        if v < best:
            best, best_split = v, a
    return best, best_split


def policy_worst_stop(inst, thetas, policy_factory, kind="makespan", node_limit=500_000):
    """Exact worst-case value of a given deterministic POLICY (small instances only).

    It enumerates every dirtying sequence the uncertainty set allows, which also covers
    adaptive adversaries, because the policy is deterministic. The rules match run_stop.
    The policy is deep-copied at each branch so that a stateful policy sees exactly one
    history. Returns (value, worst dirtying sequence)."""
    import copy

    from model.simulate import Observation

    thetas = tuple(thetas)
    counter = [0]

    def value(t, states, completion):
        comp = [c if c is not None else (t if s.residual <= th else inst.horizon + 1)
                for c, s, th in zip(completion, states, thetas)]
        return max(comp) if kind == "makespan" else sum(comp)

    def rec(t, states, used, hist, sent_hist, completion, pol, seq):
        counter[0] += 1
        if counter[0] > node_limit:
            raise TooLarge("policy_worst_stop: instance too large")
        done = done_mask(states, thetas)
        completion = [c if c is not None else (t if d else None) for c, d in zip(completion, done)]
        if all(done) or t == inst.horizon:
            return value(t, states, completion), seq
        obs = Observation(t, inst, states, tuple(hist), tuple(sent_hist), thetas, done)
        alloc = tuple(0 if d else b for b, d in zip(pol.allocate(obs), done))
        if sum(alloc) > inst.bandwidth:
            raise ValueError(f"illegal allocation {alloc}")
        best = (-1, None)
        for dl in deltas_active(inst, used, done):
            ns, realized, sent = step(inst, states, alloc, dl)
            ns = tuple(old if d else new for old, new, d in zip(states, ns, done))
            realized = tuple(0 if d else r for r, d in zip(realized, done))
            v = rec(t + 1, ns, used + excess(inst, dl), hist + [realized], sent_hist + [sent],
                    completion, copy.deepcopy(pol), seq + [dl])
            if v[0] > best[0]:
                best = v
        return best

    pol = policy_factory()
    pol.reset(inst)
    return rec(0, initial_states(inst), 0, [], [], [None] * inst.n, pol, [])


def clairvoyant_stop(inst, thetas, deltas_seq, kind="makespan"):
    memo = {}

    def V(t, states):
        done = done_mask(states, thetas)
        if all(done):
            return 0
        if t == inst.horizon:
            return _step_cost(done, kind)
        k = (t, tuple((s.unsent, s.dirty) for s in states))
        if k in memo:
            return memo[k]
        caps = [0 if d else s.residual for s, d in zip(states, done)]
        dl = tuple(vm.d_min if d else x for vm, d, x in zip(inst.vms, done, deltas_seq[t]))
        memo[k] = _step_cost(done, kind) + min(
            V(t + 1, step_frozen(inst, states, b, dl, done))
            for b in allocations(inst.n, inst.bandwidth, caps))
        return memo[k]

    return V(0, initial_states(inst))
