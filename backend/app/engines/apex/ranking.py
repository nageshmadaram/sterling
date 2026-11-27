"""Causal ranking of recent eligible option observations, not probabilities.

No waiting for future quotes, no prediction of executable fills. A peer is
invalidated on a new observation of its underlying or contract. The caller
supplies static strategy eligibility; portfolio capacity is a separate gate.
"""
from dataclasses import dataclass
from decimal import Decimal

from . import _positive


@dataclass(frozen=True)
class Ranked:
    token: int
    underlying: str
    received_ms: int
    score: Decimal
    underlying_return: Decimal
    friction: Decimal
    capital: Decimal


class Ranking:
    def __init__(self, window_ms):
        if type(window_ms) is not int or not 1 <= window_ms <= 5000:
            raise ValueError("invalid ranking window")
        self.window_ms = window_ms
        self.rows = {}

    def clear(self):
        self.rows.clear()

    def discard(self, token):
        self.rows.pop(token, None)

    def invalidate_underlying(self, underlying):
        for token in tuple(self.rows):
            if self.rows[token].underlying == underlying:
                self.discard(token)

    def observe(self, candidate, momentum, now_ms):
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError("invalid ranking clock")
        for value in (momentum.option_velocity, momentum.underlying_return,
                      candidate.friction_points, candidate.capital):
            _positive(value)
        c = candidate.contract
        self.rows[c.token] = Ranked(c.token,c.underlying,now_ms,
            momentum.option_velocity/candidate.friction_points,
            momentum.underlying_return,candidate.friction_points,candidate.capital)

    def snapshot(self, now_ms):
        """Read-only ranking view. Status polling cannot invalidate candidates."""
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError("invalid ranking clock")
        return sorted((r for r in self.rows.values()
                       if 0 <= now_ms-r.received_ms <= self.window_ms),key=lambda r:(
            -r.score,-r.underlying_return,r.friction,r.capital,r.token))

    def ordered(self, now_ms):
        rows = self.snapshot(now_ms)
        # Expiration is exclusively a strategy-state operation.
        self.rows = {r.token:r for r in rows}
        return rows

    def position(self, token, now_ms):
        rows = self.ordered(now_ms)
        for i,row in enumerate(rows,1):
            if row.token == token:
                return {"rank":i,"peers":len(rows),"score":str(row.score)}
        raise ValueError("candidate has no eligible rank")


def validate_window(window, max_age):
    if window is None:
        return
    Ranking(window)
    if window > max_age:
        raise ValueError("ranking window exceeds receipt freshness")
