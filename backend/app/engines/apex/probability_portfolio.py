"""Portfolio-level chronological probability experiment, no execution authority.

Compare identical observed opportunities and budgets. The probability model
uses only earlier-session target labels; the portfolio simulator allocates
capital separately under each gate. A descriptive pass is not promotion.
"""
from contextlib import closing
from datetime import date
from decimal import Decimal
import json

from .experiment import require_same
from .policy_comparison import Scenario, rank_admitted
from .portfolio_replay import Budget, simulate
from .replay_paths import journal_paths
from .research_gate import Specification, fit_selection
from .capture_window import coverage as window_coverage


def evaluate(paths, sides, underlyings, scenario, budget, spec, *, sessions=None):
    paths = tuple(paths)
    if not isinstance(scenario,Scenario) or not isinstance(budget,Budget):
        raise ValueError("invalid scenario or budget")
    if set(underlyings) != {p.identity for p in paths}:
        raise ValueError("underlying cohort mismatch")
    model, test, selected = fit_selection(paths,sides,spec)
    ids = frozenset(p.identity for p in selected)
    effective = [p for p in selected if rank_admitted(p,scenario)]
    holdout_underlyings = {p.identity:underlyings[p.identity] for p in test}
    days = tuple(sessions) if sessions is not None else tuple(sorted({p.session for p in test}))
    if any(type(d) is not date or d < spec.test_start for d in days):
        raise ValueError("invalid holdout calendar")
    baseline = simulate(test,holdout_underlyings,scenario,budget,sessions=days)
    gated = simulate(test,holdout_underlyings,scenario,budget,sessions=days,selected_ids=ids)
    failures = []
    if model.paired_delta_bounds[1] >= 0:
        failures.append("MODEL_SUPERIORITY_NOT_ESTABLISHED")
    if (len(effective) < spec.min_selected_signals or
            len({p.session for p in effective}) < spec.min_selected_sessions):
        failures.append("INSUFFICIENT_SELECTED_SUPPORT")
    if (gated["admissions"] < spec.min_selected_signals or
            sum(d["admissions"] > 0 for d in gated["daily"]) < spec.min_selected_sessions):
        failures.append("INSUFFICIENT_PORTFOLIO_ADMISSIONS")
    delta = None
    if baseline["complete_net_inr"] is None or gated["complete_net_inr"] is None:
        failures.append("INCOMPLETE_PORTFOLIO_EVIDENCE")
    else:
        base_net = Decimal(baseline["complete_net_inr"])
        gate_net = Decimal(gated["complete_net_inr"])
        delta = gate_net-base_net
        if gate_net <= 0:
            failures.append("NONPOSITIVE_GATED_NET")
        if delta <= 0:
            failures.append("NO_NET_IMPROVEMENT")
    if Decimal(gated["realized_drawdown_inr"]) > Decimal(baseline["realized_drawdown_inr"]):
        failures.append("HIGHER_REALIZED_DRAWDOWN")
    return {"test_start":spec.test_start.isoformat(),
            "probability_floor":str(spec.probability_floor),
            "side_probability":{k:str(v) for k,v in model.side_probabilities.items()},
            "side_train_known":model.side_train_known,
            "paired_brier_delta_bounds":[str(v) for v in model.paired_delta_bounds],
            "selected_signals":len(selected),"selected_after_rank":len(effective),
            "baseline":baseline,"gated":gated,
            "net_delta_inr":str(delta) if delta is not None else None,
            "failures":failures,"descriptive_gate_pass":not failures,
            "calibrated":False,"portfolio_validated":False,"live_eligible":False}


