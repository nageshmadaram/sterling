"""Point-in-time sector comparison from actual account-bound Kite history.

Sector membership is an independently reviewed full snapshot, not inferred
from stock names or F&O enrollment. No partial peer averages or synthetic
prices. The session-open to latest completed 5m close return window is an
explicit research policy. No trade or publication authorization.
"""
import asyncio
from dataclasses import dataclass
from datetime import datetime,timedelta,time
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .candles import Session
from .group_events import GroupMembership,Move
from .kite_data import Underlying,historical_bootstrap
from .structure import Series,valid_series

IST=ZoneInfo("Asia/Kolkata")
STEP=timedelta(minutes=5)

@dataclass(frozen=True)
class Membership:
    rows:tuple[GroupMembership,...]
    source_id:str
    observed_at:datetime
    valid_until:datetime

    def valid(self,now):
        return (isinstance(self.rows,tuple) and 1<=len(self.rows)<=1000
                and isinstance(self.source_id,str) and bool(self.source_id.strip())
                and all(_aware(t) for t in (now,self.observed_at,self.valid_until))
                and self.observed_at<=now<self.valid_until
                and all(isinstance(r,GroupMembership) and isinstance(r.symbol,str)
                        and r.symbol and isinstance(r.group,str) and r.group
                        and r.source_id==self.source_id
                        and _aware(r.known_at) and _aware(r.valid_until)
                        and r.known_at<=self.observed_at and now<r.valid_until
                        for r in self.rows)
                and len({r.symbol for r in self.rows})==len(self.rows))

async def resolve_members(client,membership:Membership,now):
    """Bind the complete reviewed membership set to exact NSE cash tokens."""
    if not isinstance(membership,Membership) or not membership.valid(now):
        raise ValueError("verified sector membership required")
    raw=await client.get_apex_instrument_master("NSE")
    if not isinstance(raw,list):
        raise ValueError("NSE master unavailable")
    wanted={r.symbol for r in membership.rows}
    matches={}
    tokens={}
    for row in raw:
        if not isinstance(row,dict):
            continue
        token=row.get("instrument_token")
        if type(token) is int and token>0:
            tokens[token]=tokens.get(token,0)+1
        if (row.get("exchange")=="NSE" and row.get("segment")=="NSE"
                and row.get("instrument_type")=="EQ"
                and row.get("tradingsymbol") in wanted):
            name=row["tradingsymbol"]
            if name in matches or type(token) is not int or token<=0:
                raise ValueError("ambiguous sector instrument")
            matches[name]=Underlying(name,token,name,"STOCK")
    if set(matches)!=wanted or any(tokens[x.token]!=1 for x in matches.values()):
        raise ValueError("incomplete or ambiguous sector instrument coverage")
    return tuple(matches[n] for n in sorted(matches))

@dataclass(frozen=True)
class Snapshot:
    members:tuple[GroupMembership,...]
    moves:tuple[Move,...]
    benchmark:Move
    observed_at:datetime
    valid_until:datetime
    provenance:str

def move_from_series(binding,series,starts,now):
    if (not isinstance(binding,Underlying) or not isinstance(series,Series)
            or not valid_series(series) or not _aware(now) or series.as_of>now
            or series.interval!=STEP or series.expected_ends is not None
            or series.expected_starts!=starts or not starts
            or any(b-a!=STEP for a,b in zip(starts,starts[1:]))):
        return None
    return Move(binding.symbol,starts[0],starts[-1]+STEP,series.as_of,
                series.bars[0].bar.open,series.bars[-1].bar.close)

