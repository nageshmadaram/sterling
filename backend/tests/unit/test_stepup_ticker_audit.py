import json
from datetime import datetime
from scripts.audit_stepup_ticker_history import audit

DAY = "2026-12-10"


def test_retained_tick_replay_does_not_claim_actual_live_emission(tmp_path):
    p = tmp_path / (DAY + "_" + "a"*24 + ".jsonl")
    ticks = []
    for i, (clock, px) in enumerate([
        ("09:15:20", 1000.1), ("09:15:25", 1009.1),
        ("09:15:28", 1009.2), ("09:15:31", 1009.3),
    ]):
        epoch = int(datetime.fromisoformat(DAY + "T" + clock + "+05:30").timestamp())
        ticks.append({"kind":"tick", "schema":3, "sym":"INFY", "source":"ticker",
                      "ts_s":epoch, "received_ms":epoch*1000+100,
                      "observation_id":str(i), "hms":clock, "ltp":px, "open":1000.0})
    p.write_text("".join(json.dumps(t)+"\n" for t in ticks))
    result = audit(DAY,p)
    assert result["persisted_signal_count"] == 0
    assert result["replay_only_count"] == 1
    assert result["coverage"]["seeded_symbols"] == 1
    assert result["closed_session_watches"] == 0
    assert result["live_market_validation"] is False
    assert "REPLAY_ONLY_SIGNALS_NOT_LIVE_EMISSION" in result["issues"]
    assert "INCOMPLETE_OPENING_COVERAGE" in result["issues"]
    assert "TICK_ROWS_REJECTED_BY_READER" not in result["issues"]
