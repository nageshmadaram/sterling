"""Point-in-time group and event context; no synthetic event calendar.

Group comparisons are explicit research measurements, not the author's
unspecified sector-ranking formula. Event rows must be sourced externally
and bound to verified exchange instrument identities.
"""
from dataclasses import dataclass
from datetime import datetime,date
from math import fsum,isfinite
from . import _aware,_positive
from .playbook_patterns import EarningsEvent


@dataclass(frozen=True)
class GroupMembership:
    symbol:str
    group:str
    known_at:datetime
    valid_until:datetime
    source_id:str


@dataclass(frozen=True)
class Move:
    symbol:str
    start:datetime
    end:datetime
    known_at:datetime
    start_price:float
    end_price:float


@dataclass(frozen=True)
class GroupMeasurement:
    group:str
    peers:int
    positive_fraction:float
    mean_peer_return_pct:float
    benchmark_return_pct:float
    relative_return_pct:float
    observed_at:datetime
    research_only:bool=True


def measure_group(symbol:str,members:tuple[GroupMembership,...],moves:tuple[Move,...],
                  benchmark:Move,now:datetime,*,coverage_verified:bool,
                  min_peers:int,max_age_seconds:float)->GroupMeasurement|None:
    """Compare the entire point-in-time peer set, excluding the stock itself.

    No cherry-picked peers, mismatched return windows or future membership.
    No fixed group-strength threshold is supplied by the source PDFs.
    """
    if (coverage_verified is not True or not _aware(now)
            or type(min_peers) is not int or min_peers<1
            or not _positive(max_age_seconds)
            or len({m.symbol for m in members})!=len(members)
            or len({m.symbol for m in moves})!=len(moves)):
        return None
    own=[m for m in members if m.symbol==symbol]
    if len(own)!=1 or not own[0].group:
        return None
    group=own[0].group
    selected=[m for m in members if m.group==group]
    if any(not m.source_id or not _aware(m.known_at) or not _aware(m.valid_until)
           or not m.known_at<=now<m.valid_until for m in selected):
        return None
    peers={m.symbol for m in selected if m.symbol!=symbol}
    if len(peers)<min_peers:
        return None
    def valid(m):
        return (all(_aware(t) for t in (m.start,m.end,m.known_at))
                and m.start<m.end<=m.known_at<=now
                and (now-m.end).total_seconds()<=max_age_seconds
                and _positive(m.start_price) and _positive(m.end_price))
    if not valid(benchmark) or benchmark.symbol in peers or benchmark.symbol==symbol:
        return None
    by={m.symbol:m for m in moves}
    if not peers<=set(by):
        return None
    values=[]
    for peer in sorted(peers):
        m=by[peer]
        if not valid(m) or (m.start,m.end)!=(benchmark.start,benchmark.end):
            return None
        values.append(100*(m.end_price/m.start_price-1))
    ref=100*(benchmark.end_price/benchmark.start_price-1)
    mean=fsum(values)/len(values)
    return GroupMeasurement(group,len(values),sum(x>0 for x in values)/len(values),
                            mean,ref,mean-ref,now)


@dataclass(frozen=True)
class EventRow:
    symbol:str
    token:int
    kind:str  # EARNINGS_RELEASE / IPO_LISTING
    occurrence_at:datetime
    known_at:datetime
    source_id:str
    record_id:str


@dataclass(frozen=True)
class EventSnapshot:
    rows:tuple[EventRow,...]
    observed_at:datetime
    valid_until:datetime
    source_id:str
    coverage_verified:bool


def event_for(snapshot:EventSnapshot,symbol:str,token:int,kind:str,now:datetime,
              *,window_start:datetime)->EventRow|None:
    """Scheduled announcements are not observed releases.

    No event is inferred from a large price move or a missing record.
    Multiple distinct matching records require reconciliation upstream.
    """
    if (kind not in ("EARNINGS_RELEASE","IPO_LISTING")
            or type(token) is not int or token<=0 or not symbol
            or snapshot.coverage_verified is not True or not snapshot.source_id
            or not all(_aware(t) for t in (now,window_start,snapshot.observed_at,snapshot.valid_until))
            or not snapshot.observed_at<=now<snapshot.valid_until or window_start>now):
        return None
    matches=[]
    for r in snapshot.rows:
        if r.symbol!=symbol or r.token!=token or r.kind!=kind:
            continue
        if (not r.source_id or not r.record_id or not _aware(r.occurrence_at)
                or not _aware(r.known_at) or r.known_at>snapshot.observed_at):
            return None
        if not window_start<=r.occurrence_at<=now:
            continue
        if r.known_at<r.occurrence_at:
            # Future scheduled event, not proof of the actual release/listing.
            continue
        matches.append(r)
    return matches[0] if len(matches)==1 else None


def earnings_event(snapshot:EventSnapshot,symbol:str,token:int,now:datetime,
                   *,window_start:datetime)->EarningsEvent|None:
    r=event_for(snapshot,symbol,token,"EARNINGS_RELEASE",now,window_start=window_start)
    if r is None:
        return None
    return EarningsEvent(symbol,r.occurrence_at,r.known_at,r.source_id+":"+r.record_id)
