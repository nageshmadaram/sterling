"""Bounded authoritative research cycle for the existing VECTOR worker.

This connects polling and durable management without treating sampled bars
as source evidence. All plans, account-bound client and context providers
must be constructed by trusted server code. Nothing starts this cycle
automatically, publishes actionable signals, or places broker orders.
"""
from collections import Counter
from dataclasses import dataclass,replace
from datetime import datetime,timedelta,date
from . import Play,_aware,_positive
from .provider_history import HistoryBuffer,poll
from .structure import GeometryPolicy
from .pipeline import Context,consider_stock_structure
from .entry_context import LocationPolicy,location_facts,merge_facts
from .structure import Series,breakout
from .index_pipeline import IndexContext,consider_index_structure
from .index_research import IndexProfile
from .option_reference import Policy as OptionPolicy
from .position_management import Policy as ManagementPolicy,Evidence
from .playbook_pipeline import MeasuredEntry,consider as consider_measured
from .managed import observe


@dataclass(frozen=True)
class StockPlan:
    buffer:HistoryBuffer
    interval_name:str
    base_bars:int
    geometry:GeometryPolicy
    playbooks:tuple[Play,...]
    option_policy:OptionPolicy
    option_policies:dict[Play,OptionPolicy]|None=None
    location_policy:LocationPolicy|None=None


@dataclass(frozen=True)
class StockEvidence:
    """Trusted provider result with raw location inputs, not location flags."""
    context:Context
    higher:Series
    weekly:Series|None
    previous_close:float
    avwap_anchor:datetime
    coverage_verified:bool
    no_overhead_supply_verified:bool


@dataclass(frozen=True)
class MeasuredSetup:
    context:Context
    measurement:MeasuredEntry


@dataclass(frozen=True)
class IndexPlan:
    buffer:HistoryBuffer
    interval_name:str
    base_bars:int
    geometry:GeometryPolicy
    playbooks:tuple[str,...]
    option_policy:OptionPolicy
    profile:IndexProfile
    opening_minutes:int=3
    option_policies:dict[str,OptionPolicy]|None=None


def _option_policy(p,play):
    return p.option_policy if p.option_policies is None else p.option_policies[play]


def _valid_plan(p):
    if type(p.base_bars) is not int or p.base_bars<3 or not p.playbooks:
        return False
    if len(set(p.playbooks))!=len(p.playbooks):
        return False
    if p.option_policies is not None and set(p.option_policies)!=set(p.playbooks):
        return False
    if not all(isinstance(_option_policy(p,play),OptionPolicy)
               and _positive(_option_policy(p,play).max_age_seconds) for play in p.playbooks):
        return False
    if isinstance(p,StockPlan):
        return p.buffer.binding.asset=="STOCK" and all(
            x in (Play.MID_VCP,Play.BURST,Play.SWING,Play.ORB,Play.EARLY_FLAG,
                  Play.FOLLOW_FLAG,Play.FADE,Play.SIP,Play.SWING_EP,Play.IPO) for x in p.playbooks)
    if isinstance(p,IndexPlan):
        return (p.buffer.binding.asset=="INDEX" and
                all(x in ("INDEX_ORB","INDEX_VCP","INDEX_BURST","INDEX_SWING")
                    and x in p.profile.allowed_playbooks for x in p.playbooks)
                and type(p.opening_minutes) is int and p.opening_minutes in (1,3))
    return False


