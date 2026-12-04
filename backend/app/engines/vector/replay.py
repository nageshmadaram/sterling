"""Deterministic option-reference replay using the actual VECTOR scanner.

A replay frame contains point-in-time *observations*, not a reconstructed
option premium or future OHLC. Candidate/context construction must use a
reviewed causal adapter. The simulator models reference decisions, not fills.
No broker, runtime configuration, network or production state is accessed.
"""
from dataclasses import dataclass,replace
from datetime import datetime,date
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from . import Candidate,_aware,_positive
from .index_research import IndexCandidate,IndexProfile
from .journal import Journal
from .option_reference import ContractQuote,Policy as OptionPolicy
from .scanner import Scanner,ScanPolicy,Spot
from .position_management import Policy as ManagementPolicy,PositionState,Evidence,advance


@dataclass(frozen=True)
class Admission:
    candidate:Candidate|IndexCandidate
    episode:str
    trigger_at:datetime
    option_policy:OptionPolicy
    index_profile:IndexProfile|None=None


@dataclass(frozen=True)
class Management:
    episode:str
    evidence:Evidence


@dataclass(frozen=True)
class Frame:
    at:datetime
    spots:tuple[Spot,...]
    quotes:tuple[ContractQuote,...]
    admissions:tuple[Admission,...]=()
    management:tuple[Management,...]=()


@dataclass(frozen=True)
class Leg:
    signal_id:str
    action:str
    lots:int
    price:float|None
    at:datetime
    reason:str


@dataclass(frozen=True)
class ClosedReference:
    signal_id:str
    asset:str
    side:str
    setup:str
    horizon:str
    net_reference_pnl:float|None
    reason:str


@dataclass(frozen=True)
class Report:
    entries:int
    rejections:tuple[tuple[str,int],...]
    legs:tuple[Leg,...]
    closed:tuple[ClosedReference,...]
    open_signals:tuple[str,...]
    unresolved_closed:int
    modeled_net_pnl:float|None
    research_only:bool=True


@dataclass
class _Track:
    entry:object
    state:PositionState
    total_exit_value:float=0
    economic_coverage:bool=True
    sell_legs:int=0


