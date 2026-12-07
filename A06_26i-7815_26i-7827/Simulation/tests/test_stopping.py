"""Stop-time reformulation: hand-checked value, solver sanity checks, and the box case.

Box case (P1 extended to the stop-time setting). For a fixed plan, the state after
each step is non-decreasing in delta (see test_solvers.py), so a higher delta can only
delay each VM's threshold crossing. Always-d_max is therefore a worst case for every
plan, and online = open_loop = clairvoyant(d_max). The test checks this claim, and any
counterexample would show up here.
"""
import random
import unittest

from model.state import Instance, VMSpec
from solvers.stopping import (clairvoyant_stop, online_stop, open_loop_stop,
                              open_loop_stop_unrestricted, static_split_stop)


def tiny(rng, budget=None, horizon=None):
    vms = []
    for i in range(2):
        m = rng.randint(2, 5)
        lo = rng.randint(0, 1)
        vms.append(VMSpec(f"v{i}", m, rng.randint(1, m), lo, lo + rng.randint(0, 2)))
    inst = Instance(vms, bandwidth=rng.randint(2, 3), horizon=horizon or rng.randint(2, 4),
                    budget=budget, wws_order=rng.choice(["first", "last"]))
    thetas = [rng.randint(0, 2) for _ in vms]
    return inst, thetas


class HandChecked(unittest.TestCase):
    def test_single_vm(self):
        # M=W=4, B=2, delta=1, theta=1: R 4 -> 3 -> 2 -> 1; stops at t=3 (worked by hand).
        inst = Instance([VMSpec("v", 4, 4, 1, 1)], bandwidth=2, horizon=5)
        self.assertEqual(online_stop(inst, [1]), 3)
        self.assertEqual(clairvoyant_stop(inst, [1], [(1,)] * 5), 3)

    def test_unfinished_charged_T_plus_1(self):
        inst = Instance([VMSpec("v", 4, 4, 3, 3)], bandwidth=2, horizon=3)  # cannot converge
        self.assertEqual(online_stop(inst, [0]), 4)


class SolverSanity(unittest.TestCase):
    def test_full_bandwidth_restriction_is_safe(self):
        rng = random.Random(8)
        for _ in range(25):
            inst, th = tiny(rng, budget=rng.choice([None, 1, 2]), horizon=rng.randint(1, 3))
            self.assertEqual(open_loop_stop(inst, th)[0], open_loop_stop_unrestricted(inst, th), str(inst))

    def test_ordering(self):
        rng = random.Random(9)
        for _ in range(30):
            inst, th = tiny(rng, budget=rng.choice([None, 0, 1, 2, 4]))
            on = online_stop(inst, th)
            ol, _ = open_loop_stop(inst, th)
            st, _ = static_split_stop(inst, th)
            self.assertLessEqual(on, ol, str(inst))
            self.assertLessEqual(ol, st, str(inst))


def naive_online(inst, thetas, kind="makespan"):
    """Plain recursive min-max: no memoization and no pruning (cross-check of online_stop)."""
    from model.state import initial_states
    from model.uncertainty import excess
    from solvers.minimax import allocations
    from solvers.stopping import _step_cost, deltas_active, done_mask, step_frozen

    def V(t, states, used):
        done = done_mask(states, thetas)
        if all(done):
            return 0
        if t == inst.horizon:
            return _step_cost(done, kind)
        caps = [0 if d else s.residual for s, d in zip(states, done)]
        return _step_cost(done, kind) + min(
            max(V(t + 1, step_frozen(inst, states, b, dl, done), used + excess(inst, dl))
                for dl in deltas_active(inst, used, done))
            for b in allocations(inst.n, inst.bandwidth, caps))

    return V(0, initial_states(inst), 0)


class CrossCheck(unittest.TestCase):
    def test_online_stop_matches_naive(self):
        rng = random.Random(12)
        for _ in range(25):
            inst, th = tiny(rng, budget=rng.choice([None, 0, 1, 2]), horizon=rng.randint(1, 3))
            for kind in ("makespan", "sum"):
                self.assertEqual(online_stop(inst, th, kind), naive_online(inst, th, kind), str(inst))

    def test_brief_style_case_by_hand(self):
        """Worked by hand: A=(M5,W1,d[0,2],theta 1), B=(M3,W1,d[0,1],theta 0), B=2, T=4, Gamma=1.
        8 pages of capacity; A needs 4 and B needs 3, so there is 1 page of slack. The single
        extra dirty page forces one more re-send on whichever VM it hits. A fixed plan must
        commit the slack in advance, and the adversary hits the other VM: it misses T (value 5).
        An online controller sees where the burst went and finishes by t=4."""
        inst = Instance([VMSpec("A", 5, 1, 0, 2), VMSpec("B", 3, 1, 0, 1)],
                        bandwidth=2, horizon=4, budget=1)
        self.assertEqual(online_stop(inst, [1, 0]), 4)
        self.assertEqual(open_loop_stop(inst, [1, 0])[0], 5)


class BoxCase(unittest.TestCase):
    def test_box_no_value_of_observation(self):
        rng = random.Random(10)
        for _ in range(40):
            inst, th = tiny(rng, budget=None)
            dmax = [tuple(vm.d_max for vm in inst.vms)] * inst.horizon
            on = online_stop(inst, th)
            self.assertEqual(on, open_loop_stop(inst, th)[0], str(inst))
            self.assertEqual(on, clairvoyant_stop(inst, th, dmax), str(inst))


if __name__ == "__main__":
    unittest.main()
