"""Explicit index-only research adaptation, not a rule stated by the author.

S12 permits cross-asset base geometry; S01 supplies broad directional health.
ORB, VCP continuation and symmetric bearish breaks are test hypotheses for
indices. No earnings/IPO facts, stock RVOL, stock nature, or volume fabrication.
This module never emits live or user-facing signals.
"""
from dataclasses import dataclass
from datetime import datetime
from . import Decision, Fact, Regime, _aware, _positive
from .structure import Break
from .entry_features import ORBTrigger
from .option_reference import ContractQuote, Policy, Reference, _choose_qualified


@dataclass(frozen=True)
class IndexProfile:
    revision: str
    allowed_playbooks: tuple[str,...]
    allow_bearish_mirror: bool
    max_trigger_age_seconds: float


@dataclass(frozen=True)
class IndexCandidate:
    underlying: str
    as_of: datetime
    regime: Regime
    playbook: str
    structural_break: Break
    facts: dict[str,Fact]
    opening_range_minutes: int | None = None
    opening_trigger: ORBTrigger | None = None


def evaluate_index(c: IndexCandidate, p: IndexProfile) -> Decision:
    failures=[]
    def require(key):
        f=c.facts.get(key)
        if not (isinstance(f,Fact) and f.value is True and
                isinstance(f.provenance,str) and f.provenance.strip() and
                _aware(f.observed_at) and _aware(c.as_of) and f.observed_at<=c.as_of):
            failures.append("UNCONFIRMED:"+key)
    horizons={"INDEX_ORB":"INTRADAY","INDEX_VCP":"INTRADAY",
              "INDEX_BURST":"BURST","INDEX_SWING":"SWING"}
    b=c.structural_break
    if not (_aware(c.as_of) and isinstance(c.underlying,str) and c.underlying.strip()
            and isinstance(p.revision,str) and p.revision.strip()
            and _positive(p.max_trigger_age_seconds)):
        return Decision(False,None,None,False,("INVALID_INDEX_PROFILE_OR_CLOCK",))
    if c.playbook not in horizons or c.playbook not in p.allowed_playbooks:
        failures.append("INDEX_PLAYBOOK_NOT_ENABLED_FOR_RESEARCH")
    for key in ("index_identity_verified","causal_data","regime_confirmed",
                "index_structure_reviewed","room_for_trade","not_chasing",
                "fresh_expansion","calendar_verified"):
        require(key)
    if (not _aware(b.known_at) or not _aware(b.base.confirmed_at)
            or not b.base.confirmed_at<b.known_at<=c.as_of
            or (c.as_of-b.known_at).total_seconds()>p.max_trigger_age_seconds):
        failures.append("INDEX_TRIGGER_TIME_INVALID")
    if not all(_positive(x) for x in (b.trigger,b.invalidation,b.observed_close)):
        failures.append("INDEX_STRUCTURE_PRICE_INVALID")
    elif b.direction=="UP":
        if not b.invalidation<b.trigger<b.observed_close:
            failures.append("INDEX_UP_STRUCTURE_INVALID")
        if c.regime is not Regime.BULL:
            failures.append("INDEX_BULL_REGIME_REQUIRED")
    elif b.direction=="DOWN":
        if not b.observed_close<b.trigger<b.invalidation:
            failures.append("INDEX_DOWN_STRUCTURE_INVALID")
        if p.allow_bearish_mirror is not True:
            failures.append("BEARISH_MIRROR_RESEARCH_DISABLED")
        if c.regime is not Regime.BEAR:
            failures.append("INDEX_BEAR_REGIME_REQUIRED")
    else:
        failures.append("INDEX_DIRECTION_UNKNOWN")
    if b.base.direction!=b.direction:
        failures.append("INDEX_BASE_DIRECTION_MISMATCH")
    if c.playbook=="INDEX_ORB":
        if type(c.opening_range_minutes) is not int or c.opening_range_minutes not in (1,3):
            failures.append("INDEX_ORB_TIMEFRAME")
        o=c.opening_trigger
        if (not isinstance(o,ORBTrigger) or o.known_at!=b.known_at
                or not all(_positive(x) for x in (o.level,o.stop,o.observed_close))
                or o.observed_close!=b.observed_close
                or not ((b.direction=="UP" and o.stop<o.level<o.observed_close)
                        or (b.direction=="DOWN" and o.observed_close<o.level<o.stop))):
            failures.append("INDEX_ORB_TRIGGER_UNCONFIRMED")
    if c.playbook=="INDEX_SWING":
        require("market_upside_or_downside_room")
        require("index_higher_timeframe_room")
    if c.playbook in ("INDEX_BURST","INDEX_SWING"):
        require("index_higher_timeframe_location")
    if failures:
        return Decision(False,None,None,False,tuple(failures))
    return Decision(True,"CE" if b.direction=="UP" else "PE",
                    horizons[c.playbook],b.direction=="DOWN",())


def choose_index_reference(c: IndexCandidate, profile: IndexProfile, spot: float,
                           quotes: tuple[ContractQuote,...], policy: Policy) -> Reference | None:
    return _choose_qualified(c.underlying,c.as_of,evaluate_index(c,profile),
                             spot,quotes,policy)