def replay(frames:tuple[Frame,...],scan_policy:ScanPolicy,
           management_policy:ManagementPolicy,*,fee_per_leg:float,
           slippage_per_unit:float,max_quote_age_seconds:float)->Report:
    """Replay only supplied observations. Explicit cost assumptions required.

    A terminal directive without a usable bid has unresolved economics, not
    zero P&L. Open paths are not forced closed at the end of the input.
    Entry ask / exit bid are observed references; slippage and fixed fee are
    a research cost model, not the broker's actual tax or fee schedule.
    """
    from collections import Counter
    if (type(fee_per_leg) not in (int,float) or not isfinite(fee_per_leg) or fee_per_leg<0
            or type(slippage_per_unit) not in (int,float) or not isfinite(slippage_per_unit)
            or slippage_per_unit<0 or not _positive(max_quote_age_seconds)):
        raise ValueError("explicit finite cost/freshness model required")
    tracks={}
    seen=set()
    legs=[]
    closed=[]
    rejected=Counter()
    previous=None
    with TemporaryDirectory(prefix="vector-replay-") as root:
        journal=Journal(Path(root)/"research.sqlite3")
        scanner=Scanner(journal,"replay-owner","replay-account",scan_policy)
        for f in frames:
            if not _aware(f.at) or (previous is not None and f.at<=previous):
                raise ValueError("replay frames must be strictly chronological")
            previous=f.at
            spot_by={s.underlying:s for s in f.spots}
            book_by={q.token:q for q in f.quotes}
            if len(spot_by)!=len(f.spots) or len(book_by)!=len(f.quotes):
                raise ValueError("ambiguous replay frame")
            def fresh(q):
                return (_aware(q.exchange_at) and _aware(q.observed_at)
                        and q.exchange_at<=q.observed_at<=f.at
                        and (f.at-q.exchange_at).total_seconds()<=max_quote_age_seconds)
            if any(not _aware(q.observed_at) or q.observed_at>f.at
                   for q in (*f.spots,*f.quotes)):
                raise ValueError("future market observation")
            # Manage existing references before new admissions at this time.
            if len({m.episode for m in f.management})!=len(f.management):
                raise ValueError("duplicate management frame")
            for m in f.management:
                t=tracks.get(m.episode)
                if t is None:
                    rejected["MANAGEMENT_WITHOUT_OPEN_REFERENCE"]+=1
                    continue
                e=t.entry
                evidence=m.evidence
                if evidence.at!=f.at:
                    raise ValueError("management timestamp mismatch")
                spot=spot_by.get(e.underlying)
                book=book_by.get(e.token)
                spot_ok=spot is not None and fresh(spot) and _positive(spot.price)
                paired=(spot_ok and book is not None and fresh(book)
                        and book.underlying==e.underlying and book.symbol==e.contract
                        and book.side==e.side and book.strike==e.strike
                        and book.expiry.isoformat()==e.expiry and book.lot_size==t.state.lot_size
                        and _positive(book.bid) and _positive(book.ask) and book.bid<book.ask
                        and type(book.bid_quantity) is int and book.bid_quantity>0
                        and abs((spot.exchange_at-book.exchange_at).total_seconds())
                            <=scan_policy.max_pair_skew_seconds)
                # Never accept prices or a quote-freshness assertion supplied
                # by a discretionary management feature adapter.
                evidence=replace(evidence,spot=spot.price if spot_ok else None,
                                 bid=book.bid if paired else None,
                                 bid_quantity=book.bid_quantity if paired else None,
                                 fresh_paired_book=bool(paired))
                update=advance(t.state,evidence,management_policy,last_holding_date=
                               date.fromisoformat(e.last_holding_date) if e.last_holding_date else None)
                t.state=update.state
                if update.action in ("SELL_PARTIAL","SELL_TO_CLOSE"):
                    legs.append(Leg(t.state.signal_id,update.action,update.lots,
                                    update.bid_reference,f.at,update.reason))
                    t.sell_legs+=1
                    if update.bid_reference is None:
                        t.economic_coverage=False
                    else:
                        units=update.lots*t.state.lot_size
                        t.total_exit_value+=max(0,update.bid_reference-slippage_per_unit)*units
                if update.action=="SELL_TO_CLOSE":
                    pnl=None
                    if t.economic_coverage:
                        pnl=(t.total_exit_value-(e.entry_ask+slippage_per_unit)*e.units
                             -fee_per_leg*(1+t.sell_legs))
                    closed.append(ClosedReference(t.state.signal_id,e.asset,e.side,
                                                 e.setup,e.horizon,pnl,update.reason))
                    del tracks[m.episode]
            for a in f.admissions:
                if a.episode in seen:
                    rejected["DUPLICATE_EPISODE"]+=1
                    continue
                spot=spot_by.get(a.candidate.underlying)
                if spot is None or not fresh(spot):
                    rejected["UNDERLYING_UNAVAILABLE"]+=1
                    continue
                result=scanner.consider(a.candidate,spot,tuple(q for q in f.quotes if fresh(q)),
                                        a.option_policy,episode=a.episode,
                                        trigger_at=a.trigger_at,now=f.at,index_profile=a.index_profile)
                if result.signal_id is None or not result.new:
                    rejected.update(result.reasons or ("DUPLICATE_EPISODE",))
                    continue
                e=journal.read_entry("replay-owner","replay-account",result.signal_id)
                q=book_by[e.token]
                if e.units%q.lot_size:
                    raise ValueError("nonintegral reference lots")
                n=e.units//q.lot_size
                state=PositionState(result.signal_id,e.side,e.horizon,n,n,q.lot_size,
                                    e.entry_ask,e.underlying_stop,None,False,f.at)
                tracks[a.episode]=_Track(e,state)
                seen.add(a.episode)
                legs.append(Leg(result.signal_id,"BUY_"+e.side,n,e.entry_ask,f.at,"QUALIFIED_REFERENCE"))
    unresolved=sum(x.net_reference_pnl is None for x in closed)
    # Never report aggregate P&L as complete if any closed or open path is unresolved.
    net=None if unresolved or tracks or not closed else sum(x.net_reference_pnl for x in closed)
    return Report(len(seen),tuple(sorted(rejected.items())),tuple(legs),tuple(closed),
                  tuple(t.state.signal_id for t in tracks.values()),unresolved,net)
