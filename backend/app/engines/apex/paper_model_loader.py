"""Recompute a forward paper gate from scoped, frozen research evidence."""
from contextlib import closing
from datetime import date
from decimal import Decimal
import json
from hashlib import sha256
from .experiment import fingerprint
from .paper_gate import PaperGate
from .validation_workflow import parse_plan, evaluate_runs


_EXECUTION_FIELDS = ("immediate_target","trail_distance","volatility_trail","protect_net_point",
                     "adverse_points","round_trip_cost_inr","entry_delay_ms","exit_delay_ms")


def _capture_identity(config):
    copy = dict(config)
    for k in ("research_probability","paper_probability_model","research_validation_digest",
              "capital_inr","daily_loss_limit_inr","max_trades","research_validation_plan",
              "research_capture_window","session_capital_evidence"):
        copy.pop(k,None)
    copy["settings"] = {k:v for k,v in config["settings"].items() if k not in _EXECUTION_FIELDS}
    return fingerprint(copy)


def check_forward_policy(source,current,plan,settings,risk):
    if _capture_identity(source)!=_capture_identity(current):
        raise ValueError("forward capture or entry settings differ from research")
    c = plan.candidate
    old = source["settings"]
    expected = {
        "immediate_target":c.immediate_target,"trail_distance":c.trail_distance,
        "volatility_trail":c.volatility_trail,"protect_net_point":c.protect_net_point,
        "adverse_points":Decimal(str(old["adverse_points"]))+c.additional_slippage,
        "round_trip_cost_inr":Decimal(str(old["round_trip_cost_inr"]))+c.additional_cost_inr,
        "entry_delay_ms":old["entry_delay_ms"]+c.additional_entry_delay_ms,
        "exit_delay_ms":old["exit_delay_ms"]+c.additional_exit_delay_ms}
    if any(getattr(settings,k)!=v for k,v in expected.items()):
        raise ValueError("forward execution differs from tested candidate")
    if (settings.ranking_window_ms is not None)!=c.require_top_rank:
        raise ValueError("forward ranking differs from tested candidate")
    b = plan.budget
    if Decimal(str(source["capital_inr"])) != b.capital:
        raise ValueError("source static capital differs from tested portfolio budget")
    if (risk.capital,risk.daily_loss_limit,risk.max_trades,risk.max_positions)!=(
            b.capital,b.daily_loss_limit,b.max_trades,b.max_positions):
        raise ValueError("forward portfolio budget differs from tested candidate")


def load_gate(journal,owner,account,config,settings,risk):
    raw = config.get("research_probability")
    if "paper_probability_model" in config:
        raise ValueError("operator cannot supply computed probability evidence")
    if raw is None:
        return None
    if not isinstance(raw,dict) or set(raw)!={"plan","runs","expires"}:
        raise ValueError("invalid forward paper model declaration")
    plan = parse_plan(raw["plan"])
    runs = raw["runs"]
    if (not isinstance(runs,list) or not 1<=len(runs)<=30
            or any(not isinstance(r,str) or not r for r in runs) or len(set(runs))!=len(runs)):
        raise ValueError("invalid source run identities")
    expires = date.fromisoformat(raw["expires"])
    if not plan.sessions[-1]<settings.session_date<=expires or (expires-plan.sessions[-1]).days>30:
        raise ValueError("forward model dates invalid or expired")
    if config.get("research_validation_digest") is not None:
        raise ValueError("forward run cannot be part of frozen source validation")
    if not isinstance(config.get("research_experiment_id"),str) or not config["research_experiment_id"].strip():
        raise ValueError("forward experiment identity required")
    # All source runs are checked by evaluate_runs; verify compatible capture
    # settings and a different experiment identity before expensive replay.
    for run in runs:
        with closing(journal.connect()) as db:
            if journal.authorize(db,run,owner,account)!="CLOSED":
                raise ValueError("normally closed source required")
            source = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
        if (source.get("research_probability") is not None
                or source.get("paper_probability_model") is not None
                or source.get("research_experiment_id")==config["research_experiment_id"]):
            raise ValueError("forward paper requires separate ungated source experiment")
        check_forward_policy(source,config,plan,settings,risk)
    def evidence_digest():
        # Re-read terminal evidence before and after evaluation. This is a
        # consistency fingerprint, not an externally signed attestation.
        rows = []
        for run in sorted(runs):
            snapshot = journal.inspect_abandonment(run,owner,account)
            if snapshot["state"]!="CLOSED":
                raise ValueError("source no longer normally closed")
            with closing(journal.connect()) as db:
                if db.execute("SELECT 1 FROM paper_abandonments WHERE run=?",(run,)).fetchone():
                    raise ValueError("source paper experiment abandoned")
            rows.append([run,snapshot["digest"]])
        return sha256(json.dumps(rows,separators=(",",":")).encode()).hexdigest()
    before = evidence_digest()
    report = evaluate_runs(journal,runs,owner,account,plan)
    if evidence_digest()!=before:
        raise ValueError("source evidence changed during model evaluation")
    if (report.get("status")!="DESCRIPTIVE_PASS" or report.get("plan_digest")!=plan.digest
            or not report.get("plan_bound_in_run_configuration")
            or not report.get("planned_session_calendar_matched")
            or not report.get("planned_window_coverage_matched")):
        raise ValueError("source experiment has not met descriptive criteria")
    candidate = report["candidate_probability_portfolio"]
    probability,known = candidate["side_probability"],candidate["side_train_known"]
    model = PaperGate(plan.digest,report["experiment_fingerprint"],plan.sessions[-1],expires,
                     plan.specification.probability_floor,plan.specification.min_side_known,
                     Decimal(probability["CE"]),Decimal(probability["PE"]),known["CE"],known["PE"],before)
    if not any(model.decision(side,settings.session_date) is None for side in ("CE","PE")):
        raise ValueError("no supported paper model side")
    # Store derived metadata, never accept a supplied probability or live flag.
    config["paper_probability_model"] = model.report()
    return model
