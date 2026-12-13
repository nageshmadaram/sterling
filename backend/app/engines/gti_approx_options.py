"""Point-in-time GTI option research; no order or quote side effects.

The caller must supply a complete authenticated instrument snapshot captured
before the signal and actual minute candles for the selected contract. An
instrument master downloaded today is not historical selection evidence.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import isfinite
from app.engines.gti_approx import IST

@dataclass(frozen=True)
class Contract:
    symbol: str
    token: int
    underlying: str
    expiry: date
    strike: float
    side: str
    lot_size: int

@dataclass(frozen=True)
class PremiumBar:
    time: datetime
    open: float
    high: float
    low: float
    close: float

def _positive(x):
    return type(x) in (float, int) and isfinite(x) and x > 0

def _ist(t):
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return t.astimezone(IST)

def select_itm(contracts, *, captured_at, signal_at, spot, side, underlying,
               snapshot_complete, max_age_seconds=86400):
    """Nearest expiry then nearest strictly ITM strike; explicit research policy.

    Completeness and authenticity must be established by the capture adapter,
    not inferred from a nonempty list. No fallback to ATM/OTM or future masters.
    """
    ts, snap = _ist(signal_at), _ist(captured_at)
    if (snapshot_complete is not True or snap > ts or
            (ts-snap).total_seconds() > max_age_seconds):
        raise ValueError("missing point-in-time contract coverage")
    if underlying not in ("NIFTY", "BANKNIFTY") or side not in ("CE", "PE") or not _positive(spot):
        raise ValueError("invalid option selection")
    eligible = []
    seen = set()
    tokens = set()
    for c in contracts:
        if c.underlying != underlying or c.side != side:
            continue
        if (not c.symbol.startswith("NFO:") or type(c.token) is not int or c.token <= 0
                or type(c.lot_size) is not int or c.lot_size <= 0 or not _positive(c.strike)):
            raise ValueError("invalid contract metadata")
        if c.symbol in seen or c.token in tokens:
            raise ValueError("ambiguous contract metadata")
        seen.add(c.symbol)
        tokens.add(c.token)
        if ts >= datetime.combine(c.expiry, time(15,30), IST):
            continue
        if (side == "CE" and c.strike < spot) or (side == "PE" and c.strike > spot):
            eligible.append(c)
    if not eligible:
        raise ValueError("no eligible ITM option")
    eligible.sort(key=lambda c:(c.expiry,abs(c.strike-spot),c.symbol))
    if len(eligible)>1 and (eligible[0].expiry,eligible[0].strike)==(eligible[1].expiry,eligible[1].strike):
        raise ValueError("ambiguous ITM strike")
    return eligible[0]

def replay_premium(contract, bars, *, signal_at, index_exit_confirmed_at,
                   as_of, slippage_points, total_round_trip_fees, stop_points=35):
    """One-lot long-option simulation, using only actual premium OHLC.

    Entry is the next available scheduled minute open at/after confirmation
    (never the signal candle's earlier open). Index target/stop causes exit at
    the first minute open at/after index exit confirmation. Premium stop can
    exit earlier. OHLC is not executable bid/ask evidence; fees are supplied,
    not estimated here. Missing minutes never bridge a stop or a target.
    """
    start, end, cutoff = map(_ist,(signal_at,index_exit_confirmed_at,as_of))
    if (start.date()!=end.date() or not start<end<=cutoff or
        any(t.second or t.microsecond for t in (start,end)) or
        not time(9,15)<=start.time()<end.time()<time(15,30) or
        contract.expiry<start.date() or contract.side not in ("CE","PE") or
        type(contract.lot_size) is not int or contract.lot_size<=0):
        raise ValueError("invalid same-session research window")
    if not _positive(stop_points) or stop_points>35:
        raise ValueError("invalid premium stop cap")
    if any(type(v) not in (int,float) or not isfinite(v) or v<0
           for v in (slippage_points,total_round_trip_fees)):
        raise ValueError("explicit nonnegative cost inputs required")
    by_time={}
    for b in bars:
        t=_ist(b.time)
        if t.second or t.microsecond or t in by_time:
            raise ValueError("duplicate or off-grid premium candle")
        if t+timedelta(minutes=1)>cutoff:
            raise ValueError("unconfirmed premium candle")
        if not all(_positive(v) for v in (b.open,b.high,b.low,b.close)) or not (
            b.low<=min(b.open,b.close)<=max(b.open,b.close)<=b.high):
            raise ValueError("invalid premium OHLC")
        by_time[t]=b
    entry_bar=by_time.get(start)
    if entry_bar is None:
        raise ValueError("missing entry premium")
    entry=entry_bar.open+slippage_points
    stop=entry-stop_points
    # A nonpositive stop is not an executable protective level.
    if stop<=0:
        raise ValueError("premium too low for configured stop")
    t=start
    while t<=end:
        b=by_time.get(t)
        if b is None:
            raise ValueError("missing premium minute before exit")
        if t==end:
            raw, reason=b.open,"INDEX_EXIT"
        elif b.low<=stop:
            raw, reason=min(b.open,stop),"PREMIUM_SL"
        else:
            t+=timedelta(minutes=1)
            continue
        exit_price=raw-slippage_points
        if exit_price<=0:
            raise ValueError("invalid modeled sell price")
        gross=(exit_price-entry)*contract.lot_size
        net=gross-total_round_trip_fees
        if not all(isfinite(v) for v in (gross,net)):
            raise ValueError("nonfinite P&L")
        return dict(symbol=contract.symbol,side=contract.side,expiry=str(contract.expiry),
                    strike=contract.strike,quantity=contract.lot_size,
                    entry_at=start.isoformat(),entry_premium=entry,premium_stop=stop,
                    exit_at=t.isoformat(),exit_premium=exit_price,exit_reason=reason,
                    gross_pnl=gross,net_pnl=net,fees=total_round_trip_fees,
                    slippage_points_each_side=slippage_points,
                    evidence="actual_premium_ohlc_modeled_fills",
                    executable_fill_verified=False,live_execution=False)
    raise ValueError("unresolved option exit")
