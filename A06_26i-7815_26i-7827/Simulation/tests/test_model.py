"""Invariants, edge cases, and agreement with the independent page-level simulator."""
import random
import unittest

from model.pagelevel import PageLevelSystem
from model.simulate import run
from model.state import (Instance, VMSpec, check_invariants, initial_states, step)
from model.uncertainty import (FixedSequence, GreedyMax, RandomAdversary, check_deltas)
from policies.simple import EqualShare


def random_instance(rng, max_vms=3, max_mem=12, budget=False):
    vms = []
    for i in range(rng.randint(1, max_vms)):
        m = rng.randint(0, max_mem)
        w = rng.randint(0, m)
        lo = rng.randint(0, 3)
        vms.append(VMSpec(f"v{i}", m, w, lo, lo + rng.randint(0, 3)))
    return Instance(vms, bandwidth=rng.randint(0, 8), horizon=rng.randint(0, 8),
                    budget=rng.randint(0, 10) if budget else None,
                    wws_order=rng.choice(["first", "last"]))


def random_alloc(rng, inst):
    left, out = inst.bandwidth, []
    for _ in inst.vms:
        b = rng.randint(0, left)
        out.append(b)
        left -= b
    rng.shuffle(out)
    return out


class PageLevelAgreement(unittest.TestCase):
    """X1: the count model and the bitmap model must agree on every step."""

    def test_random_instances(self):
        rng = random.Random(12345)
        for trial in range(1500):
            inst = random_instance(rng)
            states = initial_states(inst)
            ref = PageLevelSystem(inst)
            for t in range(inst.horizon):
                alloc = random_alloc(rng, inst)
                deltas = [rng.randint(0, 5) for _ in inst.vms]  # beyond the bounds too: tests the cap
                states, realized, sent = step(inst, states, alloc, deltas)
                r_ref, s_ref = ref.step(alloc, deltas)
                check_invariants(inst, states)
                self.assertEqual(tuple((s.unsent, s.dirty) for s in states), ref.counts(),
                                 f"trial {trial} t {t} {inst}")
                self.assertEqual(realized, r_ref)
                self.assertEqual(sent, s_ref)


class Invariants(unittest.TestCase):
    def test_closed_loop_random(self):
        rng = random.Random(7)
        for _ in range(300):
            inst = random_instance(rng, budget=rng.random() < 0.5)
            tr = run(inst, EqualShare(), RandomAdversary(rng.randint(0, 10**6)))
            for st in tr.states:
                check_invariants(inst, st)
            for a in tr.allocations:
                self.assertLessEqual(sum(a), inst.bandwidth)


class EdgeCases(unittest.TestCase):
    def test_zero_bandwidth_nothing_sent(self):
        inst = Instance([VMSpec("v", 5, 5, 0, 2)], bandwidth=0, horizon=3)
        tr = run(inst, EqualShare(), GreedyMax())
        self.assertEqual((tr.final[0].unsent, tr.final[0].dirty), (5, 0))

    def test_zero_wws_never_dirty(self):
        inst = Instance([VMSpec("v", 6, 0, 2, 4)], bandwidth=2, horizon=3)
        tr = run(inst, EqualShare(), GreedyMax())
        self.assertEqual(tr.final[0].residual, 0)
        self.assertTrue(all(r == (0,) for r in tr.realized))

    def test_zero_memory_vm(self):
        inst = Instance([VMSpec("a", 0, 0, 0, 0), VMSpec("b", 4, 4, 1, 1)], bandwidth=2, horizon=2)
        tr = run(inst, EqualShare(), GreedyMax())
        self.assertEqual(tr.final[0].residual, 0)

    def test_zero_horizon(self):
        inst = Instance([VMSpec("v", 5, 5, 0, 2)], bandwidth=3, horizon=0)
        tr = run(inst, EqualShare(), GreedyMax())
        self.assertEqual(tr.final[0].residual, 5)

    def test_insufficient_capacity_does_not_converge(self):
        # B is below the guaranteed dirtying (d_min = 3 > B = 2): residual never reaches 0.
        inst = Instance([VMSpec("v", 4, 4, 3, 3)], bandwidth=2, horizon=20)
        tr = run(inst, EqualShare(), GreedyMax())
        self.assertGreater(tr.final[0].residual, 0)

    def test_budget_zero_forces_dmin(self):
        inst = Instance([VMSpec("v", 4, 4, 1, 3)], bandwidth=2, horizon=3, budget=0)
        tr = run(inst, EqualShare(), GreedyMax())
        self.assertTrue(all(d == (1,) for d in tr.deltas))

    def test_illegal_allocation_rejected(self):
        inst = Instance([VMSpec("a", 4, 4, 0, 1), VMSpec("b", 4, 4, 0, 1)], bandwidth=3, horizon=1)
        s = initial_states(inst)
        for bad in ([2, 2], [-1, 1], [1.5, 1], [1]):
            with self.assertRaises(ValueError):
                step(inst, s, bad, [0, 0])

    def test_deltas_outside_set_rejected(self):
        inst = Instance([VMSpec("v", 4, 4, 1, 2)], bandwidth=1, horizon=2, budget=1)
        with self.assertRaises(ValueError):
            check_deltas(inst, (3,), 0)      # above d_max
        with self.assertRaises(ValueError):
            check_deltas(inst, (0,), 0)      # below d_min
        with self.assertRaises(ValueError):
            check_deltas(inst, (2,), 1)      # budget already used up

    def test_policy_cannot_see_future(self):
        seen = []

        class Spy(EqualShare):
            def allocate(self, obs):
                seen.append(len(obs.history))
                return super().allocate(obs)

        inst = Instance([VMSpec("v", 5, 5, 0, 2)], bandwidth=1, horizon=4)
        run(inst, Spy(), FixedSequence([(1,)] * 4))
        self.assertEqual(seen, [0, 1, 2, 3])

    def test_invalid_specs_rejected(self):
        with self.assertRaises(ValueError):
            VMSpec("v", 3, 4, 0, 1)   # WWS larger than memory
        with self.assertRaises(ValueError):
            VMSpec("v", 3, 3, 2, 1)   # d_min > d_max


if __name__ == "__main__":
    unittest.main()
