"""Simplified re-implementations of the closest adaptive approaches.

These are NOT the original systems. They capture each paper's allocation idea inside
our model. Document the simplifications in the report (Section 5).

VMBuddiesLike  - Liu & He, TPDS 2015, Sec. 3.3-3.4: point-predict each VM's dirty rate
                 over a window, then choose the split that equalizes the VMs' projected
                 outcome (min max), re-solved at the end of each window.
                 Simplifications: we equalize projected residual at the horizon instead
                 of completion time, and use the window mean as the predictor.
COMMALike      - Zheng et al., VEE 2014, Sec. 3.2-3.5: give each VM bandwidth equal to
                 its estimated maximal dirty rate (estimated from the observed maximum
                 over a window, not Pacer), re-estimated every `period` steps. Leftover
                 bandwidth goes in proportion to remaining size (stage-1 idea).
                 Simplification: no grouping or sequential fallback; if the estimates
                 exceed B, they are scaled down proportionally.
"""
from __future__ import annotations

from .base import Policy, min_max_constant_split, water_fill, work_conserving


def _prior(vm, prior):
    return {"min": vm.d_min, "mid": (vm.d_min + vm.d_max) // 2, "max": vm.d_max}[prior]


class VMBuddiesLike(Policy):
    name = "vmbuddies_like"

    def __init__(self, window: int = 5, prior: str = "mid"):
        self.window, self.prior = window, prior

    def reset(self, inst):
        super().reset(inst)
        self.plan = None

    def allocate(self, obs):
        inst = obs.instance
        if self.plan is None or obs.t % self.window == 0:
            recent = obs.history[-self.window:]
            if recent:
                est = [round(sum(h[i] for h in recent) / len(recent)) for i in range(inst.n)]
            else:
                est = [_prior(vm, self.prior) for vm in inst.vms]
            self.plan = min_max_constant_split(inst.vms, obs.states, inst.bandwidth,
                                               obs.steps_left, est, inst.wws_order)
        return work_conserving(self.plan, obs.active_residuals, inst.bandwidth)


class COMMALike(Policy):
    name = "comma_like"

    def __init__(self, period: int = 5, window: int = 5, prior: str = "mid"):
        self.period, self.window, self.prior = period, window, prior

    def reset(self, inst):
        super().reset(inst)
        self.est = None

    def allocate(self, obs):
        inst = obs.instance
        if self.est is None or obs.t % self.period == 0:
            recent = obs.history[-self.window:]
            if recent:
                self.est = [max(h[i] for h in recent) for i in range(inst.n)]
            else:
                self.est = [_prior(vm, self.prior) for vm in inst.vms]
        res = list(obs.active_residuals)
        caps = [min(e, r) for e, r in zip(self.est, res)]
        base = water_fill(caps, inst.bandwidth, [max(1, e) for e in self.est])
        extra = water_fill([r - b for r, b in zip(res, base)], inst.bandwidth - sum(base), res)
        return [b + e for b, e in zip(base, extra)]
