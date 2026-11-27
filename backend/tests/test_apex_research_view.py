from app.engines.apex.research_view import blocked, scope_key, summarize_report, read_validation


def test_blocked_view_never_exposes_private_data_or_grants_authority():
    r = summarize_report(dict(blocked(),ledger=[{"secret":1}],live_eligible=True))
    assert r["status"]=="EVIDENCE_BLOCKED"
    assert "ledger" not in r and "portfolios" not in r
    assert not r["live_eligible"] and not r["calibrated"]


def test_summary_allowlists_aggregates_and_preserves_unknown_net():
    p = dict(original_signals=4,admissions=2,closed=1,unresolved=1,risk_rejections=1,
             rank_rejections=0,probability_rejections=1,complete_net_inr=None,
             observed_net_inr="100",realized_drawdown_inr="50",sessions=2,zero_opportunity_sessions=1,
             ledger=[{"identity":"private"}])
    r = summarize_report(dict(status="CRITERIA_NOT_MET",failures=["UNKNOWN"],
        immediate_target_portfolio=p,candidate_probability_portfolio={"gated":p},
        stress_probability_portfolio={"gated":p},capture_coverage=[{"session":"2026-11-27",
        "recorded_frames":100,"admitted_frames":99,"private":"x"}]))
    assert [x["label"] for x in r["portfolios"]]==["Baseline","Candidate","Stress"]
    assert r["portfolios"][0]["complete_net_inr"] is None
    assert "ledger" not in r["portfolios"][0] and "private" not in r["capture_coverage"][0]
    assert not r["live_eligible"]


def test_scope_is_account_and_owner_specific():
    assert scope_key("u","a")!=scope_key("u","b")
    assert scope_key("u","a")!=scope_key("v","a")
    assert scope_key("u",None) is None


def test_unconfigured_validation_has_no_results():
    assert read_validation(None,None,"u","a")["status"]=="NOT_CONFIGURED"


def test_invalid_declaration_is_rejected_before_replay_import(tmp_path):
    import json
    p = tmp_path/"plan.json"
    p.write_text(json.dumps({"owner":"other","account":"a","plan":{},"runs":["r"]}))
    assert read_validation(p,"unused","u","a")["status"]=="EVIDENCE_BLOCKED"
    p.write_text(json.dumps({"owner":"u","account":"a","plan":{},"runs":["r","r"]}))
    assert read_validation(p,"unused","u","a")["status"]=="EVIDENCE_BLOCKED"
    p.write_bytes(b" "*262145)
    assert read_validation(p,"unused","u","a")["status"]=="EVIDENCE_BLOCKED"


def test_process_lock_does_not_queue_duplicate_replay():
    from app.engines.apex import research_view as view
    assert view._lock.acquire(blocking=False)
    try:
        assert read_validation("unused","unused","u","a")["status"]=="BUSY"
    finally:
        view._lock.release()


def test_sqlite_read_failure_is_blocked_and_lock_released(monkeypatch,tmp_path):
    import json
    import sqlite3
    from app.engines.apex import research_view as view, validate_cli, validation_workflow
    p = tmp_path/"plan.json"
    p.write_text(json.dumps({"owner":"u","account":"a","plan":{},"runs":["r"]}))
    monkeypatch.setattr(validation_workflow,"parse_plan",lambda raw: object())
    monkeypatch.setattr(validate_cli,"ReadOnlyJournal",lambda path: object())
    def fail(*args):
        raise sqlite3.DatabaseError("private journal error")
    monkeypatch.setattr(validation_workflow,"evaluate_runs",fail)
    result = view.read_validation(p,"unused","u","a")
    assert result==view.blocked()
    assert view._lock.acquire(blocking=False)
    view._lock.release()
