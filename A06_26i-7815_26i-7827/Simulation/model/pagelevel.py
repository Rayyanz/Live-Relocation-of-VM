"""Independent page-level reference simulator.

Each page is tracked explicitly as UNSENT, CLEAN or DIRTY. This file deliberately
shares no code with state.py apart from the input specification, so that agreement
between the two is evidence that the count-based formulas are right (guidelines §4:
independent reference). Use it only on small instances; it is O(memory) per step.
"""
from __future__ import annotations

UNSENT, CLEAN, DIRTY = 0, 1, 2


class PageLevelVM:
    def __init__(self, memory: int, wws: int, order: str):
        self.pages = [UNSENT] * memory
        if order == "first":
            self.wws_ids = list(range(0, wws))
        elif order == "last":
            self.wws_ids = list(range(memory - wws, memory))
        else:
            raise ValueError(order)
        self._wws_set = set(self.wws_ids)

    def send(self, b: int) -> int:
        queue = [i for i, p in enumerate(self.pages) if p == UNSENT]
        queue += [i for i, p in enumerate(self.pages) if p == DIRTY]
        chosen = queue[:b]
        for i in chosen:
            self.pages[i] = CLEAN
        return len(chosen)

    def write(self, k: int) -> int:
        """The guest writes k distinct WWS pages that are sent and clean (as many as exist)."""
        candidates = [i for i in self.wws_ids if self.pages[i] == CLEAN]
        chosen = candidates[:k]
        for i in chosen:
            self.pages[i] = DIRTY
        return len(chosen)

    @property
    def unsent(self) -> int:
        return sum(1 for p in self.pages if p == UNSENT)

    @property
    def dirty(self) -> int:
        n = sum(1 for p in self.pages if p == DIRTY)
        # Physical check, independent of state.py: a dirty page must be a WWS page.
        assert all(i in self._wws_set for i, p in enumerate(self.pages) if p == DIRTY)
        return n


class PageLevelSystem:
    def __init__(self, inst):
        self.bandwidth = inst.bandwidth
        self.vms = [PageLevelVM(vm.memory, vm.wws, inst.wws_order) for vm in inst.vms]

    def step(self, alloc, deltas):
        if sum(alloc) > self.bandwidth or any(b < 0 for b in alloc):
            raise ValueError("illegal allocation")
        sent = [vm.send(b) for vm, b in zip(self.vms, alloc)]
        realized = [vm.write(d) for vm, d in zip(self.vms, deltas)]
        return tuple(realized), tuple(sent)

    def counts(self):
        return tuple((vm.unsent, vm.dirty) for vm in self.vms)
