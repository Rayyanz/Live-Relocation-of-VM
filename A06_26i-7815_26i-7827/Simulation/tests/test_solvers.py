"""Exact solvers: hand-checked values, ordering sanity checks, and Proposition P1.

P1 (box uncertainty). For a fixed allocation sequence, the next state is
non-decreasing in delta: unsent does not depend on delta, and
dirty' = min(max(D - rest, 0) + delta, sentWWS) is non-decreasing in both D and delta.
So an always-d_max sequence is a worst case for every allocation plan. The best plan
against that sequence is open-loop, so
        online_minimax = open_loop_minimax = clairvoyant(d_max sequence).
In words: under box uncertainty, observing progress has no worst-case value.
This test checks the proof on random instances, where any counterexample would show up.
"""
import random
import unittest

from model.simulate import run
from model.state import Instance, VMSpec
from model.uncertainty import GreedyMax
from policies import POLICIES
from solvers.minimax import (clairvoyant, online_minimax, open_loop_minimax,
                             static_split_minimax)


def tiny_instance(rng, budget=None):
    vms = []
    for i in range(2):
        m = rng.randint(1, 5)
        lo = rng.randint(0, 1)
        vms.append(VMSpec(f"v{i}", m, rng.randint(0, m), lo, lo + rng.randint(0, 2)))
    return Instance(vms, bandwidth=rng.randint(1, 3), horizon=rng.randint(1, 3),
                    budget=budget, wws_order=rng.choice(["first", "last"]))


class HandChecked(unittest.TestCase):
    def test_single_vm(self):
        # M=4, W=4, B=2, T=2, delta=1 always. Best is b=2 each step:
        # t0 U2 D1 R3; t1 U0 D2 R2 -> 2 (worked by hand).
        inst = Instance([VMSpec("v", 4, 4, 1, 1)], bandwidth=2, horizon=2)
        self.assertEqual(online_minimax(inst), 2)
        self.assertEqual(clairvoyant(inst, [(1,), (1,)]), 2)


class Ordering(unittest.TestCase):
    def test_online_le_openloop_le_static(self):
        rng = random.Random(21)
        for _ in range(40):
            inst = tiny_instance(rng, budget=rng.choice([None, 0, 1, 2, 3]))
            on = online_minimax(inst)
            ol, _ = open_loop_minimax(inst)
            st, _ = static_split_minimax(inst)
            self.assertLessEqual(on, ol, str(inst))
            self.assertLessEqual(ol, st, str(inst))

    def test_policies_never_beat_minimax_worst_case(self):
        # Under box uncertainty d_max is a worst case (P1), so every policy's value
        # against GreedyMax must be >= the minimax value.
        rng = random.Random(4)
        for _ in range(40):
            inst = tiny_instance(rng)
            mm = online_minimax(inst)
            for name, f in POLICIES.items():
                if name == "ours":
                    continue
                self.assertGreaterEqual(run(inst, f(), GreedyMax()).value(), mm, name)


class PropositionP1(unittest.TestCase):
    def test_box_adaptation_has_no_worst_case_value(self):
        rng = random.Random(2026)
        for _ in range(60):
            inst = tiny_instance(rng, budget=None)
            dmax_seq = [tuple(vm.d_max for vm in inst.vms)] * inst.horizon
            on = online_minimax(inst)
            ol, _ = open_loop_minimax(inst)
            self.assertEqual(on, clairvoyant(inst, dmax_seq), str(inst))
            self.assertEqual(on, ol, str(inst))


if __name__ == "__main__":
    unittest.main()
