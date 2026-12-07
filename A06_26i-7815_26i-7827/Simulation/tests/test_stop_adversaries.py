"""Stop-aware heuristic adversaries (model/stop_adversaries.py).

* block_cost: hand-checked values, and brute force over all excess values.
* Blocker really keeps a VM from stopping when the budget allows, and stays legal.
* LastBlocker saves its budget until the last running VM would stop.
* No heuristic adversary does worse (for the policy) than the exact worst case of the
  same policy (solvers.stopping.policy_worst_stop), because it is one allowed strategy.
"""
import random
import unittest

from model.simulate import run_stop
from model.state import Instance, VMSpec, initial_states
from model.stop_adversaries import Blocker, FrontLoad, LastBlocker, block_cost, _post_residual
from policies import POLICIES
from solvers.stopping import policy_worst_stop


class BlockCost(unittest.TestCase):
    def test_hand(self):
        # M=W=4, d in [0,3], theta=1. Send all 4: residual = dirt. Stop unless dirt >= 2.
        inst = Instance([VMSpec("v", 4, 4, 0, 3)], bandwidth=4, horizon=5, budget=10)
        s = initial_states(inst)[0]
        self.assertEqual(block_cost(inst, 0, s, 4, 1), 2)
        self.assertEqual(block_cost(inst, 0, s, 2, 1), 0)      # 2 unsent left: no stop anyway
        self.assertIsNone(block_cost(inst, 0, s, 4, 3))         # even d_max = 3 <= theta

    def test_matches_brute_force(self):
        rng = random.Random(5)
        for _ in range(200):
            m = rng.randint(1, 6)
            lo = rng.randint(0, 2)
            vm = VMSpec("v", m, rng.randint(0, m), lo, lo + rng.randint(0, 3))
            inst = Instance([vm], bandwidth=6, horizon=3, wws_order=rng.choice(["first", "last"]))
            s = initial_states(inst)[0]
            b, th = rng.randint(0, m), rng.randint(0, m)
            above = [e for e in range(vm.d_max - vm.d_min + 1)
                     if _post_residual(inst, 0, s, b, vm.d_min + e) > th]
            want = None if not above else min(above)
            self.assertEqual(block_cost(inst, 0, s, b, th), want, (vm, b, th))


class Behaviour(unittest.TestCase):
    def test_blocker_delays_single_vm_once_per_budget(self):
        # M=W=2, d in [0,2], theta=0, B=2: the VM would stop after step 0 under d_min.
        # Unblocked it stops at t=1. Each block costs 1 (re-dirty 1 page, then that page
        # is re-sent next step), so budget 2 buys exactly two delays: stop at t=3.
        inst = Instance([VMSpec("v", 2, 2, 0, 2)], bandwidth=2, horizon=10, budget=2)
        free = Instance([VMSpec("v", 2, 2, 0, 2)], bandwidth=2, horizon=10, budget=0)
        self.assertEqual(run_stop(free, [0], POLICIES["equal"](), Blocker()).completion, [1])
        tr = run_stop(inst, [0], POLICIES["equal"](), Blocker())
        self.assertEqual(tr.completion, [3])

    def test_last_blocker_waits_for_last(self):
        # Two identical VMs served equally: LastBlocker spends nothing while both run.
        vm = VMSpec("v", 2, 2, 0, 2)
        inst = Instance([vm, VMSpec("w", 4, 2, 0, 2)], bandwidth=2, horizon=12, budget=1)
        tr = run_stop(inst, [0, 0], POLICIES["equal"](), LastBlocker())
        first_burst = next((t for t, d in enumerate(tr.deltas) if sum(d) > 0), None)
        if first_burst is not None:
            running = [c is None or c > first_burst for c in tr.completion]
            self.assertEqual(sum(running), 1)

    def test_heuristics_never_exceed_exact_worst_case(self):
        rng = random.Random(9)
        for _ in range(25):
            vms = []
            for i in range(2):
                m = rng.randint(2, 5)
                lo = rng.randint(0, 1)
                vms.append(VMSpec(f"v{i}", m, rng.randint(1, m), lo, lo + rng.randint(1, 2)))
            inst = Instance(vms, rng.randint(2, 3), 5, budget=rng.choice([1, 2, 3]),
                            wws_order=rng.choice(["first", "last"]))
            th = [rng.randint(0, 1) for _ in vms]
            for name in ("ours", "equal"):
                exact, _ = policy_worst_stop(inst, th, POLICIES[name])
                for adv in (FrontLoad, Blocker, LastBlocker):
                    tr = run_stop(inst, th, POLICIES[name](), adv(), check=True)
                    self.assertLessEqual(tr.makespan, exact, (name, adv.name, str(inst)))


class ExperimentHelpers(unittest.TestCase):
    def test_worst_over_is_max_of_single_runs(self):
        import run_experiments as rx
        rng = random.Random(4)
        for _ in range(10):
            vms = [VMSpec(f"v{i}", rng.randint(3, 8), rng.randint(1, 3), 0, rng.randint(1, 2))
                   for i in range(3)]
            inst = Instance(vms, 3, 12, budget=rng.randint(0, 4), wws_order="first")
            th = [1, 1, 1]
            advs = rx.stop_adversaries(inst)
            w = rx.worst_over(inst, th, POLICIES["ours"], advs)
            singles = [run_stop(inst, th, POLICIES["ours"](), make()).makespan for make in advs.values()]
            self.assertEqual(w["makespan"], max(singles))

    def test_replicate_tiers(self):
        import run_experiments as rx
        base = [VMSpec("web", 4, 2, 0, 1), VMSpec("db", 6, 3, 1, 2)]
        out = rx.replicate_tiers(base, 5)
        self.assertEqual([v.name for v in out], ["web0", "db0", "web1", "db1", "web2"])
        self.assertEqual(out[3].d_max, 2)


if __name__ == "__main__":
    unittest.main()
