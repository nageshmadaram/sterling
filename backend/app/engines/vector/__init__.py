"""VECTOR source gates. Research only: no orders, I/O, or invented pattern thresholds.

The caller must supply causal, reviewed price-action evidence. This module
does not claim to detect chart structures or to certify an executable signal.
Unknown evidence cannot pass a mandatory gate.
"""
from dataclasses import dataclass
from datetime import datetime, time
from enum import Enum
from math import isfinite
from typing import Mapping
from zoneinfo import ZoneInfo


class Play(str, Enum):
    ORB = "ORB"
    EARLY_FLAG = "EARLY_FLAG"
    MID_VCP = "MID_VCP"
    FOLLOW_FLAG = "FOLLOW_FLAG"
    SIP = "SIP"
    FADE = "FADE"
    IPO = "IPO"
    BURST = "BURST"
    SWING = "SWING"
    SWING_EP = "SWING_EP"
    BTST = "BTST"
    PEAD = "PEAD"


class Regime(str, Enum):
    BULL = "BULL"
    BEAR = "BEAR"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Fact:
    value: bool
    observed_at: datetime
    provenance: str


@dataclass(frozen=True)
class Candidate:
    underlying: str
    asset: str  # STOCK or INDEX
    play: Play
    as_of: datetime
    regime: Regime
    facts: Mapping[str, Fact]
    trigger: float
    invalidation: float
    gain_pct: float | None = None
    rvol20: float | None = None
    rvol30: float | None = None
    base_minutes: float | None = None
    opening_range_minutes: int | None = None
    flag_minutes: int | None = None
    weekly_bases_reviewed: int | None = None


@dataclass(frozen=True)
class Decision:
    eligible: bool
    option_side: str | None
    horizon: str | None
    reduced_risk: bool
    reasons: tuple[str, ...]
    research_only: bool = True


# Source references resolve to docs/strategies/vector-source-specification.md.
_COMMON = ("causal_data", "regime_confirmed", "active_universe",
           "location_valid", "context_valid", "nature_valid",
           "trigger_confirmed", "structural_stop", "room_for_trade",
           "not_chasing")
_REQUIRED = {
    Play.ORB: ("prior_base", "fresh_expansion", "orb_context"),  # S05
    Play.EARLY_FLAG: ("prior_day_mover", "above_ma10_20_30m", "flag_break"),  # S08
    Play.MID_VCP: ("fresh_base", "near_avwap", "no_near_resistance"),  # S08
    Play.FOLLOW_FLAG: ("leader", "prompt_flag", "near_original_pivot",
                       "ema_flag", "flag_break"),  # S08
    Play.SIP: ("earnings_reaction", "sip_classified", "valid_ep_entry",
               "valid_ep_stop"),  # S07/S08
    Play.FADE: ("earnings_reaction", "upward_reaction", "major_resistance",
                "bearish_structure_near_or_below_vwap"),  # S04
    Play.IPO: ("listing_session", "microbase_30s_or_1m", "fresh_expansion"),  # S05
    Play.BURST: ("leader", "fresh_base", "fresh_expansion", "linear_nature",
                 "weekly_location_valid"),  # S10
    Play.SWING: ("leader", "fresh_base", "fresh_expansion", "linear_nature",
                 "historical_continuation", "stock_upside_room",
                 "weekly_location_valid"),  # S11/S13
    Play.SWING_EP: ("earnings_reaction", "swing_ep_classified",
                    "fresh_base", "linear_nature", "historical_continuation",
                    "stock_upside_room", "stop_is_known_lod"),  # S07/S08
}
_HORIZONS = {
    Play.ORB: "INTRADAY", Play.EARLY_FLAG: "INTRADAY",
    Play.MID_VCP: "INTRADAY", Play.FOLLOW_FLAG: "INTRADAY",
    Play.SIP: "INTRADAY", Play.FADE: "INTRADAY", Play.IPO: "INTRADAY",
    Play.BURST: "BURST", Play.SWING: "SWING", Play.SWING_EP: "SWING",
}


def _aware(dt):
    return isinstance(dt, datetime) and dt.tzinfo is not None and dt.utcoffset() is not None


def _positive(x):
    return type(x) in (int, float) and isfinite(x) and x > 0


def _at_least(x, threshold):
    return type(x) in (int, float) and isfinite(x) and x >= threshold


