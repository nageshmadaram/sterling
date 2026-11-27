"""One bounded, offline Apex validation workflow. No order or promotion calls.

The plan digest binds comparison choices to captured configuration. It is
not trusted timestamping, code attestation, or proof of complete market data.
"""
from dataclasses import asdict, dataclass, replace
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json

from .adaptive_trail import parse_trail
from .policy_comparison import Scenario, compare
from .portfolio_replay import Budget, simulate
from .probability_portfolio import evaluate as probability_evaluate, load_cohort
from .research_gate import Specification
from .capture_window import Window, parse_window


def _canonical(value):
    if isinstance(value, (Decimal,date)):
        return str(value)
    raise TypeError("unsupported validation value")


@dataclass(frozen=True)
class Plan:
    specification: Specification
    budget: Budget
    baseline: Scenario
    candidate: Scenario
    stress: Scenario
    sessions: tuple[date, ...]
    capture_window: Window | None = None

    def __post_init__(self):
        if self.capture_window is not None and not isinstance(self.capture_window,Window):
            raise ValueError("invalid frozen capture window")
        if not isinstance(self.specification,Specification) or not isinstance(self.budget,Budget):
            raise ValueError("invalid validation plan")
        if (type(self.sessions) is not tuple or not 1 <= len(self.sessions) <= 30
                or any(type(d) is not date for d in self.sessions)
                or tuple(sorted(set(self.sessions))) != self.sessions):
            raise ValueError("planned sessions must be distinct chronological dates")
        train = sum(d < self.specification.test_start for d in self.sessions)
        test = len(self.sessions)-train
        if train < self.specification.min_train_sessions or test < self.specification.min_test_sessions:
            raise ValueError("insufficient planned training or holdout sessions")
        if any(not isinstance(s,Scenario) for s in (self.baseline,self.candidate,self.stress)):
            raise ValueError("invalid validation scenario")
        if len({s.name for s in (self.baseline,self.candidate,self.stress)}) != 3:
            raise ValueError("distinct validation scenarios required")
        if self.baseline.require_top_rank or not self.baseline.immediate_target:
            raise ValueError("baseline must be ungated immediate target")
        if any(getattr(self.baseline,k) != 0 for k in (
                "additional_slippage","additional_cost_inr","additional_entry_delay_ms","additional_exit_delay_ms")):
            raise ValueError("baseline must use original execution assumptions")
        fields = ("additional_slippage","additional_cost_inr",
                  "additional_entry_delay_ms","additional_exit_delay_ms")
        if any(getattr(self.stress,k)<getattr(self.candidate,k) for k in fields):
            raise ValueError("stress cannot reduce execution friction")
        if not (self.stress.additional_slippage>self.candidate.additional_slippage
                or self.stress.additional_cost_inr>self.candidate.additional_cost_inr):
            raise ValueError("stress must increase modeled cost or slippage")
        if not (self.stress.additional_entry_delay_ms>self.candidate.additional_entry_delay_ms
                or self.stress.additional_exit_delay_ms>self.candidate.additional_exit_delay_ms):
            raise ValueError("stress must increase modeled latency")
        if replace(self.stress,name=self.candidate.name,**{
                k:getattr(self.candidate,k) for k in fields}) != self.candidate:
            raise ValueError("stress must preserve candidate decision policy")

    @property
    def digest(self):
        body = json.dumps({"schema":"apex-validation-v1","plan":asdict(self)},
                          default=_canonical,sort_keys=True,separators=(",",":"),allow_nan=False)
        return "apex-validation-v1:"+sha256(body.encode()).hexdigest()


def parse_plan(raw):
    required = {"specification","budget","baseline","candidate","stress","sessions"}
    if not isinstance(raw,dict) or not required<=set(raw)<=required|{"capture_window"}:
        raise ValueError("invalid validation plan fields")
    spec = dict(raw["specification"])
    spec["test_start"] = date.fromisoformat(spec["test_start"])
    spec["probability_floor"] = Decimal(str(spec["probability_floor"]))
    budget = dict(raw["budget"])
    for k in ("capital","daily_loss_limit"):
        budget[k] = Decimal(str(budget[k]))
    def scenario(raw):
        row = dict(raw)
        for k in ("trail_distance","additional_slippage","additional_cost_inr"):
            if k in row:
                row[k] = Decimal(str(row[k]))
        row["volatility_trail"] = parse_trail(row.get("volatility_trail"))
        return Scenario(**row)
    if not isinstance(raw["sessions"],list):
        raise ValueError("planned sessions must be a JSON array")
    sessions = tuple(date.fromisoformat(d) for d in raw["sessions"])
    return Plan(Specification(**spec),Budget(**budget),*(scenario(raw[k]) for k in
                ("baseline","candidate","stress")),sessions=sessions,
                capture_window=parse_window(raw.get("capture_window")))


