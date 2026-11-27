from copy import deepcopy

import pytest

from app.engines.apex.experiment import experiment_key, fingerprint, require_same
from app.engines.apex.journal import Journal


def cfg(day="2026-11-27"):
    return {"research_experiment_id":"test-v1",
            "settings":{"session_date":day,"trail_distance":"1","rules":{"min_velocity":"2"}},
            "capital_inr":"50000","discovery":{"source":"kite","max_dte":35},
            "contracts":[{"token":1}],"stock_tokens":{"ABC":2}}


def test_dynamic_selection_changes_do_not_change_recipe():
    a,b = cfg(),cfg("2026-11-30")
    b["contracts"] = [{"token":3}]
    b["stock_tokens"] = {"XYZ":4}
    b["discovery_evidence"] = {"selected_contracts":1}
    assert fingerprint(a) == fingerprint(b)
    b["discovery"]["max_dte"] = 30
    with pytest.raises(ValueError,match="incompatible"):
        require_same(experiment_key(a), b)


def test_rules_budget_and_manual_universe_are_bound():
    a = cfg()
    for key,value in (("capital_inr","51000"),("settings",{"session_date":"2026-11-27","trail_distance":"2"})):
        b = deepcopy(a)
        b[key] = value
        assert fingerprint(a) != fingerprint(b)
    a.pop("discovery")
    b = deepcopy(a)
    b["contracts"] = [{"token":4}]
    assert fingerprint(a) != fingerprint(b)


def test_journal_records_fingerprint_and_rejects_config_drift(tmp_path):
    j = Journal(tmp_path/"apex.db")
    first = j.create_run("u","a",cfg())
    report = j.report(first,"u","a")
    assert report["provenance"]["recorded_at_creation"]
    assert report["provenance"]["fingerprint"] == fingerprint(cfg())
    assert report["capture_coverage"]["internal_sequence_gaps"] == 0
    j.close(first,"u","a")
    b = cfg("2026-11-30")
    b["settings"]["trail_distance"] = "2"
    with pytest.raises(ValueError,match="incompatible"):
        j.create_run("u","a",b)
    b["research_experiment_id"] = "test-v2"
    assert j.create_run("u","a",b)


def test_wrong_recorded_fingerprint_rejected():
    a = cfg()
    a["research_fingerprint"] = "wrong"
    with pytest.raises(ValueError,match="fingerprint mismatch"):
        experiment_key(a)
