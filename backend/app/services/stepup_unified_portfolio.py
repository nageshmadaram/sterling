"""Pure shared-cash admission for prospective Unified paper research.

Explicit research limits are mandatory. A premium stop is not a guarantee of
maximum loss; the entire paid premium and entry fees are counted as exposure.
No orders, balances fetched from a broker, or changes to account settings.
"""
from dataclasses import dataclass
from math import isfinite


def number(value):
    return type(value) in (int,float) and isfinite(value)


@dataclass(frozen=True)
class Limits:
    capital: float
    max_positions: int
    per_position_cash_fraction: float
    aggregate_cash_fraction: float
    sector_cash_fraction: float
    direction_cash_fraction: float
    max_session_loss_fraction: float
    max_signed_correlation: float = .70
    min_paired_returns: int = 12

    def __post_init__(self):
        if not number(self.capital) or self.capital <= 0:
            raise ValueError("explicit positive research capital required")
        if type(self.max_positions) is not int or self.max_positions <= 0:
            raise ValueError("explicit positive position limit required")
        fractions=(self.per_position_cash_fraction,self.aggregate_cash_fraction,
                   self.sector_cash_fraction,self.direction_cash_fraction,self.max_session_loss_fraction)
        if any(not number(v) or not 0 < v <= 1 for v in fractions):
            raise ValueError("invalid explicit exposure limit")
        if not number(self.max_signed_correlation) or not 0 < self.max_signed_correlation < 1:
            raise ValueError("invalid correlation limit")
        if type(self.min_paired_returns) is not int or self.min_paired_returns < 3:
            raise ValueError("invalid paired return minimum")
        if self.per_position_cash_fraction > self.aggregate_cash_fraction:
            raise ValueError("inconsistent position/aggregate limit")


@dataclass(frozen=True)
class Commitment:
    economic_id: str
    sector: str | None
    side: str
    cash: float

    def __post_init__(self):
        if not isinstance(self.economic_id,str) or not self.economic_id:
            raise ValueError("missing economic identity")
        if self.sector is not None and (not isinstance(self.sector,str) or not self.sector):
            raise ValueError("invalid sector identity")
        if self.side not in ("CE","PE") or not number(self.cash) or self.cash <= 0:
            raise ValueError("invalid long premium commitment")


def admission(limits, existing, candidate, realized_net, *, correlation=None):
    """Include open positions AND reserved entry intents in existing.

    The caller must reconcile those commitments before calling. Missing
    classification is grouped conservatively, not treated as diversification.
    """
    existing=tuple(existing)
    if not number(realized_net):
        return "UNRECONCILED_REALIZED_PNL"
    if realized_net <= -limits.capital*limits.max_session_loss_fraction:
        return "SESSION_LOSS_LIMIT"
    budget=max(0,min(limits.capital,limits.capital+realized_net))
    if len(existing)>=limits.max_positions:
        return "POSITION_LIMIT"
    if any(x.economic_id==candidate.economic_id for x in existing):
        return "DUPLICATE_UNDERLYING"
    if candidate.cash>budget*limits.per_position_cash_fraction:
        return "PER_POSITION_PREMIUM_LIMIT"
    total=sum(x.cash for x in existing)+candidate.cash
    if total>budget*limits.aggregate_cash_fraction:
        return "AGGREGATE_PREMIUM_LIMIT"
    # A sectorless index or unknown classification does not establish
    # independence from any other position: count all existing exposure.
    sector_cash=sum(x.cash for x in existing if candidate.sector is None or x.sector is None or x.sector==candidate.sector)
    if sector_cash+candidate.cash>budget*limits.sector_cash_fraction:
        return "SECTOR_CONCENTRATION_LIMIT"
    direction_cash=sum(x.cash for x in existing if x.side==candidate.side)
    if direction_cash+candidate.cash>budget*limits.direction_cash_fraction:
        return "DIRECTION_CONCENTRATION_LIMIT"
    for x in existing:
        value = correlation(candidate.economic_id,x.economic_id) if correlation is not None else None
        if not number(value) or not -1 <= value <= 1:
            return "CORRELATION_EVIDENCE_UNAVAILABLE"
        signed = value if candidate.side == x.side else -value
        if signed >= limits.max_signed_correlation:
            return "CORRELATED_EXPOSURE_LIMIT"
    return None