def evaluate(paths,sides,underlyings,days,plan):
    """Run fixed policies on the same holdout, retaining no-signal sessions."""
    paths,days = tuple(paths),tuple(days)
    if not isinstance(plan,Plan) or not days or len(set(days))!=len(days):
        raise ValueError("invalid declared validation cohort")
    if any(type(d) is not date for d in days) or not {p.session for p in paths}.issubset(days):
        raise ValueError("invalid session coverage")
    if tuple(sorted(days)) != plan.sessions:
        raise ValueError("observed sessions differ from frozen calendar")
    spec = plan.specification
    holdout_days = sorted(d for d in days if d>=spec.test_start)
    test = [p for p in paths if p.session>=spec.test_start]
    underlying = {p.identity:underlyings[p.identity] for p in test}
    scenarios = (plan.baseline,plan.candidate,plan.stress)
    per_signal = compare(paths,scenarios,first_test_day=spec.test_start,
                         min_test_sessions=spec.min_test_sessions)
    baseline = simulate(test,underlying,plan.baseline,plan.budget,sessions=holdout_days)
    probability = probability_evaluate(paths,sides,underlyings,plan.candidate,
                                       plan.budget,spec,sessions=holdout_days)
    stress = probability_evaluate(paths,sides,underlyings,plan.stress,
                                  plan.budget,spec,sessions=holdout_days)
    failures = []
    for prefix,report in (("CANDIDATE",probability),("STRESS",stress)):
        failures.extend(prefix+":"+reason for reason in report["failures"])
        gated = report["gated"]
        if baseline["complete_net_inr"] is None or gated["complete_net_inr"] is None:
            failures.append(prefix+":INCOMPLETE_BASELINE_COMPARISON")
        else:
            if Decimal(gated["complete_net_inr"])<=Decimal(baseline["complete_net_inr"]):
                failures.append(prefix+":NO_IMPROVEMENT_OVER_IMMEDIATE_TARGET")
            if Decimal(gated["realized_drawdown_inr"])>Decimal(baseline["realized_drawdown_inr"]):
                failures.append(prefix+":HIGHER_DRAWDOWN_THAN_IMMEDIATE_TARGET")
    return {"plan_digest":plan.digest,"holdout_sessions":[d.isoformat() for d in holdout_days],
            "per_signal":per_signal,"immediate_target_portfolio":baseline,
            "candidate_probability_portfolio":probability,"stress_probability_portfolio":stress,
            "failures":failures,"status":"CRITERIA_NOT_MET" if failures else "DESCRIPTIVE_PASS",
            "complete_exchange_coverage":False,"calibrated":False,
            "portfolio_validated":False,"live_eligible":False}


def evaluate_runs(journal,runs,owner,account,plan):
    """Fail closed if capture or frozen-plan evidence is missing.

    ValueError denotes an unusable input/evidence set, not a losing strategy.
    Unexpected implementation errors are deliberately not swallowed.
    """
    if not isinstance(plan,Plan):
        raise ValueError("invalid validation plan")
    try:
        paths,sides,underlying,days,coverage,experiment = load_cohort(
            journal,runs,owner,account,plan_digest=plan.digest,capture_window=plan.capture_window)
        report = evaluate(paths,sides,underlying,days,plan)
    except ValueError:
        # Avoid exposing account/run existence or raw configuration in reports.
        return {"status":"EVIDENCE_BLOCKED","plan_digest":plan.digest,
                "failures":["INVALID_OR_INSUFFICIENT_SCOPED_EVIDENCE"],
                "calibrated":False,"portfolio_validated":False,"live_eligible":False}
    report["experiment_fingerprint"] = experiment[1]
    report["capture_coverage"] = coverage
    report["plan_bound_in_run_configuration"] = True
    report["planned_session_calendar_matched"] = True
    report["planned_window_coverage_matched"] = True
    return report
