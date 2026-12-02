"""Operator-only phase reporting; never substitutes for a successful gate."""
from __future__ import annotations

from contextlib import contextmanager
import sys
import threading
import time


class OperationProgress:
    def __init__(self, operation: str, *, enabled: bool, interval: float = 15.0):
        if interval <= 0:
            raise ValueError("Heartbeat interval must be positive")
        self.operation = operation
        self.enabled = enabled
        self.interval = interval
        self.started = time.monotonic()
        self._phase = "initialising"
        self._phase_started = self.started
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def _emit(self, heartbeat: bool = False) -> None:
        if not self.enabled:
            return
        with self._lock:
            now = time.monotonic()
            kind = "still running; progress not established" if heartbeat else "phase"
            message = (
                f"[sterlingctl {self.operation}] {kind}: {self._phase} "
                f"| elapsed={now - self.started:.1f}s "
                f"| phase_elapsed={now - self._phase_started:.1f}s"
            )
            # Diagnostics must not change the gate outcome or JSON stdout.
            try:
                print(message, file=sys.stderr, flush=True)
            except (OSError, ValueError):
                pass

    def phase(self, label: str) -> None:
        with self._lock:
            self._phase = label
            self._phase_started = time.monotonic()
        self._emit()

    def _heartbeat(self) -> None:
        while not self._stop.wait(self.interval):
            self._emit(heartbeat=True)

    @contextmanager
    def running(self):
        worker = None
        if self.enabled:
            self._emit()
            worker = threading.Thread(target=self._heartbeat, daemon=True,
                                      name="sterlingctl-progress")
            worker.start()
        try:
            yield self
        finally:
            self._stop.set()
            if worker is not None:
                worker.join(timeout=0.2)
