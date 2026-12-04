"""S02/S10 source-oriented position-management research state machine.

All quantities describe a hypothetical long option, never actual holdings or
broker orders. Partial fractions and trailing measurements require a reviewed
experiment policy; the source does not give an exact universal fraction.
"""
from dataclasses import dataclass,replace
from datetime import datetime,date
from zoneinfo import ZoneInfo
from math import floor
from . import _aware,_positive
from .lifecycle import Expansion


@dataclass(frozen=True)
class Policy:
    revision:str
    partial_fraction:float
    burst_max_sessions:int
    weak_expansion_reduce_two_thirds:bool=False


@dataclass(frozen=True)
class PositionState:
    signal_id:str
    side:str
    horizon:str
    original_lots:int
    remaining_lots:int
    lot_size:int
    entry_ask:float
    underlying_stop:float
    option_protection_reference:float|None
    partial_taken:bool
    last_observed_at:datetime
    awaiting_fresh_setup:bool=False


@dataclass(frozen=True)
class Evidence:
    at:datetime
    spot:float|None
    bid:float|None
    fresh_paired_book:bool
    bid_quantity:int|None
    pivot_lost:bool|None
    strength_confirmed:bool|None
    expansion:Expansion
    entry_session_ending:bool
    intraday_exit_deadline:bool
    sessions_held:int
    proposed_structural_trail:float|None
    trail_confirmed:bool
    protection_feasible:bool
    reentry_confirmed:bool=False


@dataclass(frozen=True)
class Update:
    state:PositionState
    action:str
    lots:int
    bid_reference:float|None
    reason:str
    research_only:bool=True


