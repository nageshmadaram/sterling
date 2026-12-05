"""Research-only option reference selection; no broker or order dependencies.

All numeric limits are explicit experiment inputs, not source-document rules.
The adapter must provide actual broker instrument master and quote evidence.
"""
from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite
from zoneinfo import ZoneInfo

IST=ZoneInfo("Asia/Kolkata")
from . import Candidate, Decision, evaluate, _aware, _positive


@dataclass(frozen=True)
class ContractQuote:
    token: int
    underlying: str
    symbol: str
    side: str
    strike: float
    expiry: date
    lot_size: int
    bid: float
    ask: float
    bid_quantity: int
    ask_quantity: int
    observed_at: datetime
    exchange_at: datetime


@dataclass(frozen=True)
class Policy:
    revision: str
    max_age_seconds: float
    max_spread_pct: float
    max_premium_cost: float
    max_strike_distance_pct: float
    last_holding_date: date
    lots: int


@dataclass(frozen=True)
class Reference:
    quote: ContractQuote
    entry_reference: float
    exit_reference: float
    units: int
    estimated_entry_cost: float
    policy_revision: str
    research_only: bool = True


def choose(c: Candidate, spot: float, quotes: tuple[ContractQuote, ...],
           policy: Policy) -> Reference | None:
    """Pick a feasible quote for a qualified candidate; no fabricated fills.

    Selection is a research baseline: nearest strike, tighter spread, then
    earlier eligible expiry and stable token. No default policy or limits.
    """
    return _choose_qualified(c.underlying, c.as_of, evaluate(c), spot, quotes, policy)


def _choose_qualified(underlying: str, as_of: datetime, d: Decision, spot: float,
                      quotes: tuple[ContractQuote, ...], policy: Policy) -> Reference | None:
    """Internal research selector; caller must use a real qualification decision."""
    if not d.eligible or not _aware(as_of) or not _positive(spot):
        return None
    if not (isinstance(policy.revision, str) and policy.revision.strip()
            and all(_positive(x) for x in (policy.max_age_seconds,
                    policy.max_spread_pct, policy.max_premium_cost,
                    policy.max_strike_distance_pct))
            and type(policy.lots) is int and policy.lots > 0
            and type(policy.last_holding_date) is date
            and policy.last_holding_date >= as_of.astimezone(IST).date()):
        return None
    # Overnight policies must specify a later calendar date. Session/expiry
    # calendar and full-horizon eligibility are separate adapter requirements.
    if d.horizon == "INTRADAY" and policy.last_holding_date != as_of.astimezone(IST).date():
        return None
    if d.horizon != "INTRADAY" and policy.last_holding_date <= as_of.astimezone(IST).date():
        return None
    candidates = []
    # Duplicate tokens are ambiguous; reject them rather than taking a
    # potentially stale or mismatched record.
    counts = {}
    for q in quotes:
        counts[q.token] = counts.get(q.token, 0) + 1
    for q in quotes:
        if (type(q.token) is not int or q.token <= 0 or counts[q.token] != 1
                or q.underlying != underlying or q.side != d.option_side
                or not isinstance(q.symbol, str) or not q.symbol.strip()
                or type(q.expiry) is not date or q.expiry < policy.last_holding_date
                or type(q.lot_size) is not int or q.lot_size <= 0
                or not all(_positive(x) for x in (q.strike, q.bid, q.ask))
                or q.ask <= q.bid
                or not _aware(q.observed_at) or not _aware(q.exchange_at)
                or not q.exchange_at <= q.observed_at <= as_of):
            continue
        if (as_of-q.exchange_at).total_seconds() > policy.max_age_seconds:
            continue
        units = q.lot_size * policy.lots
        if (type(q.bid_quantity) is not int or type(q.ask_quantity) is not int
                or min(q.bid_quantity, q.ask_quantity) < units):
            continue
        distance = 100 * abs(q.strike - spot) / spot
        spread = 100 * (q.ask - q.bid) / q.ask
        cost = units * q.ask
        if not all(isfinite(x) for x in (distance, spread, cost)):
            continue
        if (distance > policy.max_strike_distance_pct
                or spread > policy.max_spread_pct or cost > policy.max_premium_cost):
            continue
        candidates.append(((distance, spread, q.expiry, q.token),
                           Reference(q, q.ask, q.bid, units, cost, policy.revision)))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None
