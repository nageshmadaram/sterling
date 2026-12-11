from datetime import date
import json

import pytest

from scripts.run_stepup_next_paper import read_universe, run

DAY = "2026-12-10"


def universe(tmp_path, mismatch=False):
    contracts = {}
    for token, side in enumerate(("CE", "PE"), 1):
        key = f"NFO:INFY{side}"
        contracts[key] = {"key": key, "symbol": "INFY", "side": side, "instrument_token": token,
                          "strike": 1000 if not mismatch or side == "CE" else 1010,
                          "lot_size": 50, "expiry": "2026-12-29"}
    path = tmp_path / "universe.json"
    path.write_text(json.dumps({"selected_at": DAY + "T09:15:30+05:30", "contracts": contracts}))
    return path


def test_reject_unpaired_strike(tmp_path):
    with pytest.raises(ValueError, match="unpaired"):
        read_universe(universe(tmp_path, mismatch=True), date.fromisoformat(DAY))


def test_kite_only_empty_evidence_is_not_profit(tmp_path):
    u = universe(tmp_path)
    tape = tmp_path / "tape.jsonl"
    tape.write_text("")
    kite = tmp_path / "kite.jsonl"
    # Deliberately invalid PHP source: must not be parsed or used.
    kite.write_text(json.dumps({"source": "not a reference row", "kite": {
        "request_started": DAY + "T09:16:00+05:30",
        "response_received": DAY + "T09:16:01+05:30", "options": {}}}) + "\n")
    out = tmp_path / "result"
    report = run(DAY, kite, u, tape, out, 20000, 25)
    assert report["observed_symbols"] == 0
    assert report["promotion_eligible"] is False
    assert all(p["complete_net_pnl"] is None for p in report["policies"].values())
    assert (out / "manifest.json").exists()
    assert (out / "events.jsonl").exists()
    assert (out / "report.json").exists()
    with pytest.raises(FileExistsError):
        run(DAY, kite, u, tape, out, 20000, 25)


def test_runner_blocks_when_output_storage_reserve_unavailable(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import scripts.run_stepup_next_paper as runner
    u=universe(tmp_path)
    tape=tmp_path/"tape.jsonl"
    tape.write_text("")
    kite=tmp_path/"kite.jsonl"
    kite.write_text("")
    monkeypatch.setattr(runner.shutil,"disk_usage",lambda path: SimpleNamespace(free=1))
    out=tmp_path/"result"
    with pytest.raises(ValueError,match="storage reserve exhausted"):
        run(DAY,kite,u,tape,out,20000,25,minimum_free_bytes=2)
    assert not (out/"report.json").exists()
