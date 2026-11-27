"""Fixed-cohort, offline portfolio replay. No broker calls or promotion.

This is not full counterfactual discovery: the original runtime may have
suppressed signals because its own capital was occupied. Compare the same
recorded opportunities and disclose this selection limitation.
"""
from dataclasses import dataclass, replace
from decimal import Decimal
from heapq import heappush, heappop
from contextlib import closing
import json

from .paper import Status, replay
from .policy_comparison import Path, Scenario
from .risk import Risk
from .replay_paths import journal_paths


@dataclass(frozen=True)
class Budget:
    capital: Decimal
    daily_loss_limit: Decimal
    max_trades: int
    max_positions: int = 1

    def __post_init__(self):
        Risk(self.capital, self.daily_loss_limit, self.max_trades, self.max_positions)


def _policy(path, scenario):
    p = path.policy
    return replace(p, immediate_target=scenario.immediate_target,
                   trail_distance=scenario.trail_distance,
                   adverse_points=p.adverse_points + scenario.additional_slippage,
                   round_trip_cost_inr=p.round_trip_cost_inr + scenario.additional_cost_inr,
                   entry_delay_ms=p.entry_delay_ms + scenario.additional_entry_delay_ms,
                   exit_delay_ms=p.exit_delay_ms + scenario.additional_exit_delay_ms)


def _resolution(path, policy):
    """Find the first terminal quote, not the timestamp of the final tape.

    A terminal replay prefix is absorbing. Unknown outcomes retain their
    reservation and are never treated as profitable or confirmed nonfills.
    """
    def run(n):
        return replay(path.plan, token=path.token, epoch=path.epoch,
                      signal_ms=path.signal_ms, quotes=path.quotes[:n], policy=policy)
    result = run(len(path.quotes))
    confirmed = {"entry_expired", "entry_rejected", "entry_stop_invalidated",
                 "entry_risk_increased"}
    if result.reason == "stream_ended":
        return None, result, False
    lo, hi = 1, len(path.quotes)
    while lo < hi:
        mid = (lo + hi) // 2
        if run(mid).reason == "stream_ended":
            lo = mid + 1
        else:
            hi = mid
    known = result.status is Status.CLOSED or (
        result.status is Status.NO_FILL and result.reason in confirmed)
    return path.quotes[lo-1].time_ms, result, known


