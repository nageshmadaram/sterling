"""Restart-safe management of VECTOR research references.

This records theoretical directives, not fills or broker holdings.
One transaction appends a directive and its post-decision state; sequence
conflicts require reload, never blind retry. No automatic order authority.
"""
from dataclasses import asdict,replace
from datetime import datetime,timezone,date
from . import _aware,_positive
from .journal import Progress
from .scanner import Scanner,Spot,_fresh_spot,_clock_ms
from .option_reference import ContractQuote
from .position_management import PositionState,Evidence,Policy,advance


def _encode(state):
    d=asdict(state)
    d["last_observed_at"]=state.last_observed_at.isoformat()
    return d


def observe(scanner:Scanner,sid:str,evidence:Evidence,spot:Spot|None,
            quote:ContractQuote|None,policy:Policy,*,max_age_seconds:float):
    """Load original contract and durable state; revalidate observations.

    The server supplies reviewed structural/session evidence. Prices and
    book freshness are derived from matching market observations instead.
    Existing legacy records lacking exact contract identity cannot be
    upgraded by guessing their lot sizes or prior partial exits.
    """
    e=scanner.journal.read_entry(scanner.owner,scanner.account,sid)
    last=scanner.journal.latest(scanner.owner,scanner.account,sid)
    if e.lot_size is None or e.underlying_token is None:
        raise ValueError("original contract identity unavailable")
    if last is not None and last.kind=="EXIT":
        raise ValueError("terminal reference")
    if last is None:
        lots=e.units//e.lot_size
        state=PositionState(sid,e.side,e.horizon,lots,lots,e.lot_size,
                            e.entry_ask,e.underlying_stop,None,False,
                            datetime.fromtimestamp(e.timestamp_ms/1000,timezone.utc))
        sequence=1
        previous_sessions=1
    else:
        snap=last.management
        if not isinstance(snap,dict) or snap.get("policy")!=asdict(policy):
            raise ValueError("management policy mismatch or legacy lifecycle")
        data=dict(snap["state"])
        data["last_observed_at"]=datetime.fromisoformat(data["last_observed_at"])
        state=PositionState(**data)
        if (state.signal_id!=sid or state.side!=e.side or state.horizon!=e.horizon
                or state.lot_size!=e.lot_size or state.original_lots*state.lot_size!=e.units
                or state.entry_ask!=e.entry_ask or _clock_ms(state.last_observed_at)!=last.timestamp_ms):
            raise ValueError("management state identity mismatch")
        sequence=last.sequence+1
        previous_sessions=snap["sessions_held"]
    now=evidence.at
    if (not _aware(now) or not _positive(max_age_seconds)
            or _clock_ms(now)<=_clock_ms(state.last_observed_at)
            or type(evidence.sessions_held) is not int
            or evidence.sessions_held<previous_sessions):
        raise ValueError("invalid management observation clock")
    fresh=(spot is not None and spot.token==e.underlying_token
           and _fresh_spot(spot,e.underlying,now,max_age_seconds))
    paired=(fresh and quote is not None and quote.token==e.token
            and quote.underlying==e.underlying and quote.symbol==e.contract
            and quote.side==e.side and quote.strike==e.strike
            and quote.expiry.isoformat()==e.expiry and quote.lot_size==e.lot_size
            and _positive(quote.bid) and _positive(quote.ask) and quote.ask>quote.bid
            and type(quote.bid_quantity) is int and quote.bid_quantity>0
            and _aware(quote.exchange_at) and _aware(quote.observed_at)
            and quote.exchange_at<=quote.observed_at<=now
            and (now-quote.exchange_at).total_seconds()<=max_age_seconds
            and abs((quote.exchange_at-spot.exchange_at).total_seconds())
                <=scanner.policy.max_pair_skew_seconds)
    checked=replace(evidence,spot=spot.price if fresh else None,
                    bid=quote.bid if paired else None,
                    bid_quantity=quote.bid_quantity if paired else None,
                    fresh_paired_book=bool(paired))
    update=advance(state,checked,policy,last_holding_date=
                   date.fromisoformat(e.last_holding_date) if e.last_holding_date else None)
    kind={"SELL_TO_CLOSE":"EXIT","SELL_PARTIAL":"PARTIAL",
          "PROTECT_AT_ENTRY_REFERENCE":"PROTECTION",
          "TIGHTEN_STRUCTURAL_TRAIL":"PROTECTION"}.get(update.action,
           "TRACKING" if update.action=="HOLD" and paired else "UNCONFIRMED")
    bid=update.bid_reference if kind in ("EXIT","PARTIAL") else quote.bid if paired else None
    event=Progress(sequence,_clock_ms(now),kind,update.reason,bid,
                   spot.price if fresh else None,
                   {"state":_encode(update.state),"policy":asdict(policy),
                    "action":update.action,"lots":update.lots,
                    "sessions_held":evidence.sessions_held,
                    "reference_only":True})
    scanner.journal.append(scanner.owner,scanner.account,sid,event)
    return event
