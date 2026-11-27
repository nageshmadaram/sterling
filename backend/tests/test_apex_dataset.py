from datetime import date
import pytest

from app.engines.apex.dataset import assemble
from app.engines.apex.journal import Journal
from app.engines.apex.labels import Outcome

DAY = date(2026,11,27)

def signal(seq=1):
    return {"kind":"PAPER_SIGNAL","token":12,"signal_sequence":seq,
            "feature_snapshot":{"version":1,"session":DAY.isoformat(),
                "epoch":1,"receipt_ms":123,"option_type":"CE","underlying":"ABC",
                "lot_size":1000,"option_bid_change":"0.2","underlying_return":"0.001",
                "option_velocity":"0.3","acceleration":"0.1","volume_delta":10,"spread":"0.05"}}

def result(seq=1):
    return {"kind":"PAPER_RESULT","token":12,"signal_sequence":seq,
            "status":"NO_FILL","target_observation":{"version":1,"outcome":"TARGET_OBSERVED"}}

def test_observation_is_not_fill_and_missing_outcomes_are_censored():
    a,b = assemble("run",DAY,[signal(),result(),signal(2)])
    assert a.trial.outcome is Outcome.TARGET and a.paper_status == "NO_FILL"
    assert b.trial.outcome is Outcome.CENSORED and b.paper_status == "UNRESOLVED"
    assert a.trial.trial_id != b.trial.trial_id

def test_duplicate_or_orphan_or_legacy_data_rejected():
    for events in ([signal(),signal()],[result()],[{"kind":"PAPER_SIGNAL","token":12,"signal_sequence":1}]):
        with pytest.raises(ValueError):
            assemble("run",DAY,events)

def test_dataset_is_scoped_to_experiment_and_terminal_runs(tmp_path):
    j = Journal(tmp_path/"research.db")
    cfg = {"settings":{"session_date":DAY.isoformat()},"research_experiment_id":"exp-v1"}
    a = j.create_run("u","a",cfg)
    b = j.create_run("other","a",cfg)
    for run, owner in ((a,"u"),(b,"other")):
        j.event(run,owner,"a","1",signal())
    assert j.calibration_dataset("u","a","exp-v1") == []
    j.close(a,"u","a","INTERRUPTED")
    j.close(b,"other","a")
    rows = j.calibration_dataset("u","a","exp-v1")
    assert len(rows) == 1 and rows[0].trial.trial_id.startswith(a)
    assert rows[0].trial.outcome is Outcome.CENSORED
    assert j.calibration_dataset("u","a","different") == []
