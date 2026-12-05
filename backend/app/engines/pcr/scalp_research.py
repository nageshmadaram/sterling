"""Offline stock-option scalp hypothesis and displayed-depth replay.

An adapter must establish instrument metadata, stream identity and receipt
provenance. These pure functions do not establish broker entitlement, clock
synchronization or packet completeness. No endpoint, subscription or order path.
All outcomes are hypothetical and unqualified, including fixture stream results.
"""
from dataclasses import dataclass
from fractions import Fraction
from datetime import date
from app.engines.pcr.execution_economics import (
    EconomicsError, book_fill, entry_cap, net_points, scalar, quantity,
)
from app.engines.pcr.sampled_replay import day

VERSION = "pcr-stock-scalp-hypothesis-v1"


@dataclass(frozen=True)
class Contract:
    provider: str
    account: str
    venue: str
    underlying: str
    symbol: str
    token: int
    expiry: str
    side: str
    lot_size: int
    tick_size: float
    instrument_kind: str


@dataclass(frozen=True)
class Tick:
    contract: Contract
    stream_id: str
    sequence: int
    source_ms: int
    receipt_ms: int
    spot: float
    spot_source_ms: int
    bid: float
    ask: float
    buy_depth: list
    sell_depth: list
    transport: str


@dataclass(frozen=True)
class Rules:
    lots: int
    round_trip_cost: float
    target_points: float
    loss_budget: float
    scenario_exit_price: float
    max_spread_points: float
    max_source_lag_ms: int
    max_gap_ms: int
    min_entry_delay_ms: int
    max_entry_delay_ms: int
    min_bid_velocity: float
    min_bid_acceleration: float
    stop_points: float
    max_hold_ms: int
    exit_mode: str
    trail_activation_points: float
    trail_distance_points: float
    structure_exit: bool