def evaluate(c: Candidate) -> Decision:
    """Return source qualification, never a broker instruction.

    Facts are not inferred from quotes here. The upstream adapter must validate
    timestamps, session, instrument identity, provenance and pattern semantics.
    """
    reasons = []

    def fail(reason):
        if reason not in reasons:
            reasons.append(reason)

    def present(key):
        fact = c.facts.get(key)
        return (isinstance(fact, Fact) and fact.value is True
                and isinstance(fact.provenance, str) and bool(fact.provenance.strip())
                and _aware(fact.observed_at) and _aware(c.as_of)
                and fact.observed_at <= c.as_of)

    def require(*keys):
        for key in keys:
            if not present(key):
                fail("UNCONFIRMED:" + key)

    if not _aware(c.as_of) or not isinstance(c.underlying, str) or not c.underlying.strip():
        fail("INVALID_IDENTITY_OR_CLOCK")
    if not isinstance(c.play, Play) or c.play not in _REQUIRED:
        return Decision(False, None, None, False, ("PLAYBOOK_RULES_INCOMPLETE",))
    if c.asset != "STOCK":
        # Index-specific application and PE mirrors are not supplied by S01-S14.
        fail("INDEX_ADAPTATION_NOT_VALIDATED" if c.asset == "INDEX" else "INVALID_ASSET")
    bearish = c.play is Play.FADE
    if not (_positive(c.trigger) and _positive(c.invalidation)):
        fail("INVALID_PRICE")
    elif (bearish and c.invalidation <= c.trigger) or (not bearish and c.invalidation >= c.trigger):
        fail("INVALID_STRUCTURAL_STOP_DIRECTION")

    require(*_COMMON, *_REQUIRED[c.play])
    reduced = False
    if c.regime is Regime.BEAR:
        if bearish:
            reduced = True
        elif c.play in (Play.SIP, Play.SWING_EP, Play.IPO):
            require("fresh_event_exception")
            reduced = True
        elif c.play is Play.MID_VCP:
            require("selective_bear_midmarket")
            reduced = True
        else:
            fail("BEAR_REGIME_LONG_BLOCKED")
    elif c.regime is Regime.BULL:
        # Conservative research policy, not a source assertion that fades never
        # occur in bull markets: require a validated exception before enabling.
        if bearish:
            fail("BULL_REGIME_FADE_POLICY_UNDEFINED")
    else:
        fail("REGIME_UNKNOWN")

    if c.play is Play.ORB and (type(c.opening_range_minutes) is not int or c.opening_range_minutes not in (1, 3)):
        fail("ORB_TIMEFRAME")
    if c.play is Play.FOLLOW_FLAG:
        if not _at_least(c.gain_pct, 4):
            fail("GAIN_BELOW_4_PERCENT_OR_UNKNOWN")
        if not _at_least(c.rvol20, 2):
            fail("RVOL20_BELOW_2_OR_UNKNOWN")
        if type(c.flag_minutes) is not int or c.flag_minutes not in (15, 30):
            fail("FLAG_TIMEFRAME")
    if c.play is Play.MID_VCP or (c.play is Play.SIP and present("midmarket_vcp_entry")):
        require(*_REQUIRED[Play.MID_VCP])
        if not present("validated_liquid_watchlist") and not _at_least(c.rvol30, 2):
            fail("RVOL30_BELOW_2_OR_UNKNOWN")
        if not _positive(c.base_minutes) or c.base_minutes > 150:
            fail("BASE_DURATION_UNQUALIFIED")
        # 09:45 and 150 minutes use the conservative ends of source ranges;
        # neither is asserted to be an empirically optimized threshold.
        if _aware(c.as_of) and c.as_of.astimezone(ZoneInfo("Asia/Kolkata")).time() < time(9, 45):
            fail("MIDMARKET_TOO_EARLY")
        if _positive(c.trigger) and _positive(c.invalidation):
            if 100 * abs(c.trigger - c.invalidation) / c.trigger > 1.25:
                fail("BEGINNER_STRUCTURAL_STOP_TOO_WIDE")
    if c.play in (Play.SWING, Play.SWING_EP):
        if type(c.weekly_bases_reviewed) is not int or c.weekly_bases_reviewed < 2:
            fail("INSUFFICIENT_WEEKLY_BASE_HISTORY")
        if not present("market_upside_room"):
            require("validated_high_context_exception")
    if c.play is Play.SWING_EP and (type(c.opening_range_minutes) is not int or c.opening_range_minutes != 3):
        fail("EP_REQUIRES_3M_ORB")
    if c.play is Play.SIP and not (present("midmarket_vcp_entry") or
                                     (type(c.opening_range_minutes) is int and c.opening_range_minutes == 3)):
        fail("SIP_ENTRY_TIMEFRAME")
    if c.play is Play.IPO and (type(c.opening_range_minutes) is not int or c.opening_range_minutes not in (1, 3)):
        fail("IPO_ORB_TIMEFRAME")
    if reasons:
        return Decision(False, None, None, reduced, tuple(reasons))
    return Decision(True, "PE" if bearish else "CE", _HORIZONS[c.play], reduced, ())