def load_cohort(journal,runs,owner,account,*,plan_digest=None,capture_window=None):
    """Use independent opportunity episodes from compatible, normally closed runs.

    Include zero-opportunity holdout sessions. Refuse unknown admission or
    internal sequence loss; even gap-free capture cannot prove exchange coverage.
    """
    if plan_digest is not None and capture_window is None:
        raise ValueError("frozen validation requires declared capture window")
    runs = tuple(runs)
    if not 1 <= len(runs) <= 30 or len(set(runs)) != len(runs):
        raise ValueError("distinct bounded runs required")
    paths,sides,underlyings,days,coverage = [],{},{},set(),[]
    experiment = None
    remaining_quotes = 1_000_000
    for run in runs:
        with closing(journal.connect()) as db:
            if journal.authorize(db,run,owner,account) != "CLOSED":
                raise ValueError("normally closed run required")
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
            # Legacy read-only journals may not contain this additive table.
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='paper_abandonments'").fetchone():
                if db.execute("SELECT 1 FROM paper_abandonments WHERE run=?",(run,)).fetchone():
                    raise ValueError("Abandoned paper runs cannot enter consolidated validation")
            count,admitted,unknown,first,last = db.execute(
                "SELECT count(*),coalesce(sum(a.admitted=1),0),"
                "coalesce(sum(a.admitted IS NULL),0),min(f.seq),max(f.seq) "
                "FROM frames f LEFT JOIN frame_admission a ON a.run=f.run AND a.seq=f.seq "
                "WHERE f.run=?",(run,)).fetchone()
        experiment = require_same(experiment,cfg)
        if plan_digest is not None and cfg.get("research_validation_digest") != plan_digest:
            raise ValueError("validation plan not bound to every run")
        markers = journal.replay_boundaries(run,owner,account)
        if plan_digest is not None and markers is None:
            raise ValueError("frozen validation requires explicit capture boundary evidence")
        day = date.fromisoformat(cfg["settings"]["session_date"])
        if day in days:
            raise ValueError("duplicate session")
        days.add(day)
        if not count or not admitted or unknown or last-first+1 != count:
            raise ValueError("incomplete frame admission or sequence evidence")
        window_report = {}
        if capture_window is not None:
            from dataclasses import asdict
            if cfg.get("research_capture_window") != asdict(capture_window):
                raise ValueError("capture window not bound to run")
            if count>200_000:
                raise ValueError("frame bound exceeded")
            with closing(journal.connect()) as db:
                journal.authorize(db,run,owner,account)
                window_report = window_coverage(capture_window,day,
                    (row[0] for row in db.execute(
                        "SELECT f.unix FROM frames f JOIN frame_admission a ON a.run=f.run AND a.seq=f.seq "
                        "WHERE f.run=? AND a.admitted=1 ORDER BY f.seq",(run,))))
        coverage.append({"session":day.isoformat(),"recorded_frames":count,"admitted_frames":admitted,
                         **window_report,
                         "boundary_protocol_recorded":markers is not None,
                         "observed_disconnects":sum(reason=="feed_disconnected" for _,reason in markers)
                             if markers is not None else None})
        contracts = {c["token"]:c for c in cfg["contracts"]}
        batch = journal_paths(journal,run,owner,account,all_opportunities=True,
                              max_total_quotes=remaining_quotes)
        remaining_quotes -= sum(len(p.quotes) for p in batch)
        paths.extend(batch)
        if len(paths) > 3000:
            raise ValueError("portfolio cohort bound exceeded")
        for p in batch:
            sides[p.identity] = contracts[p.token]["option_type"]
            underlyings[p.identity] = contracts[p.token]["underlying"]
    return paths,sides,underlyings,sorted(days),sorted(coverage,key=lambda r:r["session"]),experiment


def evaluate_runs(journal,runs,owner,account,scenario,budget,spec):
    paths,sides,underlyings,days,coverage,experiment = load_cohort(journal,runs,owner,account)
    result = evaluate(paths,sides,underlyings,scenario,budget,spec,
                      sessions=[d for d in days if d >= spec.test_start])
    result["capture_coverage"] = sorted(coverage,key=lambda r:r["session"])
    result["experiment_fingerprint"] = experiment[1]
    result["complete_exchange_coverage"] = False
    return result