class Cycle:
    """Single-worker research cycle: supervise all open references first.

    One provider request per due poll; a separate management cadence limits
    writes. Context provider is responsible for reviewed mandatory facts,
    event/sector evidence and point-in-time regime provenance.
    """
    def __init__(self,scanner,client,plans:tuple[StockPlan|IndexPlan,...],context_provider,
                 management_provider,management_policy:ManagementPolicy,*,
                 clock,poll_seconds:float,settle_seconds:float,
                 management_seconds:float,max_quote_age_seconds:float,
                 active_limit:int):
        if (not plans or len(plans)>512 or
                len({p.buffer.binding.token for p in plans})!=len(plans)
                or not all(callable(x) for x in (context_provider,management_provider,clock))
                or not all(_positive(x) for x in (poll_seconds,settle_seconds,
                    management_seconds,max_quote_age_seconds))
                or type(active_limit) is not int or not 1<=active_limit<=512):
            raise ValueError("invalid research cycle configuration")
        if not all(_valid_plan(p) for p in plans):
            raise ValueError("unsupported structural scan plan")
        self.scanner=scanner
        self.client=client
        self.plans=plans
        self.context_provider=context_provider
        self.management_provider=management_provider
        self.management_policy=management_policy
        self.clock=clock
        self.poll_seconds=poll_seconds
        self.settle_seconds=settle_seconds
        self.management_seconds=management_seconds
        self.max_quote_age_seconds=max_quote_age_seconds
        self.active_limit=active_limit
        self.next_plan=0
        self.last_poll=None
        self.last_management=None
        self.counts=Counter()
        self.pending={}
        self.feed_generation=None
        self.session_timing=None

    def bind_session_timing(self,policy,*,trading_day,close_time,special):
        """Bind once before starting the real research worker."""
        if self.session_timing is not None:
            raise ValueError("session timing already bound")
        policy.verify(trading_day=trading_day,close_time=close_time,special=special)
        from zoneinfo import ZoneInfo
        today=policy.session.start.astimezone(ZoneInfo("Asia/Kolkata")).date()
        for plan in self.plans:
            for play in plan.playbooks:
                opt=_option_policy(plan,play)
                d=opt.last_holding_date
                intraday=play in (Play.MID_VCP,Play.ORB,Play.EARLY_FLAG,Play.FOLLOW_FLAG,
                    Play.FADE,Play.SIP,Play.IPO,"INDEX_ORB","INDEX_VCP")
                if (type(d) is not date or (d!=today if intraday else d<=today)
                        or special(d) is not None or trading_day(d,"NFO") is not True):
                    raise ValueError("playbook holding policy does not match verified session")
        self.session_timing=(policy,trading_day,special)

    @staticmethod
    def _due(now,last,seconds):
        return last is None or now-last>=timedelta(seconds=seconds)

    def _coverage(self,feed,entries):
        """Verify the exact durable reference identity is subscribed.

        Tokens can be reused by exchanges. Matching a token alone does not
        prove that the original option contract is still being observed.
        """
        missing=[]
        for sid,e in entries:
            u=feed.underlyings.get(e.underlying_token)
            q=getattr(feed,"contracts",{}).get(e.token)
            if (u is None or u.symbol!=e.underlying or u.asset!=e.asset
                    or q is None or q.underlying!=e.underlying
                    or q.symbol!=e.contract or q.side!=e.side
                    or q.strike!=e.strike or q.expiry.isoformat()!=e.expiry
                    or q.lot_size!=e.lot_size or e.last_holding_date is None):
                missing.append(sid)
        return tuple(missing)

    async def __call__(self,feed,now:datetime,entry_allowed,same_account):
        if not _aware(now) or not same_account():
            return
        s=self.scanner
        generation=getattr(feed,"discontinuities",None)
        if self.feed_generation is not None and generation!=self.feed_generation:
            self.counts["PENDING_INVALIDATED_BY_FEED_GAP"]+=len(self.pending)
            self.pending.clear()
        self.feed_generation=generation
        if self._due(now,self.last_management,self.management_seconds):
            self.last_management=now
            # No file means no research references have yet been admitted.
            # Corrupt or unreadable existing storage propagates as a blocker.
            if s.journal.path.exists():
                rows=s.journal.open_entries(s.owner,s.account,limit=self.active_limit)
                if len(rows)>=self.active_limit:
                    self.counts["ACTIVE_REFERENCE_CAP_REACHED"]+=1
                uncovered=set(self._coverage(feed,rows))
                self.counts["UNCOVERED_ACTIVE_REFERENCES"]=len(uncovered)
                for sid,e in rows:
                    if not same_account():
                        return
                    at=self.clock()
                    if not _aware(at):
                        raise ValueError("active reference clock unavailable")
                    # Recover an expired research reference without requiring
                    # a now-delisted option to appear in the instrument master.
                    # No later price or actual execution is asserted.
                    if (self.session_timing is not None and e.last_holding_date is not None
                            and e.underlying_token is not None and e.lot_size is not None):
                        from zoneinfo import ZoneInfo
                        if at.astimezone(ZoneInfo("Asia/Kolkata")).date()>date.fromisoformat(e.last_holding_date):
                            from .lifecycle import Expansion
                            policy,trading_day,special=self.session_timing
                            timing=policy.timing(e.timestamp_ms,at,
                                                 trading_day=trading_day,special=special)
                            ev=Evidence(at,None,None,False,None,None,None,Expansion.UNKNOWN,
                                        timing.entry_session_ending,timing.intraday_exit_deadline,
                                        timing.sessions_held,None,False,False)
                            result=observe(s,sid,ev,None,None,self.management_policy,
                                           max_age_seconds=self.max_quote_age_seconds)
                            self.counts["management:"+result.kind]+=1
                            continue
                    # Never evaluate a stop or price from a different contract.
                    if sid in uncovered:
                        continue
                    spot,books=feed.paired(e.underlying_token,at,
                        max_age=self.max_quote_age_seconds,max_skew=s.policy.max_pair_skew_seconds)
                    book=next((q for q in books if q.token==e.token),None)
                    # Provider supplies reviewed session/structure labels,
                    # never authoritative prices; managed.observe replaces
                    # the prices with fresh matching market references.
                    ev=self.management_provider(sid,e,at)
                    if not isinstance(ev,Evidence) or ev.at!=at:
                        raise ValueError("management evidence unavailable")
                    if self.session_timing is not None:
                        policy,trading_day,special=self.session_timing
                        timing=policy.timing(e.timestamp_ms,at,
                                             trading_day=trading_day,special=special)
                        ev=replace(ev,sessions_held=timing.sessions_held,
                                   entry_session_ending=timing.entry_session_ending,
                                   intraday_exit_deadline=timing.intraday_exit_deadline)
                    result=observe(s,sid,ev,spot,book,self.management_policy,
                                   max_age_seconds=self.max_quote_age_seconds)
                    self.counts["management:"+result.kind]+=1
        now=self.clock()
        if not entry_allowed(now):
            self.pending.clear()
            return
        # Admission budget is distinct from the database read limit. Never
        # admit a new reference when it cannot be supervised in this worker.
        if s.journal.path.exists():
            active=s.journal.open_entries(s.owner,s.account,limit=self.active_limit)
            uncovered=self._coverage(feed,active)
            self.counts["UNCOVERED_ACTIVE_REFERENCES"]=len(uncovered)
            if uncovered or len(active)>=self.active_limit:
                self.pending.clear()
                return
        # Process observations from earlier polls AFTER the outer worker has
        # drained newer socket frames. The poll receipt is the causal trigger
        # clock; pre-poll books can never satisfy post-trigger quote admission.
        for token,(p,trigger_at) in tuple(self.pending.items()):
            now=self.clock()
            if not same_account() or not entry_allowed(now):
                self.pending.clear()
                return
            if now<trigger_at or (now-trigger_at).total_seconds()>s.policy.max_trigger_age_seconds:
                self.pending.pop(token,None)
                self.counts["PENDING_TRIGGER_EXPIRED"]+=1
                continue
            b=p.buffer
            spot,books=feed.paired(token,now,
                max_age=min(self.max_quote_age_seconds,max(
                    _option_policy(p,play).max_age_seconds for play in p.playbooks)),
                max_skew=s.policy.max_pair_skew_seconds)
            if (spot is None or spot.exchange_at<trigger_at or spot.observed_at<trigger_at
                    or not any(q.exchange_at>=trigger_at and q.observed_at>=trigger_at for q in books)):
                self.counts["AWAITING_POST_TRIGGER_QUOTES"]+=1
                continue
            complete=True
            for play in p.playbooks:
                option_policy=_option_policy(p,play)
                c=await self.context_provider(b,play,now)
                at=self.clock()
                if (not same_account() or not entry_allowed(at)
                        or getattr(feed,"discontinuities",None)!=generation):
                    self.pending.clear()
                    return
                measured=None
                structural=play in (Play.MID_VCP,Play.BURST,Play.SWING)
                if isinstance(p,StockPlan) and not structural:
                    if not isinstance(c,MeasuredSetup):
                        self.counts["MEASURED_PLAYBOOK_UNAVAILABLE"]+=1
                        complete=False
                        continue
                    measured=c.measurement
                    window=b.latest_trigger_window(p.base_bars)
                    if (window is None or measured.token!=token or measured.play is not play
                            or measured.underlying!=b.binding.symbol
                            or measured.observed_at!=trigger_at
                            or measured.market_bar_start!=window[1].bar.start):
                        self.counts["MEASURED_PLAYBOOK_TRIGGER_MISMATCH"]+=1
                        continue
                    c=c.context
                if isinstance(p,StockPlan) and structural and p.location_policy is not None:
                    if not isinstance(c,StockEvidence):
                        self.counts["LOCATION_INPUTS_UNAVAILABLE"]+=1
                        complete=False
                        continue
                    window=b.latest_trigger_window(p.base_bars)
                    day=b.series()
                    pattern=breakout(*window,p.geometry,"UP") if window else None
                    if day is None or pattern is None:
                        self.counts["LOCATION_STRUCTURE_UNAVAILABLE"]+=1
                        continue
                    if (c.context.underlying!=b.binding.symbol or
                            not _aware(c.context.as_of) or c.context.as_of>at):
                        self.counts["LOCATION_CONTEXT_MISMATCH"]+=1
                        continue
                    derived=location_facts(play,day=day,higher=c.higher,weekly=c.weekly,
                        pattern=pattern,previous_close=c.previous_close,
                        avwap_anchor=c.avwap_anchor,now=c.context.as_of,policy=p.location_policy,
                        coverage_verified=c.coverage_verified,
                        no_overhead_supply_verified=c.no_overhead_supply_verified)
                    facts=merge_facts(c.context.facts,derived,c.context.as_of) if derived is not None else None
                    if facts is None:
                        self.counts["LOCATION_EVIDENCE_UNAVAILABLE_OR_CONFLICTING"]+=1
                        complete=False
                        continue
                    c=replace(c.context,facts=facts)
                if not isinstance(c,IndexContext if isinstance(p,IndexPlan) else Context):
                    self.counts["SOURCE_CONTEXT_UNAVAILABLE"]+=1
                    complete=False
                    continue
                spot,books=feed.paired(token,at,
                    max_age=min(self.max_quote_age_seconds,option_policy.max_age_seconds),
                    max_skew=s.policy.max_pair_skew_seconds)
                if spot is None or not books:
                    self.counts["PAIRED_MARKET_DATA_UNAVAILABLE"]+=1
                    complete=False
                    continue
                if isinstance(p,IndexPlan):
                    r=consider_index_structure(b,s,c,play,p.geometry,p.base_bars,
                        spot,books,option_policy,p.profile,at,
                        opening_minutes=p.opening_minutes if play=="INDEX_ORB" else None)
                elif measured is not None:
                    r=consider_measured(measured,c,s,spot,books,option_policy,at)
                else:
                    r=consider_stock_structure(b,s,c,play,p.geometry,p.base_bars,
                                               spot,books,option_policy,at)
                self.counts["admitted" if r.new else "not_admitted"]+=1
                self.counts.update(r.reasons)
                if r.new:
                    complete=True
                    break
                if "NO_ELIGIBLE_PAIRED_OPTION" in r.reasons:
                    complete=False
            self.pending.pop(token,None)
            if not complete:
                # Rotate unresolved candidates to prevent one missing context
                # from starving all other instruments until it expires.
                self.pending[token]=(p,trigger_at)
            # Bound context evaluation work to one pending token per cycle.
            break
        now=self.clock()
        if not entry_allowed(now) or not self._due(now,self.last_poll,self.poll_seconds):
            return
        self.last_poll=now
        p=self.plans[self.next_plan]
        self.next_plan=(self.next_plan+1)%len(self.plans)
        b=p.buffer
        bound=feed.underlyings.get(b.binding.token)
        if bound!=b.binding:
            self.counts["UNBOUND_PROVIDER_PLAN"]+=1
            return
        # Do not replace an unresolved recent trigger with a later poll.
        if b.binding.token in self.pending:
            return
        if b.blocked and not b.rebootstrap_transient():
            self.counts["PROVIDER_RECONCILIATION_REQUIRED"]+=1
            return
        result=await poll(self.client,b,p.interval_name,clock=self.clock,
                          settle_seconds=self.settle_seconds)
        now=self.clock()
        if (not same_account() or not entry_allowed(now)
                or getattr(feed,"discontinuities",None)!=generation):
            self.pending.clear()
            return
        if not result.accepted or not result.new_bars:
            self.counts[result.reason]+=1
            return
        window=b.latest_trigger_window(p.base_bars)
        if window is None:
            self.counts["PREVIOUSLY_KNOWN_BASE_UNAVAILABLE"]+=1
            return
        _,trigger=window
        self.pending[b.binding.token]=(p,trigger.known_at)
        self.counts["PENDING_POST_TRIGGER_QUOTES"]+=1
