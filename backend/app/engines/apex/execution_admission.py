"""Prepare an APEX entry from the live scanner; never authorize or send an order."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal as D
import re
from zoneinfo import ZoneInfo

from . import ceil_tick
from .scanner import _decimal

MAX_ENTRY_AGE_MS = 1000
MAX_EXCHANGE_AGE_MS = 5000


@dataclass(frozen=True)
class EntryLimits:
    stop_risk_rupees: D
    premium_loss_rupees: D
    round_trip_cost_points: D
    maximum_book_spread_points: D

    def __post_init__(self):
        for name in vars(self):
            value = _decimal(getattr(self, name))
            if value <= 0:
                raise ValueError("explicit positive execution limits required")
            object.__setattr__(self, name, value)


@dataclass(frozen=True)
class EntryPlan:
    signal_id: str
    generation_id: str
    symbol: str
    exchange: str
    quantity: int
    limit_price: D
    initial_stop: D
    target: D
    planned_stop_risk_rupees: D
    premium_loss_budget_used: D
    valid_until_ms: int
    product: str = "MIS"
    side: str = "BUY"


def _fresh(now, stamp, maximum):
    return type(stamp) is int and 0 <= now-stamp <= maximum


def prepare_entry(engine, *, signal_id, now_ms, connected, epoch,
                  market_phase, limits: EntryLimits) -> EntryPlan:
    """Non-authorizing, one-lot plan using trusted server-owned state only.

    Never feed request JSON into engine, clock, connection or limits. The
    execution owner must revalidate immediately before submission, reserve
    account capital, and own the protection and reconciliation lifecycle.
    Stops do not bound gap losses; full premium risk is budgeted separately.
    """
    if not isinstance(limits, EntryLimits):
        raise ValueError("explicit execution limits required")
    if (connected is not True or type(epoch) is not int or engine.epoch != epoch
            or market_phase != "continuous" or type(now_ms) is not int):
        raise ValueError("continuous synchronized market required")
    if datetime.fromtimestamp(now_ms/1000, ZoneInfo("Asia/Kolkata")).date() != engine.session_date:
        raise ValueError("session identity changed")
    if not isinstance(signal_id, str) or not re.fullmatch("[0-9a-f]{64}", signal_id):
        raise ValueError("invalid durable signal identity")
    matches = [r for r in engine.shadow_active.values() if r.get("durable_id")==signal_id]
    if len(matches)!=1:
        raise ValueError("current durable admission required")
    active = matches[0]
    row = active["emission"]
    if (row.get("signal_policy")!="APEX_C5_PREVIEW_V1"
            or row.get("execution")!="NOT_MODELED" or row.get("outcome_state")!="OBSERVING"
            or active.get("state")!="OBSERVING" or active.get("target_observed") is not False):
        raise ValueError("admission is no longer eligible")
    stamp = row["timestamp_ms"]
    if not _fresh(now_ms, stamp, MAX_ENTRY_AGE_MS):
        raise ValueError("entry admission expired")
    c = engine.contracts.get(row["token"])
    if (c is None or c.exchange!="NFO" or c.segment!="NFO-OPT"
            or c.option_type not in ("CE","PE") or c.expiry<=engine.session_date
            or type(c.lot_size) is not int or c.lot_size<=0
            or row["symbol"]!=c.symbol or row["side"]!=c.option_type
            or row["lot_size"]!=c.lot_size or row["expiry"]!=c.expiry.isoformat()):
        raise ValueError("contract identity mismatch")
    o = engine.display_options.get(c.token)
    s = engine.display_stocks.get(engine.stocks.get(c.underlying))
    for q in (o,s):
        if (not q or not _fresh(now_ms,q.get("quote_ms"),MAX_ENTRY_AGE_MS)
                or not _fresh(now_ms,q.get("exchange_ms"),MAX_EXCHANGE_AGE_MS)):
            raise ValueError("fresh paired executable quotes required")
    if (o["quote_ms"]<stamp or s["quote_ms"]>o["quote_ms"]
            or s["exchange_ms"]>o["exchange_ms"] or active["last_quote_ms"]!=o["quote_ms"]):
        raise ValueError("noncausal or unmatched option observation")
    entry,stop,target,bid,ask,spot,structure,tick,cost = map(_decimal,(
        row["entry"],row["stop"],row["target"],o["bid"],o["ask"],s["ltp"],
        row["structure_level"],c.tick,row["cost_points"]))
    if (tick<=0 or not 0<stop<bid<ask<=entry<target
            or any(p%tick for p in (entry,stop,target,bid,ask))
            or _decimal(active["stop"])!=stop):
        raise ValueError("price, stop or chase constraint failed")
    if (spot<=0 or structure<=0 or (c.option_type=="CE" and spot<=structure)
            or (c.option_type=="PE" and spot>=structure)):
        raise ValueError("underlying structure invalidated")
    if ask-bid>limits.maximum_book_spread_points or limits.round_trip_cost_points<cost:
        raise ValueError("spread or cost allowance exceeded")
    risk=(ask-stop+limits.round_trip_cost_points)*c.lot_size
    premium=(ask+limits.round_trip_cost_points)*c.lot_size
    if risk>limits.stop_risk_rupees or premium>limits.premium_loss_rupees:
        raise ValueError("execution risk budget exceeded")
    return EntryPlan(signal_id,"apex-c5:"+engine.session_date.isoformat(),
                     c.symbol,c.exchange,c.lot_size,ask,stop,
                     max(target,ceil_tick(ask+D("1")+limits.round_trip_cost_points,tick)),
                     risk,premium,min(stamp+MAX_ENTRY_AGE_MS,
                         o["quote_ms"]+MAX_ENTRY_AGE_MS,s["quote_ms"]+MAX_ENTRY_AGE_MS,
                         o["exchange_ms"]+MAX_EXCHANGE_AGE_MS,s["exchange_ms"]+MAX_EXCHANGE_AGE_MS))
