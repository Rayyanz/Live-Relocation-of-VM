"""Static worst-case split, in the style of Ayoub et al. (JOCN 2017) and COMMA's Eq. 3.

The split is computed once at t=0 against d_max for the whole horizon and never
changed. It is not work-conserving: a VM keeps its share even after its residual hits
zero, which is the waste that an observing controller might recover.
"""
from __future__ import annotations

from model.state import initial_states

from .base import Policy, min_max_constant_split


class StaticRobust(Policy):
    name = "static_robust"

    def reset(self, inst):
        super().reset(inst)
        self.split = min_max_constant_split(
            inst.vms, initial_states(inst), inst.bandwidth, inst.horizon,
            [vm.d_max for vm in inst.vms], inst.wws_order)

    def allocate(self, obs):
        return list(self.split)
