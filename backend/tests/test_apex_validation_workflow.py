from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.policy_comparison import Scenario
from app.engines.apex.portfolio_replay import Budget
from app.engines.apex.validation_workflow import Plan, evaluate, evaluate_runs, parse_plan
from tests.test_apex_research_gate import cohort


def fixture():
    paths,sides,base,spec = cohort()
    paths = [replace(p,signal_ms=100,quotes=tuple(replace(q,time_ms=q.time_ms+100)
                for q in p.quotes)) if sides[p.identity]=="CE" else p for p in paths]
    candidate = Scenario("runner",False,D("1"))
    stress = replace(candidate,name="stress",additional_cost_inr=D("10"),additional_exit_delay_ms=1)
    days = tuple(date(2026,11,d) for d in range(1,6))
    plan = Plan(spec,Budget(D("50000"),D("50000"),10),base,candidate,stress,days)
    underlying = {p.identity:f"STOCK{p.token}" for p in paths}
    return paths,sides,underlying,days,plan


def test_plan_binds_stress_and_threshold():
    *_,p = fixture()
    assert p.digest == replace(p).digest
    assert p.digest != replace(p,specification=replace(p.specification,probability_floor=D(".8"))).digest
    with pytest.raises(ValueError,match="increase modeled latency"):
        replace(p,stress=replace(p.stress,additional_exit_delay_ms=0))
    with pytest.raises(ValueError,match="preserve candidate"):
        replace(p,stress=replace(p.stress,trail_distance=D("2")))


def test_workflow_preserves_sessions_and_never_promotes():
    paths,sides,underlying,days,p = fixture()
    r = evaluate(paths,sides,underlying,days,p)
    assert r["holdout_sessions"] == ["2026-11-03","2026-11-04","2026-11-05"]
    assert r["immediate_target_portfolio"]["sessions"] == 3
    assert r["stress_probability_portfolio"]["gated"]["sessions"] == 3
    assert not r["live_eligible"] and not r["portfolio_validated"]
    assert r["status"] == "CRITERIA_NOT_MET"


def test_missing_plan_binding_is_blocked(monkeypatch):
    import app.engines.apex.validation_workflow as workflow
    *_,p = fixture()
    def loader(*a,**k):
        assert k["plan_digest"] == p.digest
        raise ValueError("validation plan not bound to every run")
    monkeypatch.setattr(workflow,"load_cohort",loader)
    r = evaluate_runs(NS(),["run"],"u","a",p)
    assert r["status"] == "EVIDENCE_BLOCKED"
    assert not r["live_eligible"]


def test_plan_json_roundtrip():
    import json
    from dataclasses import asdict
    *_,p = fixture()
    raw = json.loads(json.dumps(asdict(p),default=str))
    assert parse_plan(raw).digest == p.digest


def test_calendar_is_bound_and_cannot_omit_zero_opportunity_day():
    paths,sides,underlying,days,p = fixture()
    assert replace(p,sessions=days[:-1]).digest != p.digest
    with pytest.raises(ValueError,match="frozen calendar"):
        evaluate(paths,sides,underlying,days[:-1],p)
    with pytest.raises(ValueError,match="chronological dates"):
        replace(p,sessions=tuple(reversed(days)))
    with pytest.raises(ValueError,match="chronological dates"):
        replace(p,sessions=days+(days[-1],))


def test_frozen_window_changes_digest_and_roundtrips():
    import json
    from dataclasses import asdict
    from app.engines.apex.capture_window import Window
    *_,p = fixture()
    with_window = replace(p,capture_window=Window("09:20","09:30",10000,"09:29"))
    assert with_window.digest != p.digest
    assert parse_plan(json.loads(json.dumps(asdict(with_window),default=str))).digest == with_window.digest
