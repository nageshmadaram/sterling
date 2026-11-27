"""Portfolio admission for one independent paper experiment.

Reserve the entire premium plus costs; stop distance is not a loss bound.
Unresolved positions halt admission until the run is independently reconciled.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from . import _positive
from .paper import Result, Status


@dataclass
class Risk:
    capital: Decimal
    daily_loss_limit: Decimal
    max_trades: int
    max_positions: int = 1
    realized: Decimal = Decimal(0)
    trades: int = 0
    halted: bool = False
    reservations: dict = field(default_factory=dict)

    def __post_init__(self):
        _positive(self.capital)
        _positive(self.daily_loss_limit)
        if self.daily_loss_limit > self.capital:
            raise ValueError("loss budget exceeds capital")
        if any(type(n) is not int or n <= 0 for n in
               (self.max_trades,self.max_positions)):
            raise ValueError("invalid portfolio limits")

    def admit(self, token, underlying, premium_risk):
        _positive(premium_risk)
        if (self.halted or self.trades >= self.max_trades or
                len(self.reservations) >= self.max_positions or
                token in self.reservations or
                any(u == underlying for u,_ in self.reservations.values())):
            return False
        reserved = sum((r for _,r in self.reservations.values()), Decimal(0))
        if (reserved + premium_risk > self.capital + min(self.realized,Decimal(0))
                or reserved + premium_risk > self.daily_loss_limit + min(self.realized,Decimal(0))):
            return False
        self.reservations[token] = (underlying,premium_risk)
        self.trades += 1
        return True

    def settle(self, token, result: Result):
        if token not in self.reservations:
            raise ValueError("unknown reservation")
        if result.status == Status.UNRESOLVED:
            self.halted = True
            return
        if result.status == Status.CLOSED:
            if not isinstance(result.net_inr,Decimal) or not result.net_inr.is_finite():
                raise ValueError("missing realized paper P&L")
            self.realized += result.net_inr
        elif result.status != Status.NO_FILL:
            raise ValueError("invalid terminal result")
        del self.reservations[token]
        if self.realized <= -self.daily_loss_limit:
            self.halted = True
