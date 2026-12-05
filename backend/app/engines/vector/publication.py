"""Approved signal-only projection from actual scoped research observations.

Approval is an explicit server-owned release input, never a client request.
It does not enable execution. Research entries admitted before the approved
window, or with unapproved source/policy revisions, cannot become BUY cards.
"""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo
import re
from . import _aware,_positive
from .journal import Entry,Progress,scope_key
from .history_view import project
from .scanner import _clock_ms

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Approval:
    scope:str
    release_sha:str
    receipt_id:str
    valid_from:datetime
    valid_until:datetime
    allowed:tuple[tuple[str,str,str],...] # setup, source revision, entry policy revision

    def valid(self,owner,account,release,now):
        return (self.scope==scope_key(owner,account)
                and isinstance(release,str) and re.fullmatch("[0-9a-f]{40}",release) is not None
                and release==self.release_sha
                and isinstance(self.receipt_id,str) and bool(self.receipt_id.strip())
                and all(_aware(x) for x in (now,self.valid_from,self.valid_until))
                and self.valid_from<=now<self.valid_until
                and bool(self.allowed) and all(isinstance(x,tuple) and len(x)==3
                    and all(isinstance(v,str) and bool(v.strip()) for v in x) for x in self.allowed))


def signals(owner,account,rows,*,approval:Approval,release:str,now:datetime,
            feed,scan_policy,policies,entry_allowed:bool,max_age_seconds:float):
    """Project actual qualified rows; refresh option reference from live depth.

    No fill or broker holding is inferred. A BUY label requires post-entry
    market observations, unchanged contract, valid trigger, entry time
    window and current depth/cost/spread. If the ask is now above the frozen
    entry reference, the card remains tracking, not a new entry instruction.
    EXIT is the persisted strategy directive and may have unknown exit price.
    """
    if (not isinstance(approval,Approval) or not approval.valid(owner,account,release,now)
            or not _positive(max_age_seconds)):
        return []
    result=[]
    checked=project(owner,account,rows,_clock_ms(now))
    for row,view in zip(rows,checked):
        e=Entry(**row["entry"])
        if (e.source_revision is None or not e.source_evidence or e.trigger_level is None
                or type(e.lot_size) is not int or e.lot_size<=0
                or e.last_holding_date is None
                or e.timestamp_ms<_clock_ms(approval.valid_from)
                or e.timestamp_ms>=_clock_ms(approval.valid_until)
                or (e.setup,e.source_revision,e.revision) not in approval.allowed):
            continue
        p=Progress(**row["latest"]) if row["latest"] else None
        view["researchOnly"]=False
        if p is not None and p.kind=="EXIT":
            view["status"]="EXIT"
            result.append(view)
            continue
        policy=policies.get((e.underlying,e.setup))
        u=feed.underlyings.get(e.underlying_token)
        spot,books=feed.paired(e.underlying_token,now,max_age=max_age_seconds,
                               max_skew=scan_policy.max_pair_skew_seconds)
        q=next((q for q in books if q.token==e.token and q.symbol==e.contract
                and q.side==e.side and q.strike==e.strike
                and q.expiry.isoformat()==e.expiry and q.lot_size==e.lot_size),None)
        paired=(u is not None and u.symbol==e.underlying and u.asset==e.asset
                and spot is not None and q is not None
                and min(_clock_ms(spot.exchange_at),_clock_ms(q.exchange_at))>=e.timestamp_ms)
        view["status"]="UNCONFIRMED"
        if paired:
            observed=min(_clock_ms(spot.exchange_at),_clock_ms(q.exchange_at))
            view["quote"]={"observedAtMs":observed,"bid":q.bid,"underlying":spot.price}
            view["status"]="TRACKING"
            sign=1 if e.side=="CE" else -1
            delta=100*sign*(spot.price-e.trigger_level)/e.trigger_level
            intact=p is None
            if p is not None and isinstance(p.management,dict):
                state=p.management.get("state",{})
                intact=(p.kind=="TRACKING" or
                        (p.kind=="UNCONFIRMED" and p.reason=="STRUCTURE_UNKNOWN"))
                intact=(intact and state.get("partial_taken") is False
                        and state.get("awaiting_fresh_setup") is False
                        and state.get("option_protection_reference") is None
                        and type(state.get("remaining_lots")) is int
                        and state.get("remaining_lots")==state.get("original_lots")
                        and state["remaining_lots"]*e.lot_size==e.units)
            eligible=(entry_allowed is True and _clock_ms(now)<e.entry_deadline_ms
                and intact
                and policy is not None and policy.last_holding_date.isoformat()==e.last_holding_date
                and policy.last_holding_date>=now.astimezone(IST).date()
                and q.expiry>=policy.last_holding_date
                and (e.asset!="STOCK" or q.expiry>policy.last_holding_date)
                and 0<delta<=scan_policy.max_chase_pct
                and sign*(spot.price-e.underlying_stop)>0
                and 0<q.bid<q.ask<=e.entry_ask
                and min(q.bid_quantity,q.ask_quantity)>=e.units
                and q.ask*e.units<=policy.max_premium_cost
                and 100*(q.ask-q.bid)/q.ask<=policy.max_spread_pct
                and 100*abs(q.strike-spot.price)/spot.price<=policy.max_strike_distance_pct
                and (now-min(spot.exchange_at,q.exchange_at)).total_seconds()<=policy.max_age_seconds)
            if eligible:
                view["status"]="ENTRY"
        result.append(view)
    return result
