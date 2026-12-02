"""Bounded, opt-in full-depth ingress capture for one broker account.

Never performs disk I/O or broker calls on the shared reader. A consumer must
drain in sequence and persist outside the callback. Overflow/reconnect creates
an explicit discontinuity; no open paper path may cross that boundary.
"""
from collections import deque
from copy import deepcopy
from dataclasses import dataclass
from typing import Mapping, Sequence

from .scanner import Snapshot


@dataclass(frozen=True)
class Frame:
    sequence: int
    received_unix_ms: int
    snapshot: Snapshot


class Capture:
    def __init__(self, tokens: Sequence[int], capacity: int = 4096, *, forward_partial_ticks: bool = False):
        if (not tokens or len(tokens) > 512 or
                any(type(t) is not int or t <= 0 for t in tokens)):
            raise ValueError("invalid capture universe")
        if type(capacity) is not int or not 1 <= capacity <= 16384:
            raise ValueError("invalid capture capacity")
        if type(forward_partial_ticks) is not bool:
            raise ValueError("invalid partial tick policy")
        self.forward_partial_ticks = forward_partial_ticks
        self.tokens = frozenset(tokens)
        self.capacity = capacity
        self._frames = deque()
        self.connected = False
        self.epoch = 0
        self.sequence = 0
        self.dropped = 0
        self.invalid = 0

    def transition(self, connected: bool):
        if type(connected) is not bool:
            raise ValueError("invalid connection state")
        if connected != self.connected:
            self.epoch += 1
            self.connected = connected

    def push(self, ticks: Sequence[Mapping], *, received_ms: int, unix_ms: int):
        if not self.connected:
            return
        if any(type(v) is not int or v < 0 for v in (received_ms, unix_ms)):
            raise ValueError("invalid ingress clock")
        for tick in ticks:
            token = tick.get("instrument_token")
            if type(token) is not int or token not in self.tokens:
                continue
            if tick.get("mode") != "full":
                self.invalid += 1
                if not self.forward_partial_ticks:
                    self.epoch += 1
                    continue
                # Live signals invalidate only the affected instrument; carry the
                # partial packet in sequence so the consumer sees the gap.
            if len(self._frames) == self.capacity:
                self.dropped += len(self._frames)
                self._frames.clear()
                self.epoch += 1
            self.sequence += 1
            self._frames.append(Frame(self.sequence, unix_ms,
                Snapshot(deepcopy(dict(tick)), received_ms, self.epoch)))

    def drain(self) -> tuple[Frame, ...]:
        result = tuple(self._frames)
        self._frames.clear()
        return result

    def status(self) -> dict:
        return dict(connected=self.connected, epoch=self.epoch,
                    sequence=self.sequence, buffered=len(self._frames),
                    dropped=self.dropped, invalid=self.invalid,
                    token_count=len(self.tokens))
