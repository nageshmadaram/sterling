"""Explicit, bounded VECTOR research capture worker.

No automatic startup, external start endpoint, order authority or signal
publication. Server code must supply a verified research universe and a
reviewed consumer. The worker does not infer event, sector or stock-nature
facts and does not promote sampled bars to authoritative price evidence.
"""
import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo

from app.engines.vector import _aware,_positive
from app.engines.vector.candles import Session,SampledBars
from app.engines.vector.feed import Feed
from app.engines.vector.kite_data import Underlying,ListedOption
from app.services.exchanges.kite import accounts,ticker_manager
from app.services.kite_engine.market_hours import session_phase,entry_block_reason,is_trading_day,continuous_close
from app.core.exchange_calendar import special_session
from app.engines.vector.session_policy import SessionPolicy

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Plan:
    owner:str
    account:str
    revision:str
    underlyings:tuple[Underlying,...]
    contracts:tuple[ListedOption,...]
    session:Session
    max_quote_age_seconds:float
    max_frame_idle_seconds:float
    poll_seconds:float
    capacity:int=4096
    exit_buffer_seconds:float|None=None
    expected_login_stamp:int|None=None


class Worker:
    """Single coroutine; all detector/database work outside shared tick reader."""
    def __init__(self,plan:Plan,consumer,*,clock=lambda:datetime.now(IST),
                 ticker=ticker_manager,account_store=accounts,
                 phase=session_phase,entry_gate=entry_block_reason,cycle=None,
                 archive_permission=None):
        if (not all(isinstance(x,str) and x.strip() for x in
                    (plan.owner,plan.account,plan.revision))
                or not callable(consumer) or (cycle is not None and not callable(cycle))
                or not _aware(plan.session.start)
                or not _aware(plan.session.end) or plan.session.start>=plan.session.end
                or not all(_positive(x) for x in (plan.max_quote_age_seconds,
                    plan.max_frame_idle_seconds,plan.poll_seconds))
                or not 0.05<=plan.poll_seconds<=5
                or type(plan.capacity) is not int or not 1<=plan.capacity<=16384
                or (plan.expected_login_stamp is not None and
                    (type(plan.expected_login_stamp) is not int or plan.expected_login_stamp<=0))):
            raise ValueError("invalid research worker plan")
        if cycle is not None:
            scanner=getattr(cycle,"scanner",None)
            if (scanner is None or scanner.owner!=plan.owner
                    or scanner.account!=plan.account):
                raise ValueError("research cycle account scope mismatch")
            if not _positive(plan.exit_buffer_seconds):
                raise ValueError("explicit exit buffer required")
            cycle.bind_session_timing(SessionPolicy(plan.session,plan.exit_buffer_seconds),
                trading_day=is_trading_day,close_time=continuous_close,special=special_session)
        self.plan=plan
        self.consumer=consumer
        self.cycle=cycle
        self.clock=clock
        self.ticker=ticker
        self.accounts=account_store
        self.phase=phase
        self.entry_gate=entry_gate
        self.archive_permission=archive_permission
        self.feed=Feed(plan.underlyings,plan.contracts)
        names={u.symbol for u in plan.underlyings}
        if len(names)!=len(plan.underlyings) or not names or not plan.contracts:
            raise ValueError("invalid research universe")
        if any(c.underlying not in names for c in plan.contracts):
            raise ValueError("unbound option")
        self.bars={(u.token,seconds):SampledBars(u.token,plan.session,seconds)
                   for u in plan.underlyings for seconds in (30,60)}
        self.counts=Counter()
        self.state="READY"
        self.reason=None
        self._running=False
        self.cleanup_required=False
        self._capture_epoch=None
        self._capture_dropped=None
        self._login_stamp=None

    def _account(self):
        a=self.accounts.get_active(self.plan.owner)
        if (a is None or getattr(a,"user_id",None)!=self.plan.owner
                or str(a.id)!=self.plan.account or a.is_paper
                or self.accounts.is_sim_account(a) or not a.connected
                or getattr(a,"token_is_live",None) is not True):
            return None
        return a

    def _same_account(self):
        a=self._account()
        return a is not None and getattr(a,"last_login_at_ms",None)==self._login_stamp

    def _session_open(self,now):
        return (_aware(now) and self.plan.session.start<=now<self.plan.session.end
                and self.phase(now,exchange="NFO")=="continuous")

    def _eligible_time(self,now):
        return (self._session_open(now)
                and not self.entry_gate(now,exchange="NFO",cash_signal=True)
                and (self.plan.exit_buffer_seconds is None or
                     (_positive(self.plan.exit_buffer_seconds) and
                      now<self.plan.session.end-timedelta(seconds=self.plan.exit_buffer_seconds))))

    def entry_allowed(self,now):
        if self.archive_permission is not None and not self.archive_permission():
            return False
        if not self._same_account() or not self._eligible_time(now):
            return False
        # Re-read actual capture state after each awaited provider/context
        # operation. Cached feed generation cannot reflect frames that have
        # not been drained yet, especially during transport reconnects.
        status=self.ticker.vector_capture_status(self.plan.owner,self.plan.account)
        return (status.get("started") is True and status.get("connected") is True
                and status.get("epoch")==self._capture_epoch
                and status.get("dropped")==self._capture_dropped)

    def invalidate(self):
        self.feed.invalidate()
        for b in self.bars.values():
            b.reset()
        self.counts["discontinuities"]+=1

    def status(self):
        return {"phase":self.state,"reason":self.reason,"mode":"RESEARCH",
                "publication_ready":False,"live_execution":False,
                "cleanup_required":self.cleanup_required,"counts":dict(self.counts)}

    async def run(self,stop:asyncio.Event):
        if self._running or self.state!="READY":
            raise ValueError("worker is single-use")
        self._running=True
        p=self.plan
        started=False
        try:
            if self.archive_permission is not None and not self.archive_permission():
                self.state="BLOCKED"
                self.reason="STRATEGY_ARCHIVED"
                return
            a=self._account()
            if a is None or not self._session_open(self.clock()):
                self.state="BLOCKED"
                self.reason="ACCOUNT_OR_SESSION_UNAVAILABLE"
                return
            self._login_stamp=getattr(a,"last_login_at_ms",None)
            if type(self._login_stamp) is not int or self._login_stamp<=0:
                self.state="BLOCKED"
                self.reason="ACCOUNT_LOGIN_IDENTITY_UNVERIFIED"
                return
            if (p.expected_login_stamp is not None
                    and self._login_stamp!=p.expected_login_stamp):
                self.state="BLOCKED"
                self.reason="ACCOUNT_LOGIN_CHANGED_BEFORE_CAPTURE"
                return
            tokens=sorted(set(self.feed.underlyings)|set(self.feed.contracts))
            self.state="STARTING"
            await self.ticker.start_vector_capture(p.owner,p.account,tokens,p.capacity)
            started=True
            if not self._same_account():
                self.state="BLOCKED"
                self.reason="ACCOUNT_LOGIN_CHANGED_DURING_CAPTURE"
                return
            self.state="RUNNING"
            loop=asyncio.get_running_loop()
            last_valid=loop.time()
            while not stop.is_set():
                now=self.clock()
                if not self._same_account():
                    self.reason="ACCOUNT_OR_LOGIN_CHANGED"
                    break
                if not self._session_open(now):
                    self.reason="RESEARCH_SESSION_ENDED"
                    break
                status=self.ticker.vector_capture_status(p.owner,p.account)
                if status.get("started") is not True:
                    self.reason="CAPTURE_UNAVAILABLE"
                    break
                if (status.get("connected") is not True or
                    status.get("epoch")!=self._capture_epoch or
                    status.get("dropped")!=self._capture_dropped):
                    self.invalidate()
                    self._capture_epoch=status.get("epoch")
                    self._capture_dropped=status.get("dropped")
                frames=self.ticker.drain_vector_capture(p.owner,p.account)
                for frame in frames:
                    if stop.is_set() or not self._same_account():
                        break
                    # Buffered ticks from a previous transport epoch are not
                    # reusable, even if the socket is now connected.
                    if status.get("connected") is not True or frame.snapshot.epoch!=self._capture_epoch:
                        self.counts["discarded_frames"]+=1
                        continue
                    before=self.feed.discontinuities
                    accepted=self.feed.accept(frame)
                    if self.feed.discontinuities!=before:
                        for bar in self.bars.values():
                            bar.reset()
                    if not accepted:
                        token=frame.snapshot.tick.get("instrument_token")
                        for seconds in (30,60):
                            bar=self.bars.get((token,seconds))
                            if bar is not None:
                                bar.reset()
                        self.counts["invalid_frames"]+=1
                        continue
                    frame_now=self.clock()
                    token=frame.snapshot.tick.get("instrument_token")
                    spot=self.feed.spots.get(token)
                    if spot is None:
                        self.counts["option_frames"]+=1
                        continue
                    if (not _aware(frame_now) or not self._session_open(frame_now)
                            or not spot.exchange_at<=spot.observed_at<=frame_now
                            or (frame_now-spot.exchange_at).total_seconds()>p.max_quote_age_seconds):
                        self.counts["stale_underlying_frames"]+=1
                        for seconds in (30,60):
                            self.bars[(token,seconds)].reset()
                        continue
                    last_valid=loop.time()
                    self.counts["underlying_frames"]+=1
                    closed=tuple(b for seconds in (30,60)
                                 if (b:=self.bars[(token,seconds)].accept(spot)) is not None)
                    if closed and self.entry_allowed(frame_now):
                        # The consumer is explicitly research-only; sampled
                        # bars cannot certify any source-gate facts.
                        await self.consumer(spot,closed,self.feed,frame_now)
                        self.counts["sampled_bars"]+=len(closed)
                # The optional authoritative research cycle is independent of
                # sampled bar closure. It may monitor existing references
                # after the entry cutoff. It receives a callable gate and
                # must recheck scope/session after every awaited provider call.
                if self.cycle is not None and self._same_account() and not stop.is_set():
                    cycle_now=self.clock()
                    if self._session_open(cycle_now):
                        await self.cycle(self.feed,cycle_now,self.entry_allowed,self._same_account)
                if loop.time()-last_valid>=p.max_frame_idle_seconds:
                    self.reason="FRESH_UNDERLYING_FEED_TIMEOUT"
                    break
                await asyncio.sleep(p.poll_seconds)
            self.state="STOPPED"
            self.reason=self.reason or "STOP_REQUESTED"
        except asyncio.CancelledError:
            self.state="STOPPED"
            self.reason="CANCELLED"
            raise
        except Exception:
            self.state="BLOCKED"
            self.reason="RESEARCH_WORKER_FAILURE"
            raise
        finally:
            self.invalidate()
            try:
                if started:
                    await self.ticker.stop_vector_capture(p.owner,p.account)
            except Exception:
                self.cleanup_required=True
                self.state="BLOCKED"
                self.reason="CAPTURE_CLEANUP_REQUIRED"
            finally:
                self._running=False
