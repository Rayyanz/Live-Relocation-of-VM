"""Cases solved by hand before running the program (guidelines §4).
Put the hand tables in the report; the code must reproduce them exactly."""
import unittest

from model.simulate import run
from model.state import Instance, VMSpec
from model.uncertainty import FixedSequence
from policies.base import Policy


class Fixed(Policy):
    name = "fixed"

    def __init__(self, alloc):
        self.alloc = list(alloc)

    def allocate(self, obs):
        return self.alloc


def residual_trace(traj):
    return [tuple(s.residual for s in st) for st in traj.states[1:]]


class BriefExample(unittest.TestCase):
    """The A06 brief's example: link of 8 pages/step, two VMs with 12 pages each.
    VM1 dirties 3 pages/step and VM2 1 page/step. WWS = whole memory, WWS sent first.

    Equal 4/4, by hand (U = unsent, D = dirty, R = U + D):
      VM1: t0 U8 D3 R11 | t1 U4 D6 R10 | t2 U0 D9 R9 | t3 U0 D8 R8
      VM2: t0 U8 D1 R9  | t1 U4 D2 R6  | t2 U0 D3 R3 | t3 U0 D1 R1
    Skewed 6/2, by hand:
      VM1: t0 U6 D3 R9  | t1 U0 D6 R6  | t2 U0 D3 R3 | t3 U0 D3 R3
      VM2: t0 U10 D1 R11| t1 U8 D2 R10 | t2 U6 D3 R9 | t3 U4 D4 R8
    """

    def setUp(self):
        vms = [VMSpec("VM1", 12, 12, 0, 3), VMSpec("VM2", 12, 12, 0, 3)]
        self.inst = Instance(vms, bandwidth=8, horizon=4)
        self.seq = [(3, 1)] * 4

    def test_equal_split(self):
        tr = run(self.inst, Fixed([4, 4]), FixedSequence(self.seq))
        self.assertEqual(residual_trace(tr), [(11, 9), (10, 6), (9, 3), (8, 1)])
        self.assertEqual([(s.unsent, s.dirty) for s in tr.final], [(0, 8), (0, 1)])

    def test_skewed_split(self):
        tr = run(self.inst, Fixed([6, 2]), FixedSequence(self.seq))
        self.assertEqual(residual_trace(tr), [(9, 11), (6, 10), (3, 9), (3, 8)])
        self.assertEqual([(s.unsent, s.dirty) for s in tr.final], [(0, 3), (4, 4)])


class WWSOrderLast(unittest.TestCase):
    """M=4, W=2 at the highest addresses (pages 2,3), b=1, delta=1.
    t0: send p0, nothing re-dirtiable        -> U3 D0 R3
    t1: send p1                              -> U2 D0 R2
    t2: send p2, p2 now dirtiable, written   -> U1 D1 R2
    t3: send p3, 1 clean WWS page, written   -> U0 D2 R2"""

    def test_trace(self):
        inst = Instance([VMSpec("v", 4, 2, 1, 1)], bandwidth=1, horizon=4, wws_order="last")
        tr = run(inst, Fixed([1]), FixedSequence([(1,)] * 4))
        self.assertEqual([(s[0].unsent, s[0].dirty) for s in tr.states[1:]],
                         [(3, 0), (2, 0), (1, 1), (0, 2)])


if __name__ == "__main__":
    unittest.main()
