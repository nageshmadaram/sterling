"""Fixed-cohort, offline portfolio replay. No broker calls or promotion.

This is not full counterfactual discovery: the original runtime may have
suppressed signals because its own capital was occupied. Compare the same
recorded opportunities and disclose this selection limitation.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from heapq import heappush, heappop
from contextlib import closing
import json

from .experiment import require_same

from .paper import Execution, Status, evidence_status
from .policy_comparison import Path, Scenario, scenario_policy, rank_admitted
from .risk import Risk
from .capital import opening_capital
from .replay_paths import journal_paths


@dataclass(frozen=True)
class Budget:
    capital: Decimal
    daily_loss_limit: Decimal
    max_trades: int
    max_positions: int = 1

    def __post_init__(self):
        Risk(self.capital, self.daily_loss_limit, self.max_trades, self.max_positions)


def _resolution(path, policy):
    """Resolve at the first terminal quote in one chronological pass."""
    execution = Execution(path.plan,token=path.token,epoch=path.epoch,
                          signal_ms=path.signal_ms,policy=policy)
    for quote in path.quotes:
        result = execution.advance(quote)
        if result is not None:
            known = evidence_status(result.status.value,result.reason) != Status.UNRESOLVED.value
            return execution.terminal_ms,result,known
    return None,execution.finish(),False


def simulate(paths, underlyings, scenario: Scenario, budget: Budget, *, sessions=None,
             selected_ids=None):
    """Reserve full premium and fees from signal until terminal evidence.

    Same-clock settlements are conservatively processed after admissions.
    Simultaneous signals require distinct original capture sequences.
    Same-clock settlements still occur after all admissions at that clock.
    No compounding of
    gains: capital is capped at original budget, losses reduce it. An
    unresolved reservation blocks further sessions rather than resetting risk.
    """
    paths = tuple(paths)
    if len(paths) > 3000 or not isinstance(scenario, Scenario) or not isinstance(budget, Budget):
        raise ValueError("invalid bounded portfolio")
    if any(not isinstance(p, Path) or not p.identity for p in paths):
        raise ValueError("invalid path")
    if len({p.identity for p in paths}) != len(paths) or set(underlyings) != {p.identity for p in paths}:
        raise ValueError("invalid cohort identities")
    identities = {p.identity for p in paths}
    if selected_ids is not None:
        selected_ids = frozenset(selected_ids)
        if not selected_ids.issubset(identities):
            raise ValueError("selection outside declared portfolio cohort")
    # Check the ranking evidence even on subsequently blocked sessions.
    rank_allowed = {p.identity:rank_admitted(p,scenario) for p in paths}
    if any(not isinstance(v, str) or not v.strip() for v in underlyings.values()):
        raise ValueError("invalid underlying")
    if sum(len(p.quotes) for p in paths) > 1_000_000:
        raise ValueError("portfolio quote bound exceeded")
    # Sequence is run-local; journal adapters guarantee one run per session.
    # Synthetic paths may omit it only when no simultaneous signals need it.
    by_clock, by_day = {}, {}
    for path in paths:
        seq = path.signal_sequence
        if seq is not None and (type(seq) is not int or seq <= 0):
            raise ValueError("invalid capture signal sequence")
        by_clock.setdefault((path.session,path.signal_ms),[]).append(seq)
        if seq is not None:
            by_day.setdefault(path.session,[]).append((seq,path.signal_ms))
    for seqs in by_clock.values():
        if len(seqs)>1 and (None in seqs or len(set(seqs))!=len(seqs)):
            raise ValueError("ambiguous simultaneous signal order")
    for rows in by_day.values():
        ordered = sorted(rows)
        if any(b[0]<=a[0] or b[1]<a[1] for a,b in zip(ordered,ordered[1:])):
            raise ValueError("inconsistent capture sequence and clock")
    observed_days = {p.session for p in paths}
    session_days = tuple(sessions) if sessions is not None else tuple(sorted(observed_days))
    if (not session_days or len(session_days) > 30
            or any(type(d) is not date for d in session_days)
            or len(set(session_days)) != len(session_days)
            or not observed_days.issubset(session_days)):
        raise ValueError("invalid declared session cohort")
    days = {d: [] for d in sorted(session_days)}
    for p in sorted(paths, key=lambda p: (p.session,p.signal_ms,p.signal_sequence or 0)):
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
        available = opening_capital(budget.capital,total)
        if blocked or available <= 0:
            blocked = True
            ledger.extend({"identity":p.identity,"status":"BLOCKED_PRIOR_SESSION"} for p in batch)
            daily.append({"session":day.isoformat(),"opportunities":len(batch),
                          "admissions":0,"observed_net_inr":"0","unresolved":0,
                          "retained_reservations":None,"blocked":True})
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
            policy = scenario_policy(path,scenario)
            reserve = path.plan.entry * policy.quantity + policy.round_trip_cost_inr
            item = {"identity":path.identity,"status":"RISK_REJECTED","net_inr":None}
            ledger.append(item)
            if selected_ids is not None and path.identity not in selected_ids:
                item["status"] = "PROBABILITY_REJECTED"
                continue
            if not rank_allowed[path.identity]:
                item["status"] = "RANK_REJECTED"
                continue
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
        daily.append({"session":day.isoformat(),"opportunities":len(batch),
                      "admissions":risk.trades,"observed_net_inr":str(risk.realized),
                      "unresolved":unresolved,"retained_reservations":len(risk.reservations),
                      "blocked":False})
    complete = not blocked and all(x["status"] != "BLOCKED_PRIOR_SESSION" for x in ledger)
    return {"scenario":scenario.name,"original_signals":len(paths),
            "admissions":sum(d["admissions"] for d in daily),
            "risk_rejections":sum(x["status"] == "RISK_REJECTED" for x in ledger),
            "rank_rejections":sum(x["status"] == "RANK_REJECTED" for x in ledger),
            "probability_rejections":sum(x["status"] == "PROBABILITY_REJECTED" for x in ledger),
            "closed":sum(x["status"] == "CLOSED" for x in ledger),
            "unresolved":sum(x["status"] == "UNRESOLVED" for x in ledger),
            "observed_net_inr":str(total),"complete_net_inr":str(total) if complete else None,
            "realized_drawdown_inr":str(drawdown),
            "sessions":len(daily),"zero_opportunity_sessions":sum(not d["opportunities"] for d in daily),
            "observed_net_per_session_inr":str(total/len(daily)) if complete else None,
            "daily":daily,"ledger":ledger,"cohort_complete":complete,
            "full_opportunity_universe":False,"portfolio_validated":False,"live_eligible":False}


def compare_runs(journal, runs, owner, account, scenarios, budget, *, first_test_day, min_test_sessions, all_opportunities=False):
    """Compare fixed portfolios on original signals or independent opportunity episodes.

    Zero-opportunity sessions remain in the denominator. Observed capture
    coverage is disclosed; it does not establish complete exchange coverage.
    """
    if type(all_opportunities) is not bool:
        raise ValueError("invalid opportunity cohort mode")
    runs, scenarios = tuple(runs), tuple(scenarios)
    if (type(first_test_day) is not date or type(min_test_sessions) is not int
            or min_test_sessions < 1 or not 1 <= len(runs) <= 30 or len(set(runs)) != len(runs)
            or not 2 <= len(scenarios) <= 8 or any(not isinstance(s,Scenario) for s in scenarios)
            or len({s.name for s in scenarios}) != len(scenarios)):
        raise ValueError("invalid fixed comparison")
    paths, underlying, days = [], {}, set()
    coverage = []
    experiment = None
    for run in runs:
        with closing(journal.connect()) as db:
            if journal.authorize(db,run,owner,account) != "CLOSED":
                raise ValueError("normally closed run required")
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
            frames, admitted, unknown, first, last = db.execute(
                "SELECT count(*),coalesce(sum(a.admitted=1),0),"
                "coalesce(sum(a.admitted IS NULL),0),min(f.seq),max(f.seq) "
                "FROM frames f LEFT JOIN frame_admission a ON a.run=f.run AND a.seq=f.seq "
                "WHERE f.run=?",(run,)).fetchone()
        experiment = require_same(experiment, cfg)
        day = date.fromisoformat(cfg["settings"]["session_date"])
        if day in days:
            raise ValueError("one run per session required")
        days.add(day)
        if day < first_test_day:
            continue
        if not frames or not admitted:
            raise ValueError("holdout session lacks admitted capture evidence")
        if all_opportunities and unknown:
            raise ValueError("independent cohort requires known frame admission")
        coverage.append({"session":day.isoformat(),"recorded_frames":frames,
                         "admitted_frames":admitted,"unknown_admission":unknown,
                         "internal_sequence_gaps":last-first+1-frames})
        tokens = {c["token"]:c["underlying"] for c in cfg["contracts"]}
        batch = journal_paths(journal,run,owner,account,all_opportunities=all_opportunities)
        paths.extend(batch)
        if len(paths) > 3000:
            raise ValueError("portfolio signal bound exceeded")
        underlying.update({p.identity:tokens[p.token] for p in batch})
    holdout_days = sorted(d for d in days if d >= first_test_day)
    if not any(d < first_test_day for d in days) or len(holdout_days) < min_test_sessions:
        raise ValueError("insufficient chronological sessions")
    reports = {s.name:simulate(paths,underlying,s,budget,sessions=holdout_days) for s in scenarios}
    return {"baseline":scenarios[0].name,"scenarios":reports,
            "capture_coverage":sorted(coverage,key=lambda row:row["session"]),
            "portfolio_independent_episode_cohort":all_opportunities,
            "full_opportunity_universe":False,"portfolio_validated":False,"live_eligible":False}