class Source:
    """Bounded one-request-per-step shared sector observation cache.

    A complete peer set and benchmark must share exactly the same completed
    market window. Missing peers remain unknown. This is not a streaming
    breadth-volume provider. Use the existing narrow account-bound MarketReads.
    """
    def __init__(self,client,membership,bindings,benchmark,session:Session,*,
                 clock,settle_seconds,min_request_seconds,max_age_seconds,
                 trading_day,special_session,close_time,revision):
        now=clock()
        if (not isinstance(membership,Membership) or not membership.valid(now)
                or not callable(getattr(client,"current",None))
                or not isinstance(session,Session) or not _aware(session.start)
                or not _aware(session.end)
                or session.start.astimezone(IST).time()!=time(9,15)
                or session.end-session.start!=timedelta(minutes=375)
                or session.start.astimezone(IST).date()!=session.end.astimezone(IST).date()
                or session.start.astimezone(IST).date()!=now.astimezone(IST).date()
                or not isinstance(benchmark,Underlying) or benchmark.asset!="INDEX"
                or not isinstance(benchmark.symbol,str) or not benchmark.symbol
                or type(benchmark.token) is not int or benchmark.token<=0
                or not all(isinstance(b,Underlying) and b.asset=="STOCK"
                    and type(b.token) is int and b.token>0 and b.symbol==b.option_family
                    for b in bindings)
                or len(bindings)!=len(membership.rows)
                or {b.symbol for b in bindings}!={r.symbol for r in membership.rows}
                or len({b.token for b in bindings})!=len(bindings)
                or benchmark.token in {b.token for b in bindings}
                or benchmark.symbol in {b.symbol for b in bindings}
                or not all(_positive(x) for x in (settle_seconds,min_request_seconds,max_age_seconds))
                or not isinstance(revision,str) or not revision.strip()):
            raise ValueError("verified sector source configuration required")
        day=session.start.astimezone(IST).date()
        if (special_session(day) is not None or trading_day(day,"NSE") is not True
                or close_time(day,"NSE")!=time(15,30)):
            raise ValueError("verified regular NSE session required")
        self.client=client
        self.membership=membership
        self.bindings={b.symbol:b for b in bindings}
        self.benchmark=benchmark
        self.session=session
        self.clock=clock
        self.settle_seconds=settle_seconds
        self.min_request_seconds=min_request_seconds
        self.max_age_seconds=max_age_seconds
        self.revision=revision
        self._window=None
        self._last_request=None
        self._moves={}
        self._blocked=False
        self._lock=asyncio.Lock()

    def _starts(self,now):
        if not _aware(now) or not self.session.start<=now<self.session.end:
            return ()
        cutoff=now-timedelta(seconds=self.settle_seconds)
        return tuple(self.session.start+i*STEP for i in range(75)
                     if self.session.start+(i+1)*STEP<=cutoff)

    async def __call__(self,binding):
        async with self._lock:
            now=self.clock()
            if (self._blocked or not isinstance(binding,Underlying)
                    or self.bindings.get(binding.symbol)!=binding
                    or not self.membership.valid(now)):
                return None
            self.client.current()
            starts=self._starts(now)
            if not starts or (now-(starts[-1]+STEP)).total_seconds()>self.max_age_seconds:
                return None
            if self._last_request is not None and now<self._last_request:
                self._moves.clear()
                self._blocked=True
                return None
            if starts!=self._window:
                if self._window is not None and starts[-1]<self._window[-1]:
                    self._moves.clear()
                    self._blocked=True
                    return None
                self._window=starts
                self._moves.clear()
            own=next(r for r in self.membership.rows if r.symbol==binding.symbol)
            members=tuple(r for r in self.membership.rows if r.group==own.group)
            peers=tuple(self.bindings[r.symbol] for r in members if r.symbol!=binding.symbol)
            if not peers:
                return None
            missing=[b for b in (self.benchmark,*peers) if b.token not in self._moves]
            if missing:
                if (self._last_request is not None
                        and (now-self._last_request).total_seconds()<self.min_request_seconds):
                    return None
                self._last_request=now
                b=missing[0]
                try:
                    series=await historical_bootstrap(self.client,b,"5minute",starts,clock=self.clock)
                    self.client.current()
                    at=self.clock()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    return None
                if (not _aware(at) or at<now or self._starts(at)!=starts
                        or not self.membership.valid(at)):
                    return None
                move=move_from_series(b,series,starts,at)
                if move is None:
                    return None
                self._moves[b.token]=move
                if len(missing)>1:
                    return None
            at=self.clock()
            if (not _aware(at) or at<now or not self.membership.valid(at)
                    or self._starts(at)!=starts
                    or (at-(starts[-1]+STEP)).total_seconds()>self.max_age_seconds):
                return None
            end=starts[-1]+STEP
            valid_until=min(self.membership.valid_until,
                            *(r.valid_until for r in members),
                            end+timedelta(seconds=self.max_age_seconds),
                            end+STEP+timedelta(seconds=self.settle_seconds),
                            self.session.end)
            if at>=valid_until:
                return None
            benchmark=self._moves[self.benchmark.token]
            moves=tuple(self._moves[b.token] for b in peers)
            if any(x.known_at>at for x in (benchmark,*moves)):
                return None
            return Snapshot(members,moves,benchmark,at,valid_until,
                            self.membership.source_id+":"+self.revision)
