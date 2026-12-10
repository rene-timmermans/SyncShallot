"""Transfer speed and remaining-time estimates, independent of Qt so they can be tested directly."""
from __future__ import annotations

from collections import deque
import time

# Phases that move file bytes. Every file that is copied, backed up or isolated
# is written once and read back once for verification; a thorough comparison
# reads contents too (speed only, it has no planned total).
BYTE_PHASES = ("scan", "copy", "verify", "backup", "isolate")


def planned_bytes(plan, recovery=True):
    """Total bytes the selected actions will write and read back."""
    total = 0
    for row in plan.rows:
        if row.action in ("copy_right", "copy_left"):
            source, target = (row.left, row.right) if row.action == "copy_right" else (row.right, row.left)
            if source and source.kind == "file":
                total += 2 * source.size
                if recovery and target and target.kind == "file":
                    total += 2 * target.size
        elif row.action == "isolate" and recovery:
            entry = row.right if plan.mode == "left_to_right" else row.left
            if entry and entry.kind == "file":
                total += 2 * entry.size
    return total


class Estimator:
    """Accumulates per-phase byte progress into a running total, a speed and an ETA."""

    def __init__(self, total=0, window=15.0, clock=time.monotonic):
        self.total = total
        self.window = window
        self.clock = clock
        self.finished = 0
        self.key = None
        self.key_total = 0
        self.current = 0
        self.samples = deque()

    @property
    def done(self):
        return self.finished + self.current

    def update(self, phase, path, processed, size):
        """Feed one progress report. Reports may be throttled, so a phase that is left
        counts as complete with its full size."""
        if phase not in BYTE_PHASES or size <= 0:
            return
        key = (phase, path)
        if key != self.key:
            if self.key is not None:
                self.finished += self.key_total
            self.key, self.key_total, self.current = key, size, 0
        self.current = min(processed, size)
        now = self.clock()
        self.samples.append((now, self.done))
        while len(self.samples) > 2 and now - self.samples[0][0] > self.window:
            self.samples.popleft()

    def speed(self):
        """Bytes per second over the recent window, or None until there are 2 s of data."""
        if len(self.samples) < 2:
            return None
        (t0, d0), (t1, d1) = self.samples[0], self.samples[-1]
        if t1 - t0 < 2:
            return None
        return max(0.0, (d1 - d0) / (t1 - t0))

    def remaining(self):
        """Estimated seconds until the whole plan is done, or None when unknown."""
        rate = self.speed()
        if not self.total or not rate:
            return None
        return max(0.0, (self.total - self.done) / rate)

    def fraction(self):
        return min(1.0, self.done / self.total) if self.total else None
