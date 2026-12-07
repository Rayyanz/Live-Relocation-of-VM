"""Policy legality, plus the static split helper checked against brute force."""
import random
import unittest

from model.simulate import run
from model.state import Instance, VMSpec, initial_states
from model.uncertainty import EndBurst, GreedyMax, LateBurst, RandomAdversary
from policies import POLICIES
from policies.base import min_max_constant_split, project_residual, water_fill
from solvers.minimax import allocations

from tests.test_model import random_instance


class WaterFill(unittest.TestCase):
    def test_properties(self):
        rng = random.Random(3)
        for _ in range(2000):
            n = rng.randint(1, 5)
            caps = [rng.randint(0, 20) for _ in range(n)]
            w = [rng.randint(0, 5) for _ in range(n)]
            total = rng.randint(0, 60)
            a = water_fill(caps, total, w)
            self.assertEqual(sum(a), min(total, sum(caps)))
            self.assertTrue(all(0 <= x <= c for x, c in zip(a, caps)))


class Legality(unittest.TestCase):
    def test_all_implemented_policies_legal(self):
        rng = random.Random(11)
        for name, factory in POLICIES.items():
            if name == "ours":
                continue
            for _ in range(150):
                inst = random_instance(rng, budget=rng.random() < 0.5)
                adv = rng.choice([GreedyMax(), EndBurst(), RandomAdversary(rng.randint(0, 999)),
                                  LateBurst(0, rng.randint(0, 4))])
                run(inst, factory(), adv)  # raises on any illegal allocation or broken invariant


class ConstantSplitBruteForce(unittest.TestCase):
    """min_max_constant_split must match brute force over all constant splits."""

    def test_matches_brute_force(self):
        rng = random.Random(5)
        for _ in range(300):
            inst = random_instance(rng, max_vms=3, max_mem=10)
            st = initial_states(inst)
            d = [vm.d_max for vm in inst.vms]

            def val(split):
                return max(project_residual(vm, s, b, inst.horizon, di, inst.wws_order)
                           for vm, s, b, di in zip(inst.vms, st, split, d))

            best = min(val(a) for a in allocations(inst.n, inst.bandwidth))
            got = min_max_constant_split(inst.vms, st, inst.bandwidth, inst.horizon, d, inst.wws_order)
            self.assertLessEqual(sum(got), inst.bandwidth)
            self.assertEqual(val(got), best, f"{inst} got {got}")


if __name__ == "__main__":
    unittest.main()
