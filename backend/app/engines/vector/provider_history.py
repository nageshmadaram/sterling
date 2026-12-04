"""Incremental authoritative provider observations for live research scanning.

Historical bootstrap is not a replay feed. Retain the first time each exact
bar was observed and reject revisions/gaps instead of retroactively changing
a detected pattern. No market-data or strategy orders are created here.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta

from . import _aware
from .structure import Closed,Series,valid_series
from .kite_data import Underlying,historical_bootstrap


@dataclass(frozen=True)
class PollResult:
    accepted:bool
    reason:str
    new_bars:tuple[Closed,...]=()


class HistoryBuffer:
    """Single verified instrument and fixed intraday session grid.

    Callers must supply a complete exchange-calendar grid and independently
    establish that the provider interval/close semantics are appropriate.
    Poll from the same initial boundary; this bounded intraday buffer is
    intentionally not a multi-session historical warehouse.
    """
    def __init__(self,binding:Underlying,interval:timedelta,
                 expected_starts:tuple[datetime,...]):
        if (not isinstance(interval,timedelta) or interval.total_seconds()<=0
                or not 1<=len(expected_starts)<=1000
                or not all(_aware(t) for t in expected_starts)
                or any(b-a!=interval for a,b in zip(expected_starts,expected_starts[1:]))):
            raise ValueError("invalid fixed calendar grid")
        self.binding=binding
        self.interval=interval
        self.grid=expected_starts
        self._rows=()
        self._as_of=None
        self.blocked=False
        self.failure_reason=None

    def invalidate(self,reason):
        self._rows=()
        self._as_of=None
        self.blocked=True
        self.failure_reason=reason
        return PollResult(False,reason)

    def rebootstrap_transient(self):
        """Only transient provider failures may retry. The next fetch is a
        fresh bootstrap, never a reconstructed historical trigger."""
        if self.blocked and self.failure_reason=="PROVIDER_REQUEST_FAILED":
            self.blocked=False
            self.failure_reason=None
            return True
        return False

    def ingest(self,s:Series)->PollResult:
        if self.blocked:
            return PollResult(False,"REBOOTSTRAP_REQUIRED")
        if (not valid_series(s) or s.interval!=self.interval
                or s.expected_ends is not None
                or s.expected_starts!=self.grid[:len(s.bars)]):
            return self.invalidate("INVALID_PROVIDER_COVERAGE")
        if self._as_of is not None and s.as_of<self._as_of:
            return self.invalidate("RECEIPT_CLOCK_REGRESSED")
        if len(s.bars)<len(self._rows):
            return self.invalidate("PROVIDER_HISTORY_TRUNCATED")
        for old,new in zip(self._rows,s.bars):
            if old.bar!=new.bar:
                return self.invalidate("PROVIDER_HISTORY_REVISED")
        tail=s.bars[len(self._rows):]
        # New observations cannot predate the last completed poll. Bootstrap
        # arrival clocks are kept, never rewritten as historical close times.
        if self._as_of is not None and any(x.known_at<=self._as_of for x in tail):
            return self.invalidate("NEW_BAR_ARRIVAL_NOT_CAUSAL")
        self._rows=self._rows+tail
        self._as_of=s.as_of
        return PollResult(True,"OBSERVED" if tail else "UNCHANGED",tail)

    def series(self)->Series|None:
        if self.blocked or not self._rows or self._as_of is None:
            return None
        return Series(self._rows,self.interval,self._as_of,
                      self.grid[:len(self._rows)])

    def latest_trigger_window(self,base_bars:int):
        """Return a previously known base and a newly observed latest bar.

        A bulk initial fetch or several missed candles from a single poll
        cannot create retroactive entries. Only an actual later observation
        with base evidence already available can qualify here.
        """
        if type(base_bars) is not int or base_bars<3 or len(self._rows)<=base_bars or self.blocked:
            return None
        pre=self._rows[-base_bars-1:-1]
        trigger=self._rows[-1]
        known=max(x.known_at for x in pre)
        if known>=trigger.known_at:
            return None
        return Series(pre,self.interval,known,tuple(x.bar.start for x in pre)),trigger


async def poll(client,buffer:HistoryBuffer,interval_name:str,*,clock,
               settle_seconds:float):
    """One bounded provider request. Caller schedules and rate-limits polls.

    Explicit settlement delay is a research parameter. No incomplete bar,
    synthetic OHLC or unverified gap is accepted. Transport errors invalidate
    the buffer; a new verified bootstrap is needed after a discontinuity.
    """
    from . import _positive
    from .kite_data import _INTERVALS
    now=clock()
    if (not _aware(now) or not _positive(settle_seconds)
            or interval_name not in _INTERVALS
            or timedelta(minutes=_INTERVALS[interval_name])!=buffer.interval):
        return buffer.invalidate("INVALID_POLL_POLICY")
    if buffer.blocked:
        return PollResult(False,"REBOOTSTRAP_REQUIRED")
    starts=tuple(t for t in buffer.grid if
                 t+buffer.interval+timedelta(seconds=settle_seconds)<=now)
    if not starts:
        return PollResult(False,"NO_COMPLETED_BARS")
    try:
        s=await historical_bootstrap(client,buffer.binding,interval_name,starts,clock=clock)
    except Exception:
        return buffer.invalidate("PROVIDER_REQUEST_FAILED")
    if s is None:
        return buffer.invalidate("PROVIDER_COVERAGE_UNVERIFIED")
    return buffer.ingest(s)