def advance(s:PositionState,e:Evidence,p:Policy,*,last_holding_date:date|None=None)->Update:
    """No simulated fill is asserted; caller persists decisions separately.

    Stops have priority. A missing bid does not suppress structural exit
    instructions, but it prevents recording an observed exit price.
    A partial reference requires executable displayed bid size. A one-lot
    position cannot be split, so it stays intact until another exit rule.
    """
    if (not isinstance(s.signal_id,str) or not s.signal_id.strip()
            or s.side not in ("CE","PE") or s.horizon not in
            ("INTRADAY","BURST","SWING","BTST")
            or not all(type(x) is int for x in
                       (s.original_lots,s.remaining_lots,s.lot_size))
            or not 0<=s.remaining_lots<=s.original_lots or s.original_lots<1 or s.lot_size<1
            or not all(_positive(x) for x in (s.entry_ask,s.underlying_stop))
            or (s.option_protection_reference is not None and not _positive(s.option_protection_reference))
            or not _aware(s.last_observed_at) or not _aware(e.at) or e.at<=s.last_observed_at
            or type(e.sessions_held) is not int or e.sessions_held<1
            or not isinstance(p.revision,str) or not p.revision.strip()
            or not _positive(p.partial_fraction) or p.partial_fraction>=1
            or type(p.burst_max_sessions) is not int or not 3<=p.burst_max_sessions<=5):
        raise ValueError("invalid management state or policy")
    if last_holding_date is not None and type(last_holding_date) is not date:
        raise ValueError("invalid holding boundary")
    s=replace(s,last_observed_at=e.at)
    def outcome(action,reason,lots=0,bid=None,state=None):
        return Update(state or s,action,lots,bid,reason)
    if not s.remaining_lots:
        return outcome("CLOSED","TERMINAL")
    def executable(lots):
        return (e.fresh_paired_book is True and _positive(e.bid)
                and type(e.bid_quantity) is int and e.bid_quantity>=lots*s.lot_size)
    def exit_all(reason):
        n=s.remaining_lots
        return outcome("SELL_TO_CLOSE",reason,n,e.bid if executable(n) else None,
                       replace(s,remaining_lots=0))
    today=e.at.astimezone(ZoneInfo("Asia/Kolkata")).date()
    if last_holding_date is not None:
        if today>last_holding_date:
            # A late observation cannot reconstruct an executable exit on
            # the missed deadline. Terminate the research reference as
            # unresolved rather than claiming a subsequent-day fill.
            return outcome("SELL_TO_CLOSE","HOLDING_DEADLINE_MISSED",s.remaining_lots,None,
                           replace(s,remaining_lots=0))
        if today==last_holding_date and e.intraday_exit_deadline is True:
            return exit_all("LAST_HOLDING_SESSION_DEADLINE")
    sign=1 if s.side=="CE" else -1
    if e.pivot_lost is True:
        return exit_all("PIVOT_LOST")
    if _positive(e.spot) and sign*(e.spot-s.underlying_stop)<=0:
        return exit_all("UNDERLYING_STOP")
    if s.option_protection_reference is not None and e.fresh_paired_book is True and _positive(e.bid) and e.bid<=s.option_protection_reference:
        return exit_all("OPTION_PROTECTION_REFERENCE")
    if s.horizon=="INTRADAY" and e.intraday_exit_deadline is True:
        return exit_all("INTRADAY_DEADLINE")
    if s.horizon=="BURST" and e.sessions_held>=p.burst_max_sessions and e.intraday_exit_deadline is True:
        return exit_all("BURST_RESEARCH_HORIZON")
    if s.awaiting_fresh_setup:
        if e.reentry_confirmed is True:
            s=replace(s,awaiting_fresh_setup=False)
        elif e.sessions_held>1 and e.intraday_exit_deadline is True:
            return exit_all("NO_FRESH_SETUP")
        else:
            return outcome("REVIEW_REQUIRED","AWAITING_FRESH_SETUP")
    if s.horizon in ("BURST","SWING") and e.entry_session_ending is True and e.sessions_held==1:
        if e.expansion in (Expansion.WEAK,Expansion.NONE):
            if (e.expansion is Expansion.WEAK and p.weak_expansion_reduce_two_thirds is True
                    and s.remaining_lots>=3 and not s.partial_taken):
                n=(2*s.remaining_lots)//3
                if executable(n):
                    return outcome("SELL_PARTIAL","WEAK_EXPANSION_REDUCE",n,e.bid,
                        replace(s,remaining_lots=s.remaining_lots-n,
                                partial_taken=True,awaiting_fresh_setup=True))
            return exit_all("ENTRY_DAY_EXPANSION_FAILED")
        if e.expansion is Expansion.STRONG:
            if (e.protection_feasible is True and executable(s.remaining_lots)
                    and e.bid>s.entry_ask and s.option_protection_reference is None):
                return outcome("PROTECT_AT_ENTRY_REFERENCE","STRONG_EXPANSION",
                    state=replace(s,option_protection_reference=s.entry_ask))
            if s.option_protection_reference is None:
                return outcome("REVIEW_REQUIRED","OVERNIGHT_PROTECTION_UNCONFIRMED")
        elif e.expansion is Expansion.UNKNOWN:
            return outcome("REVIEW_REQUIRED","EXPANSION_UNKNOWN")
    if e.pivot_lost is not False or not _positive(e.spot):
        return outcome("REVIEW_REQUIRED","STRUCTURE_UNKNOWN")
    if e.trail_confirmed is True and _positive(e.proposed_structural_trail):
        trail=e.proposed_structural_trail
        if sign*(trail-s.underlying_stop)>0 and sign*(e.spot-trail)>0:
            return outcome("TIGHTEN_STRUCTURAL_TRAIL","CONFIRMED_STRUCTURE",
                           state=replace(s,underlying_stop=trail))
    partial_window=(s.horizon in ("BURST","SWING") and e.sessions_held==1
                    or s.horizon=="BTST" and e.sessions_held==2)
    if partial_window and e.strength_confirmed is True and not s.partial_taken:
        n=min(s.remaining_lots-1,floor(s.original_lots*p.partial_fraction))
        if n>0 and executable(n) and e.bid>s.entry_ask:
            return outcome("SELL_PARTIAL","STRENGTH_OBSERVED",n,e.bid,
                           replace(s,remaining_lots=s.remaining_lots-n,partial_taken=True))
    return outcome("HOLD" if e.fresh_paired_book is True else "REVIEW_REQUIRED",
                   "NO_CONFIRMED_EXIT" if e.fresh_paired_book is True else "QUOTE_UNCONFIRMED")
