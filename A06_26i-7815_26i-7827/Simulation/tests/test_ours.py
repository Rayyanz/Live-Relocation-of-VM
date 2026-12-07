"""Our policy (policies/ours.py) in the stop-time setting.

* Legality: non-negative, within B, nothing given to stopped VMs, under run_stop.
* Exact worst case (solvers.stopping.policy_worst_stop) is never better than the
  online optimum. This is a sanity check on both the solver and the policy.
* A replay of the reported worst dirtying sequence through run_stop gives the same value,
  so the two implementations of the stop rules agree.
* Brief-style case: ours reaches the online optimum (4), which no fixed plan can (5).
* Regression: on fixed-seed tiny instances ours stays within one step of the optimum
  (empirical, not proved; see experiment X4 for the full numbers).
"""
import random
import unittest

from model.simulate import run_stop
from model.state import Instance, VMSpec
from model.uncertainty import FixedSequence, RandomAdversary
from policies.ours import Ours, finish_need, robust_time
from solvers.stopping import online_stop, policy_worst_stop


def tiny(rng):
    vms = []
    for i in range(rng.choice([2, 2, 3])):
        m = rng.randint(2, 5)
        lo = rng.randint(0, 1)
        vms.append(VMSpec(f"v{i}", m, rng.randint(1, m), lo, lo + rng.randint(1, 2)))
    inst = Instance(vms, rng.randint(2, 3), 5, budget=rng.choice([1, 2, 3]),
                    wws_order=rng.choice(["first", "last"]))
    return inst, [rng.randint(0, 1) for _ in vms]


class Helpers(unittest.TestCase):
    def test_finish_need_single_vm(self):
        # M=W=4, theta=1, d in [1,1]: after b pages the residual is 4 - b + min(1, b) (b>=1).
        inst = Instance([VMSpec("v", 4, 4, 1, 1)], bandwidth=4, horizon=5)
        from model.state import initial_states
        s = initial_states(inst)[0]
        self.assertEqual(finish_need(inst, inst.vms[0], s, 1, None), 4)   # 4-4+1 = 1
        self.assertIsNone(finish_need(inst, inst.vms[0], s, 0, None))     # always >= 1 left

    def test_robust_time_matches_hand(self):
        # Same VM on B=2: R 4 -> 3 -> 2 -> 1 (see test_stopping.HandChecked): 3 steps.
        inst = Instance([VMSpec("v", 4, 4, 1, 1)], bandwidth=2, horizon=5)
        from model.state import initial_states
        s = initial_states(inst)[0]
        self.assertEqual(robust_time(inst, inst.vms[0], s, 1, 2, None, cap=10), 3)
        self.assertEqual(robust_time(inst, inst.vms[0], s, 0, 2, None, cap=10), 10)  # stuck


class Legality(unittest.TestCase):
    def test_legal_and_no_waste_under_random_adversaries(self):
        rng = random.Random(11)
        for k in range(40):
            inst, th = tiny(rng)
            traj = run_stop(inst, th, Ours(), RandomAdversary(k), check=True)
            for alloc in traj.allocations:
                self.assertTrue(all(b >= 0 for b in alloc))
                self.assertLessEqual(sum(alloc), inst.bandwidth)
            self.assertEqual(traj.wasted, 0)

    def test_requires_stop_time_mode(self):
        from model.simulate import Observation
        from model.state import initial_states
        inst = Instance([VMSpec("v", 4, 4, 1, 1)], bandwidth=2, horizon=5)
        obs = Observation(0, inst, initial_states(inst), (), ())
        with self.assertRaises(ValueError):
            Ours().allocate(obs)


class ExactWorstCase(unittest.TestCase):
    def test_brief_style_case(self):
        inst = Instance([VMSpec("A", 5, 1, 0, 2), VMSpec("B", 3, 1, 0, 1)],
                        bandwidth=2, horizon=4, budget=1)
        v, _ = policy_worst_stop(inst, [1, 0], Ours)
        self.assertEqual(v, online_stop(inst, [1, 0]))
        self.assertEqual(v, 4)

    def test_x4_instance_387(self):
        """Regression: without the useful-pages pass the worst case is 6 (optimum 4);
        with it, 5. The remaining step is a known miss (see the ours.py docstring)."""
        inst = Instance([VMSpec("v0", 2, 2, 1, 3), VMSpec("v1", 3, 2, 0, 1), VMSpec("v2", 4, 2, 1, 2)],
                        bandwidth=3, horizon=5, budget=2, wws_order="last")
        self.assertEqual(online_stop(inst, [1, 1, 1]), 4)
        self.assertEqual(policy_worst_stop(inst, [1, 1, 1], Ours)[0], 5)

    def test_never_beats_optimum_and_replay_agrees(self):
        rng = random.Random(3)
        gaps = []
        for _ in range(25):
            inst, th = tiny(rng)
            opt = online_stop(inst, th)
            v, seq = policy_worst_stop(inst, th, Ours)
            self.assertGreaterEqual(v, opt, str(inst))
            traj = run_stop(inst, th, Ours(), FixedSequence(seq), check=True)
            self.assertEqual(traj.makespan, v, str(inst))
            gaps.append(v - opt)
        self.assertLessEqual(max(gaps), 1)


if __name__ == "__main__":
    unittest.main()
