"""Compose VECTOR research decisions, quotes, and durable signal events.

This is a server-side research consumer, NOT an HTTP admission endpoint.
External users cannot provide facts or write journal entries. Market data,
policy revision and detector evidence must come from trusted adapters.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

from . import Candidate, evaluate, _aware, _positive
from .index_research import IndexCandidate, IndexProfile, evaluate_index
from .option_reference import ContractQuote, Policy, _choose_qualified
from .journal import Entry, Progress, Journal
from .lifecycle import Action, Observation, Position, manage

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Spot:
    underlying: str
    token: int
    price: float
    observed_at: datetime
    exchange_at: datetime


@dataclass(frozen=True)
class ScanPolicy:
    revision: str
    max_trigger_age_seconds: float
    max_pair_skew_seconds: float
    entry_window_seconds: float
    max_chase_pct: float
    reduced_risk_max_premium_cost: float | None = None


@dataclass(frozen=True)
class Result:
    signal_id: str | None
    new: bool
    reasons: tuple[str,...]
    research_only: bool=True


def _fresh_spot(s: Spot, name: str, now: datetime, age: float) -> bool:
    return (_aware(now) and _positive(age) and s.underlying==name
            and type(s.token) is int and s.token>0 and _positive(s.price)
            and _aware(s.observed_at) and _aware(s.exchange_at)
            and s.exchange_at<=s.observed_at<=now
            and (now-s.exchange_at).total_seconds()<=age)


def _clock_ms(t):
    return int(t.timestamp()*1000)


class Scanner:
    """One owner/account per instance; no broker order authority."""
    def __init__(self,journal: Journal,owner: str,account: str,policy: ScanPolicy):
        from .journal import scope_key
        scope_key(owner,account)
        if not (isinstance(policy.revision,str) and policy.revision.strip()
                and all(_positive(x) for x in (policy.max_trigger_age_seconds,
                    policy.max_pair_skew_seconds,policy.entry_window_seconds,policy.max_chase_pct))):
            raise ValueError("invalid scanner research policy")
        if policy.reduced_risk_max_premium_cost is not None and not _positive(policy.reduced_risk_max_premium_cost):
            raise ValueError("invalid reduced-risk premium cap")
        self.journal=journal
        self.owner=owner
        self.account=account
        self.policy=policy

    def consider(self,c: Candidate | IndexCandidate,spot: Spot,
                 quotes: tuple[ContractQuote,...],option_policy: Policy,*,
                 episode: str,trigger_at: datetime,now: datetime,
                 index_profile: IndexProfile | None=None,source_revision:str|None=None) -> Result:
        """Admit only a recent qualified episode and a fresh paired quote.

        Episode ID must be generated from causal frozen structure by the
        trusted adapter, not a random UUID or a playbook tag. Cross-playbook
        deduplication depends on this identity.
        """
        def reject(*reasons):
            return Result(None,False,reasons)
        if not isinstance(c,(Candidate,IndexCandidate)):
            return reject("INVALID_CANDIDATE")
        from datetime import date
        if not isinstance(option_policy,Policy) or type(option_policy.last_holding_date) is not date:
            return reject("INVALID_OPTION_HOLDING_POLICY")
        if not (_aware(now) and _aware(trigger_at) and _aware(c.as_of)
                and trigger_at<=c.as_of<=now
                and (now-trigger_at).total_seconds()<=self.policy.max_trigger_age_seconds):
            return reject("STALE_OR_INVALID_TRIGGER")
        if not _fresh_spot(spot,c.underlying,now,option_policy.max_age_seconds) or spot.observed_at<trigger_at or spot.exchange_at<trigger_at:
            return reject("STALE_OR_INVALID_UNDERLYING")
        if isinstance(c,IndexCandidate):
            if index_profile is None:
                return reject("INDEX_RESEARCH_PROFILE_REQUIRED")
            if c.structural_break.known_at!=trigger_at:
                return reject("INDEX_TRIGGER_IDENTITY_MISMATCH")
            d=evaluate_index(c,index_profile)
            asset="INDEX"
            setup=c.playbook
            if c.playbook=="INDEX_ORB" and c.opening_trigger is not None:
                level=c.opening_trigger.level
                stop=c.opening_trigger.stop
            else:
                level=c.structural_break.trigger
                stop=c.structural_break.invalidation
        elif isinstance(c,Candidate):
            d=evaluate(c)
            asset=c.asset
            setup=c.play.value
            level=c.trigger
            stop=c.invalidation
        else:
            return reject("INVALID_CANDIDATE")
        if not d.eligible:
            return reject(*d.reasons)
        if d.reduced_risk and (self.policy.reduced_risk_max_premium_cost is None
                or not _positive(option_policy.max_premium_cost)
                or option_policy.max_premium_cost>self.policy.reduced_risk_max_premium_cost):
            return reject("REDUCED_RISK_BUDGET_REQUIRED")
        sign=1 if d.option_side=="CE" else -1
        if not (_positive(level) and _positive(stop)
                and sign*(spot.price-level)>0 and sign*(spot.price-stop)>0):
            return reject("TRIGGER_NO_LONGER_VALID")
        if 100*sign*(spot.price-level)/level>self.policy.max_chase_pct:
            return reject("CHASE_LIMIT")
        paired=tuple(q for q in quotes if _aware(q.exchange_at) and _aware(q.observed_at)
                     and q.observed_at>=trigger_at and q.exchange_at>=trigger_at
                     and abs((q.exchange_at-spot.exchange_at).total_seconds())
                     <=self.policy.max_pair_skew_seconds)
        # Exclude settlement-risk contracts before ranking, rather than
        # rejecting a valid later expiry because the nearest expiry won.
        if asset=="STOCK":
            paired=tuple(q for q in paired if q.expiry>option_policy.last_holding_date)
        ref=_choose_qualified(c.underlying,now,d,spot.price,paired,option_policy)
        if ref is None:
            return reject("NO_ELIGIBLE_PAIRED_OPTION")
        q=ref.quote
        if q.expiry < now.astimezone(IST).date():
            return reject("EXPIRED_CONTRACT")
        if asset=="STOCK" and option_policy.last_holding_date>=q.expiry:
            return reject("STOCK_EXPIRY_SETTLEMENT_RISK")
        from . import Fact
        evidence={"as_of":c.as_of.isoformat(),"trigger_at":trigger_at.isoformat(),
                  "regime":c.regime.value,"facts":{
                      key:{"value":f.value,"observed_at":f.observed_at.isoformat(),"provenance":f.provenance}
                      for key,f in c.facts.items() if isinstance(key,str) and isinstance(f,Fact)
                      and _aware(f.observed_at) and f.observed_at<=c.as_of
                      and isinstance(f.provenance,str) and type(f.value) is bool}}
        if isinstance(c,Candidate):
            evidence["numeric"]={k:getattr(c,k) for k in ("gain_pct","rvol20","rvol30",
                "base_minutes","opening_range_minutes","flag_minutes","weekly_bases_reviewed")
                if getattr(c,k) is not None and type(getattr(c,k)) in (int,float) and isfinite(getattr(c,k))}
        end=now+timedelta(seconds=self.policy.entry_window_seconds)
        entry=Entry(episode,c.underlying,asset,setup,d.horizon,d.option_side,
                    q.token,q.symbol,q.strike,q.expiry.isoformat(),_clock_ms(now),
                    _clock_ms(end),q.ask,q.bid,spot.price,stop,ref.units,
                    self.policy.revision+":"+ref.policy_revision+
                    (":"+index_profile.revision if asset=="INDEX" else ""),
                    lot_size=q.lot_size,underlying_token=spot.token,
                    last_holding_date=option_policy.last_holding_date.isoformat(),
                    trigger_level=level,source_revision=source_revision,source_evidence=evidence)
        try:
            sid,new=self.journal.admit(self.owner,self.account,entry)
        except ValueError:
            return reject("INVALID_OR_CONFLICTING_EPISODE")
        return Result(sid,new,())

    def observe(self,signal_id: str,sequence: int,
                observation: Observation,spot: Spot | None,
                quote: ContractQuote | None,*,max_age_seconds: float) -> Progress:
        """Record a source exit or tracking directive, never an actual fill.

        Entry and sequence must come from the journal, not request data.
        Invalid quotes cannot create a fictitious exit price.
        """
        entry=self.journal.read_entry(self.owner,self.account,signal_id)
        now=observation.as_of
        if not _aware(now) or _clock_ms(now)<entry.timestamp_ms or observation.underlying!=entry.underlying:
            raise ValueError("invalid observation")
        fresh=(spot is not None and (entry.underlying_token is None or spot.token==entry.underlying_token)
               and _fresh_spot(spot,entry.underlying,now,max_age_seconds))
        paired=(fresh and quote is not None and quote.token==entry.token
                and quote.underlying==entry.underlying and quote.symbol==entry.contract
                and quote.side==entry.side and quote.strike==entry.strike
                and quote.expiry.isoformat()==entry.expiry
                and (entry.lot_size is None or quote.lot_size==entry.lot_size)
                and _positive(quote.bid) and _positive(quote.ask) and quote.bid<quote.ask
                and type(quote.bid_quantity) is int and quote.bid_quantity>=entry.units
                and _aware(quote.exchange_at) and _aware(quote.observed_at)
                and quote.exchange_at<=quote.observed_at<=now
                and (now-quote.exchange_at).total_seconds()<=max_age_seconds
                and abs((quote.exchange_at-spot.exchange_at).total_seconds())<=self.policy.max_pair_skew_seconds)
        from dataclasses import replace
        # Missing spot must not trigger a stop from a stale numerical price.
        observation=replace(observation,spot=spot.price if fresh else float("nan"))
        p=Position(signal_id,entry.underlying,entry.token,entry.side,entry.horizon,
                   datetime.fromtimestamp(entry.timestamp_ms/1000,IST),entry.underlying_stop,True)
        d=manage(p,observation)
        if d.action is Action.SELL_TO_CLOSE:
            kind="EXIT"
        elif d.action is Action.MOVE_STOP_TO_ENTRY_REFERENCE:
            kind="PROTECTION"
        elif d.action is Action.HOLD and paired:
            kind="TRACKING"
        else:
            kind="UNCONFIRMED"
        event=Progress(sequence,_clock_ms(now),kind,d.reason,
                       quote.bid if paired else None,spot.price if fresh else None)
        self.journal.append(self.owner,self.account,signal_id,event)
        return event
