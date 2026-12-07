"""Simple reference policies (for debugging and as lower baselines)."""
from __future__ import annotations

from .base import Policy, water_fill


class EqualShare(Policy):
    """B/n each, work-conserving (a VM never gets more than its residual)."""
    name = "equal"

    def allocate(self, obs):
        return water_fill(list(obs.active_residuals), obs.instance.bandwidth)


class ProportionalObserved(Policy):
    """Share proportional to the last observed new-dirty count (+1); equal at t=0."""
    name = "proportional"

    def allocate(self, obs):
        n = obs.instance.n
        weights = [1] * n if not obs.history else [r + 1 for r in obs.history[-1]]
        return water_fill(list(obs.active_residuals), obs.instance.bandwidth, weights)