def bounded_ms(value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise EconomicsError("Invalid explicit time bound")
    return value


def validate_rules(r):
    if not isinstance(r,Rules) or type(r.lots) is not int or not 1 <= r.lots <= 20:
        raise EconomicsError("Explicit bounded scalp rules required")
    if scalar(r.target_points) < 1:
        raise EconomicsError("Net target must be at least one premium point")
    for value in (r.loss_budget,r.max_spread_points,r.min_bid_velocity,
                  r.stop_points,r.trail_activation_points,r.trail_distance_points):
        scalar(value)
    for value in (r.round_trip_cost,r.scenario_exit_price,r.min_bid_acceleration):
        scalar(value,zero=True)
    bounded_ms(r.max_source_lag_ms,10_000)
    bounded_ms(r.max_gap_ms,30_000)
    bounded_ms(r.min_entry_delay_ms,30_000)
    bounded_ms(r.max_entry_delay_ms,60_000)
    bounded_ms(r.max_hold_ms,600_000)
    if (r.min_entry_delay_ms > r.max_entry_delay_ms or r.exit_mode not in ("fixed_target","trailing")
            or type(r.structure_exit) is not bool):
        raise EconomicsError("Invalid timing or exit mode")
    if r.trail_activation_points < r.target_points:
        raise EconomicsError("Trailing activation cannot precede the net target")


def validate_contract(c):
    if (not isinstance(c,Contract) or c.provider != "kite" or c.venue != "NFO"
            or c.instrument_kind != "stock_option" or c.side not in ("call","put")
            or not all(isinstance(s,str) and 0<len(s)<=128 for s in (c.account,c.underlying,c.symbol))
            or type(c.token) is not int or not 0<c.token<=2**53-1):
        raise EconomicsError("Verified stock-option identity required")
    quantity(c.lot_size)
    scalar(c.tick_size)
    try:
        if date.fromisoformat(c.expiry).isoformat()!=c.expiry:
            raise ValueError()
    except (TypeError,ValueError):
        raise EconomicsError("Exact listed expiry required") from None


def clock(t):
    if type(t) is not int or not 0<t<4_102_444_800_000:
        raise EconomicsError("Invalid observation clock")


def observation(t,r,session_allowed):
    if not isinstance(t,Tick) or t.transport!="stream":
        raise EconomicsError("True streaming evidence required; sampled REST is ineligible")
    validate_contract(t.contract)
    if not isinstance(t.stream_id,str) or not t.stream_id or len(t.stream_id)>128 or type(t.sequence) is not int or t.sequence<0:
        raise EconomicsError("Ordered stream identity required")
    for stamp in (t.source_ms,t.receipt_ms,t.spot_source_ms):
        clock(stamp)
    if not (0<=t.receipt_ms-t.source_ms<=r.max_source_lag_ms
            and 0<=t.receipt_ms-t.spot_source_ms<=r.max_source_lag_ms):
        raise EconomicsError("Missing, future or stale source observation")
    session=day(t.source_ms)
    if (session>=t.contract.expiry or day(t.receipt_ms)!=session or day(t.spot_source_ms)!=session
            or not all(session_allowed(stamp,t.contract.venue) for stamp in (t.source_ms,t.receipt_ms,t.spot_source_ms))):
        raise EconomicsError("Regular non-expiry stock-option session required")
    scalar(t.spot)
    bid,ask=scalar(t.bid),scalar(t.ask)
    if bid>ask:
        raise EconomicsError("Crossed book")
    size=quantity(t.contract.lot_size*r.lots)
    # Broker buy-depth consists of bids; sell-depth consists of asks.
    buy=book_fill(t.sell_depth,size,tick_size=t.contract.tick_size,side="buy")
    sell=book_fill(t.buy_depth,size,tick_size=t.contract.tick_size,side="sell")
    if not t.buy_depth or not t.sell_depth or scalar(t.buy_depth[0]["price"])!=bid or scalar(t.sell_depth[0]["price"])!=ask:
        raise EconomicsError("Depth and top of book disagree")
    return {"buy":buy,"sell":sell,"size":size}


def continuity(a,b,r):
    if (a.contract!=b.contract or a.stream_id!=b.stream_id or b.sequence!=a.sequence+1
            or not 0<b.receipt_ms-a.receipt_ms<=r.max_gap_ms
            or b.source_ms<a.source_ms or b.spot_source_ms<a.spot_source_ms
            or day(a.receipt_ms)!=day(b.receipt_ms)):
        raise EconomicsError("Stream continuity, identity or receipt cadence failed")


def wait(reason):
    return {"version":VERSION,"status":"wait","reason":reason,"qualified":False}


def discover(ticks,*,rules,session_allowed):
    validate_rules(rules)
    if not callable(session_allowed) or len(ticks)!=3:
        raise EconomicsError("Three ordered decision ticks and explicit session policy required")
    try:
        books=[observation(t,rules,session_allowed) for t in ticks]
        a,b,c=ticks
        continuity(a,b,rules)
        continuity(b,c,rules)
    except EconomicsError as exc:
        return wait(str(exc))
    if any(x["buy"] is None or x["sell"] is None for x in books):
        return wait("Insufficient full-quantity displayed depth")
    dt0=Fraction(b.receipt_ms-a.receipt_ms,1000)
    dt1=Fraction(c.receipt_ms-b.receipt_ms,1000)
    p0,p1,p2=(x["sell"]["vwap"] for x in books)
    v0,v1=(p1-p0)/dt0,(p2-p1)/dt1
    acc=(v1-v0)/((dt0+dt1)/2)
    direction=1 if c.contract.side=="call" else -1
    aligned=all(direction*(scalar(y.spot)-scalar(x.spot))>0 and y.spot_source_ms>x.spot_source_ms
                for x,y in ((a,b),(b,c)))
    size=books[-1]["size"]
    cap=entry_cap(exit_scenario=rules.scenario_exit_price,target_points=rules.target_points,
                  round_trip_cost=rules.round_trip_cost,size=size,tick_size=c.contract.tick_size,
                  loss_budget=rules.loss_budget)
    checks={
        "spot_alignment":aligned,
        "premium_velocity":v0>0 and v1>=scalar(rules.min_bid_velocity),
        "premium_acceleration":acc>=scalar(rules.min_bid_acceleration,zero=True),
        "depth_spread":books[-1]["buy"]["vwap"]-p2<=scalar(rules.max_spread_points),
        "scenario_entry_cap":cap>0 and books[-1]["buy"]["worst_price"]<=cap,
    }
    return {"version":VERSION,"status":"candidate" if all(checks.values()) else "wait",
            "reason":None if all(checks.values()) else "One or more research conditions failed",
            "qualified":False,"decision_receipt_ms":c.receipt_ms,"checks":checks,
            "quantity":size,"preferred_lot_size":c.contract.lot_size>1000,
            "bid_velocity_points_per_second":float(v1),"bid_acceleration_points_per_second2":float(acc),
            "entry_cap":float(cap),"decision_ask_vwap":float(books[-1]["buy"]["vwap"]),
            "scenario_exit_price":rules.scenario_exit_price,"decision_spot":c.spot,
            "pcr_context":None,"scenario_validated":False}


def evaluate(ticks,*,rules,session_allowed):
    """Replay only later observations; gaps/terminal marks are not realized P&L."""
    if not isinstance(ticks,list) or not 5<=len(ticks)<=2000:
        raise EconomicsError("Three context ticks and two or more future ticks required")
    decision=discover(ticks[:3],rules=rules,session_allowed=session_allowed)
    out={"version":VERSION,"qualified":False,"decision":decision,"status":"no_candidate",
         "entry_ms":None,"entry_debit":None,"exit_ms":None,"exit_credit":None,
         "net_pnl":None,"net_points":None,"reason":decision["reason"],
         "last_mark_net_points":None,"mfe_points":None,"mae_points":None,"missed_entry_quotes":0}
    if decision["status"]!="candidate":
        return out
    last=ticks[2]
    entry=None
    cap=entry_cap(exit_scenario=rules.scenario_exit_price,target_points=rules.target_points,
                  round_trip_cost=rules.round_trip_cost,size=decision["quantity"],tick_size=last.contract.tick_size,
                  loss_budget=rules.loss_budget)
    peak,trough=None,None
    def finish(status,reason):
        out.update(status=status,reason=reason)
        return out
    for tick in ticks[3:]:
        try:
            book=observation(tick,rules,session_allowed)
            continuity(last,tick,rules)
        except EconomicsError as exc:
            return finish("incomplete",str(exc))
        last=tick
        direction=1 if tick.contract.side=="call" else -1
        structure_failed=direction*(scalar(tick.spot)-scalar(decision["decision_spot"]))<0
        if entry is None:
            if rules.structure_exit and structure_failed:
                return finish("missed_entry","Decision spot structure invalidated before entry")
            elapsed=tick.receipt_ms-decision["decision_receipt_ms"]
            if elapsed>rules.max_entry_delay_ms:
                return finish("missed_entry","No observed admissible entry before deadline")
            if elapsed<rules.min_entry_delay_ms or tick.source_ms<decision["decision_receipt_ms"]:
                continue
            if (book["buy"] is None or book["sell"] is None or book["buy"]["worst_price"]>cap
                    or book["buy"]["vwap"]-book["sell"]["vwap"]>scalar(rules.max_spread_points)):
                out["missed_entry_quotes"]+=1
                continue
            entry=book["buy"]["amount"]
            out.update(entry_ms=tick.receipt_ms,entry_debit=float(entry))
        if book["sell"] is None:
            return finish("incomplete","Full-quantity exit depth unavailable")
        mark=net_points(debit=entry,credit=book["sell"]["amount"],
                        round_trip_cost=rules.round_trip_cost,size=book["size"])
        peak=mark if peak is None else max(peak,mark)
        trough=mark if trough is None else min(trough,mark)
        out.update(last_mark_net_points=float(mark),mfe_points=float(peak),mae_points=float(trough))
        if tick.receipt_ms==out["entry_ms"]:
            continue  # Never enter and exit on the same observation.
        reason=None
        if mark<=-scalar(rules.stop_points):
            reason="observed_stop"
        elif rules.structure_exit and structure_failed:
            reason="observed_structure_exit"
        elif rules.exit_mode=="fixed_target" and mark>=scalar(rules.target_points):
            reason="observed_net_target"
        elif (rules.exit_mode=="trailing" and peak>=scalar(rules.trail_activation_points)
                and mark<=peak-scalar(rules.trail_distance_points)):
            reason="observed_trailing_exit"
        elif tick.receipt_ms-out["entry_ms"]>=rules.max_hold_ms:
            reason="observed_time_exit"
        if reason:
            out.update(exit_ms=tick.receipt_ms,exit_credit=float(book["sell"]["amount"]),
                       net_points=float(mark),net_pnl=float(mark*book["size"]))
            return finish("completed",reason)
    return finish("incomplete","Capture sequence ended before an observable exit or entry deadline")