def simulate(paths, underlyings, scenario: Scenario, budget: Budget):
    """Reserve full premium and fees from signal until terminal evidence.

    Same-clock settlements are conservatively processed after admissions.
    Simultaneous signals are rejected until global sequence ordering is
    available in the portfolio path representation. No compounding of
    gains: capital is capped at original budget, losses reduce it. An
    unresolved reservation blocks further sessions rather than resetting risk.
    """
    paths = tuple(paths)
    if not paths or len(paths) > 3000 or not isinstance(scenario, Scenario) or not isinstance(budget, Budget):
        raise ValueError("invalid bounded portfolio")
    if any(not isinstance(p, Path) or not p.identity for p in paths):
        raise ValueError("invalid path")
    if len({p.identity for p in paths}) != len(paths) or set(underlyings) != {p.identity for p in paths}:
        raise ValueError("invalid cohort identities")
    if any(not isinstance(v, str) or not v.strip() for v in underlyings.values()):
        raise ValueError("invalid underlying")
    if sum(len(p.quotes) for p in paths) > 1_000_000:
        raise ValueError("portfolio quote bound exceeded")
    if len({(p.session,p.signal_ms) for p in paths}) != len(paths):
        raise ValueError("ambiguous simultaneous signal order")
    days = {}
    for p in sorted(paths, key=lambda p: (p.session,p.signal_ms)):
        if any(q.token != p.token or q.epoch != p.epoch for q in p.quotes):
            raise ValueError("invalid path identity")
        clocks = [p.signal_ms, *(q.time_ms for q in p.quotes)]
        if any(type(t) is not int or t < 0 for t in clocks) or any(b <= a for a,b in zip(clocks,clocks[1:])):
            raise ValueError("nonmonotonic portfolio path clock")
        days.setdefault(p.session, []).append(p)
    ledger = []
    total = peak = drawdown = Decimal(0)
    blocked = False
    serial = 0
    daily = []
    for day, batch in days.items():
        available = budget.capital + min(total, Decimal(0))
        if blocked or available <= 0:
            blocked = True
            ledger.extend({"identity":p.identity,"status":"BLOCKED_PRIOR_SESSION"} for p in batch)
            continue
        risk = Risk(available, min(available,budget.daily_loss_limit),
                    budget.max_trades,budget.max_positions)
        pending = []
        unresolved = 0
        def settle(before=None):
            nonlocal total, peak, drawdown, unresolved
            while pending and (before is None or pending[0][0] < before):
                at, _, token, result, known, item = heappop(pending)
                if not known:
                    risk.halted = True
                    item["status"] = "UNRESOLVED"
                    unresolved += 1
                    continue
                risk.settle(token,result)
                item["status"] = result.status.value
                item["net_inr"] = str(result.net_inr) if result.net_inr is not None else "0"
                item["resolved_ms"] = at
                if result.status is Status.CLOSED:
                    total += result.net_inr
                    peak = max(peak,total)
                    drawdown = max(drawdown,peak-total)
        for path in batch:
            settle(path.signal_ms)
            policy = _policy(path,scenario)
            reserve = path.plan.entry * policy.quantity + policy.round_trip_cost_inr
            item = {"identity":path.identity,"status":"RISK_REJECTED","net_inr":None}
            ledger.append(item)
            if not risk.admit(path.token,underlyings[path.identity],reserve):
                continue
            item["reserved_inr"] = str(reserve)
            item["status"] = "PENDING"
            at, result, known = _resolution(path,policy)
            if at is None:
                # Keep the reservation to the session end; there is no
                # causal terminal timestamp at which it can be released.
                unresolved += 1
                item["status"] = "UNRESOLVED"
            else:
                serial += 1
                heappush(pending,(at,serial,path.token,result,known,item))
        settle()
        blocked = bool(unresolved)
        daily.append({"session":day.isoformat(),"admissions":risk.trades,
                      "observed_net_inr":str(risk.realized),"unresolved":unresolved,
                      "retained_reservations":len(risk.reservations)})
    complete = not blocked and all(x["status"] != "BLOCKED_PRIOR_SESSION" for x in ledger)
    return {"scenario":scenario.name,"original_signals":len(paths),
            "admissions":sum(d["admissions"] for d in daily),
            "risk_rejections":sum(x["status"] == "RISK_REJECTED" for x in ledger),
            "closed":sum(x["status"] == "CLOSED" for x in ledger),
            "unresolved":sum(x["status"] == "UNRESOLVED" for x in ledger),
            "observed_net_inr":str(total),"complete_net_inr":str(total) if complete else None,
            "realized_drawdown_inr":str(drawdown),
            "daily":daily,"ledger":ledger,"cohort_complete":complete,
            "full_opportunity_universe":False,"portfolio_validated":False,"live_eligible":False}


def compare_runs(journal, runs, owner, account, scenarios, budget, *, first_test_day, min_test_sessions, all_opportunities=False):
    """Compare fixed portfolios on original signals or independent opportunity episodes."""
    from datetime import date
    if type(all_opportunities) is not bool:
        raise ValueError("invalid opportunity cohort mode")
    runs, scenarios = tuple(runs), tuple(scenarios)
    if (type(first_test_day) is not date or type(min_test_sessions) is not int
            or min_test_sessions < 1 or not 1 <= len(runs) <= 30 or len(set(runs)) != len(runs)
            or not 2 <= len(scenarios) <= 8 or any(not isinstance(s,Scenario) for s in scenarios)
            or len({s.name for s in scenarios}) != len(scenarios)):
        raise ValueError("invalid fixed comparison")
    paths, underlying, days = [], {}, set()
    experiment = None
    for run in runs:
        with closing(journal.connect()) as db:
            if journal.authorize(db,run,owner,account) != "CLOSED":
                raise ValueError("normally closed run required")
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
        key = cfg.get("research_experiment_id")
        if not isinstance(key,str) or not key.strip() or (experiment is not None and key != experiment):
            raise ValueError("one predeclared experiment required")
        experiment = key
        day = date.fromisoformat(cfg["settings"]["session_date"])
        if day in days:
            raise ValueError("one run per session required")
        days.add(day)
        if day < first_test_day:
            continue
        tokens = {c["token"]:c["underlying"] for c in cfg["contracts"]}
        batch = journal_paths(journal,run,owner,account,all_opportunities=all_opportunities)
        paths.extend(batch)
        if len(paths) > 3000:
            raise ValueError("portfolio signal bound exceeded")
        underlying.update({p.identity:tokens[p.token] for p in batch})
    if not any(d < first_test_day for d in days) or len({p.session for p in paths}) < min_test_sessions:
        raise ValueError("insufficient chronological signal sessions")
    reports = {s.name:simulate(paths,underlying,s,budget) for s in scenarios}
    return {"baseline":scenarios[0].name,"scenarios":reports,
            "portfolio_independent_episode_cohort":all_opportunities,
            "full_opportunity_universe":False,"portfolio_validated":False,"live_eligible":False}
