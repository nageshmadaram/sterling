"""Paired, paper-only comparison of predeclared exit and execution policies."""
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Iterable

from . import PricePlan
from .adaptive_trail import VolatilityTrail
from .paper import Policy, Quote, evidence_status, replay
from .validation import Trial, summarize


@dataclass(frozen=True)
class Path:
    identity: str
    session: date
    plan: PricePlan
    token: int
    epoch: int
    signal_ms: int
    quotes: tuple[Quote, ...]
    policy: Policy
    opportunity_rank: dict | None = None


@dataclass(frozen=True)
class Scenario:
    name: str
    immediate_target: bool
    trail_distance: Decimal
    additional_slippage: Decimal = Decimal(0)
    additional_cost_inr: Decimal = Decimal(0)
    additional_entry_delay_ms: int = 0
    additional_exit_delay_ms: int = 0
    volatility_trail: VolatilityTrail | None = None
    protect_net_point: bool = False
    require_top_rank: bool = False

    def __post_init__(self):
        if not self.name or type(self.immediate_target) is not bool:
            raise ValueError("invalid scenario")
        for v in (self.trail_distance, self.additional_slippage, self.additional_cost_inr):
            if not isinstance(v, Decimal) or not v.is_finite() or v < 0:
                raise ValueError("invalid scenario price or cost")
        if self.trail_distance == 0:
            raise ValueError("invalid trail")
        if type(self.require_top_rank) is not bool:
            raise ValueError("invalid ranking gate")
        if type(self.protect_net_point) is not bool:
            raise ValueError("invalid net protection flag")
        if self.volatility_trail is not None and (
                not isinstance(self.volatility_trail, VolatilityTrail)
                or self.trail_distance > self.volatility_trail.max_distance):
            raise ValueError("invalid adaptive trail")
        if self.immediate_target and (self.volatility_trail is not None or self.protect_net_point):
            raise ValueError("adaptive protection requires runner policy")
        for n in (self.additional_entry_delay_ms, self.additional_exit_delay_ms):
            if type(n) is not int or n < 0:
                raise ValueError("invalid additional latency")


def scenario_policy(path, scenario):
    """Single policy compiler for signal, probability and portfolio replay."""
    p = path.policy
    return replace(p, immediate_target=scenario.immediate_target,
                trail_distance=scenario.trail_distance,
                volatility_trail=scenario.volatility_trail,
                protect_net_point=scenario.protect_net_point,
                adverse_points=p.adverse_points + scenario.additional_slippage,
                round_trip_cost_inr=p.round_trip_cost_inr + scenario.additional_cost_inr,
                entry_delay_ms=p.entry_delay_ms + scenario.additional_entry_delay_ms,
                exit_delay_ms=p.exit_delay_ms + scenario.additional_exit_delay_ms)


def rank_admitted(path, scenario):
    if not scenario.require_top_rank:
        return True
    r = path.opportunity_rank
    if not isinstance(r, dict) or type(r.get("rank")) is not int or type(r.get("peers")) is not int or not 1 <= r["rank"] <= r["peers"]:
        raise ValueError("missing or invalid ranking evidence")
    return r["rank"] == 1


def _trial(path, scenario):
    if not rank_admitted(path,scenario):
        # A deliberate policy abstention is not an execution nonfill.
        # Per-signal metrics keep the original cohort denominator.
        return Trial(path.session,path.identity,"NO_FILL",None,None)
    p = scenario_policy(path, scenario)
    r = replay(path.plan, token=path.token, epoch=path.epoch, signal_ms=path.signal_ms,
               quotes=path.quotes, policy=p)
    # Missing/invalid data before entry is not a proven zero-return nonfill.
    status = evidence_status(r.status.value, r.reason)
    return Trial(path.session, path.identity, status, r.gross_points, r.net_inr)


def compare(paths: Iterable[Path], scenarios: Iterable[Scenario], *,
            first_test_day: date, min_test_sessions: int):
    """Compare fixed policies on identical, externally validated full paths.

    Paths must be recorded independently of when any policy exits. Truncated
    paths remain unresolved where required. This is a per-signal comparison,
    not a portfolio simulation: overlapping capital usage is not modeled.
    No policy selection, threshold fitting, or live promotion is performed.
    """
    if type(first_test_day) is not date or type(min_test_sessions) is not int or min_test_sessions < 1:
        raise ValueError("invalid holdout requirements")
    paths, scenarios = tuple(paths), tuple(scenarios)
    if len(scenarios) < 2 or len({s.name for s in scenarios}) != len(scenarios):
        raise ValueError("distinct comparison scenarios required")
    if any(not p.identity or type(p.session) is not date for p in paths):
        raise ValueError("invalid path identity")
    if len({(p.session,p.identity) for p in paths}) != len(paths):
        raise ValueError("duplicate path")
    test = [p for p in paths if p.session >= first_test_day]
    dev = [p for p in paths if p.session < first_test_day]
    if not dev or len({p.session for p in test}) < min_test_sessions:
        raise ValueError("insufficient chronological sessions")
    rows = {s.name: [_trial(p,s) for p in test] for s in scenarios}
    baseline = scenarios[0].name
    metrics = {}
    for name, trials in rows.items():
        known = [(a,b) for a,b in zip(rows[baseline],trials)
                 if a.status != "UNRESOLVED" and b.status != "UNRESOLVED"]
        deltas = [(b.net_inr or Decimal(0)) - (a.net_inr or Decimal(0))
                  for a,b in known]
        metrics[name] = {
            **summarize(trials),
            "paired_resolved": len(known),
            "paired_missing": len(test)-len(known),
            "paired_observed_delta_inr": str(sum(deltas,Decimal(0))),
            "paired_net_delta_per_signal_inr": str(sum(deltas,Decimal(0))/len(test))
                 if len(known) == len(test) else None,
            "worst_closed_net_inr": str(min(r.net_inr for r in trials if r.status == "CLOSED"))
                 if any(r.status == "CLOSED" for r in trials) else None,
        }
    return {"baseline":baseline,"holdout_signals":len(test),"scenarios":metrics,
            "live_eligible":False,"portfolio_validated":False}
