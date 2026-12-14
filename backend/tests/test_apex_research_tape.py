from datetime import date
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from threading import Event

import pytest

from app.engines.apex.capture import Frame
from app.engines.apex.live_signals import SignalEngine
from app.engines.apex.research_tape import ResearchTape, replay
from app.engines.apex.scanner import Contract, Snapshot
from app.engines.apex.universe import Universe


DAY = date(2026, 11, 30)
CONTRACT = Contract(123, "TEST26DEC100CE", "TEST", "NFO", "NFO-OPT", "CE",
                    date(2026, 12, 29), D("100"), D(".05"), 1000)


def universe():
    return Universe((CONTRACT,), {"TEST": 456}, 1, 1)


def events():
    yield {"kind": "sync", "connected": True, "epoch": 2}
    for i in range(3):
        t = 1000000 + i * 1000
        spot = {"instrument_token":456, "mode":"full", "tradable":True,
                "exchange_timestamp":t//1000, "last_price":100+i*.05,
                "unrelated":"must-not-be-recorded"}
        opt = {"instrument_token":123, "mode":"full", "tradable":True,
               "exchange_timestamp":t//1000, "volume_traded":1000+i*100,
               "depth":{"buy":[{"price":str(D("10")+D(".60")*i),"quantity":1000}],
                        "sell":[{"price":str(D("10.05")+D(".60")*i),"quantity":1000}]}}
        for n, tick, clock in ((2*i+1, spot, t), (2*i+2, opt, t+1)):
            yield {"kind":"frame", "frame":Frame(n, clock, Snapshot(tick, clock, 2)),
                   "now_ms":clock, "connected":True, "epoch":2}
    yield {"kind":"clock", "now_ms":1002001}
    yield {"kind":"reset", "reason":"SCANNER_STOPPED"}


def test_record_replay_matches_direct_engine_and_redacts_unrelated_fields(tmp_path):
    rows, progress = {}, {}

    def signal(row):
        sid = sha256(json.dumps(row, sort_keys=True, separators=(",", ":"),
                                allow_nan=False).encode()).hexdigest()
        rows[sid] = {**row, "signal_id":sid}
        return sid

    def update(sid, row):
        progress[sid] = {"signal_id":sid, **row}

    engine = SignalEngine(universe(), DAY, on_signal=signal, on_progress=update,
                          min_lot=1)
    tape = ResearchTape(tmp_path / "test.jsonl.gz", universe(), DAY, 1,
                        min_free_bytes=0)
    records = list(events())
    for event in records:
        kind = event["kind"]
        if kind == "sync":
            engine.sync_stream(event["connected"], event["epoch"])
        elif kind == "frame":
            engine.consume(event["frame"], now_ms=event["now_ms"],
                           connected=event["connected"], epoch=event["epoch"])
        elif kind == "clock":
            engine.advance_clock(event["now_ms"])
        else:
            engine.reset(reason=event["reason"])
    tape.offer(records)
    report = tape.close()
    assert report["finished"] and not report["writer_alive"]
    assert report["offered"] == report["written"] == len(records)
    assert report["dropped"] == 0
    assert tape.path.exists() and not tape.partial.exists()
    assert "must-not-be-recorded" not in gzip.open(tape.path, "rt").read()

    result = replay(tape.path)
    assert len(rows) == 1
    assert result["signals"] == list(rows.values())
    assert result["progress"] == list(progress.values())
    assert result["diagnostics"] == dict(engine.diagnostics)
    assert result["execution"] == "NOT_MODELED"


@pytest.mark.parametrize('recorded,current,allowed',[
    (None,None,False),
    ({'runtime_commit':'a'*40,'app_tree':'b'*40,'python':'3.12'},
     {'runtime_commit':'c'*40,'app_tree':'b'*40,'python':'3.12'},True),
    ({'runtime_commit':'a'*40,'app_tree':'b'*40,'python':'3.12'},
     {'runtime_commit':'a'*40,'app_tree':'c'*40,'python':'3.12'},False),
])
def test_original_source_replay_requires_recorded_compatible_source(tmp_path,monkeypatch,recorded,current,allowed):
    from app.engines.apex import research_tape as module
    monkeypatch.setattr(module,'_SOURCE_IDENTITY',recorded)
    tape=ResearchTape(tmp_path/'source-proof.jsonl.gz',universe(),DAY,1,min_free_bytes=0)
    assert tape.close()['finished']
    monkeypatch.setattr(module,'_SOURCE_IDENTITY',current)
    if allowed:
        result=replay(tape.path,require_original_source=True)
        assert result['source_provenance']['original_policy_source_matches'] is True
        assert result['source_provenance']['original_output_parity_verified'] is False
    else:
        with pytest.raises(ValueError,match='original policy source'):
            replay(tape.path,require_original_source=True)


def test_queue_overflow_never_claims_complete(tmp_path, monkeypatch):
    release = Event()
    original = ResearchTape._write

    def blocked(self):
        release.wait(5)
        original(self)

    monkeypatch.setattr(ResearchTape, "_write", blocked)
    tape = ResearchTape(tmp_path / "overflow.jsonl.gz", universe(), DAY, 1,
                        queue_batches=1, min_free_bytes=0)
    try:
        tape.offer([{"kind":"clock","now_ms":1}])
        tape.offer([{"kind":"clock","now_ms":2}])
        assert tape.report()["dropped"] == 1
    finally:
        release.set()
        report = tape.close()
    assert report["failure"] == "QUEUE_OVERFLOW"
    assert not report["finished"] and not tape.path.exists()
    with pytest.raises(ValueError, match="partial"):
        replay(tape.partial)


def test_abort_rejects_failed_scanner_run(tmp_path):
    tape = ResearchTape(tmp_path / "abort.jsonl.gz", universe(), DAY, 1,
                        min_free_bytes=0)
    tape.offer([{"kind":"clock","now_ms":1}])
    tape.abort("SCANNER_FAILED")
    report = tape.close()
    assert report["failure"] == "SCANNER_FAILED"
    assert not report["finished"] and not tape.path.exists()


def test_missing_footer_rejected(tmp_path):
    tape = ResearchTape(tmp_path / "complete.jsonl.gz", universe(), DAY, 1,
                        min_free_bytes=0)
    tape.offer([{"kind":"clock","now_ms":1}])
    assert tape.close()["finished"]
    bad = tmp_path / "incomplete.jsonl.gz"
    with gzip.open(tape.path, "rt") as source:
        lines = source.readlines()
    with gzip.open(bad, "wt") as target:
        target.writelines(lines[:-1])
    with pytest.raises(ValueError, match="incomplete"):
        replay(bad)


def test_tape_byte_cap_has_distinct_failure_reason(tmp_path):
    tape = ResearchTape(tmp_path/"limited.jsonl.gz",universe(),DAY,1,
                        max_bytes=8192,min_free_bytes=0)
    # Distinct digest strings are not easily compressed. The oversized event
    # is a recorder stress fixture, not a real quote.
    large = "".join(sha256(str(i).encode()).hexdigest() for i in range(300))
    tape.offer([{"kind":"reset","reason":large}])
    report = tape.close()
    assert report["failure"] == "BYTE_CAP_REACHED"
    assert not report["finished"] and not tape.path.exists()
    assert report["compressed_bytes_written"] <= report["max_bytes"]
    assert report["queue_capacity_batches"] == 512


def test_tape_free_space_reserve_has_distinct_failure_reason(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from app.engines.apex import research_tape

    monkeypatch.setattr(research_tape,"disk_usage",lambda path:SimpleNamespace(free=0))
    tape = ResearchTape(tmp_path/"reserve.jsonl.gz",universe(),DAY,1,min_free_bytes=1)
    report = tape.close()
    assert report["failure"] == "FREE_SPACE_RESERVE_REACHED"
    assert not report["finished"]
    assert report["compressed_bytes_written"] == 0
    assert not tape.path.exists()


def test_grouped_writer_preserves_fifo_and_footer(tmp_path,monkeypatch):
    release = Event()
    original = ResearchTape._write

    def blocked(self):
        release.wait(5)
        original(self)

    monkeypatch.setattr(ResearchTape,"_write",blocked)
    tape = ResearchTape(tmp_path/"grouped.jsonl.gz",universe(),DAY,1,min_free_bytes=0)
    try:
        for i in range(200):
            tape.offer([{"kind":"clock","now_ms":i}])
        assert tape.report()["queue_high_water_batches"] == 200
    finally:
        release.set()
        report = tape.close()
    assert report["finished"]
    assert report["unwritten_events"] == 0
    with gzip.open(tape.path,"rt") as source:
        records = [json.loads(line) for line in source]
    assert [r["now_ms"] for r in records[1:-1]] == list(range(200))
    assert records[-1] == {"kind":"footer","events":200,"complete":True}
    assert replay(tape.path)["events"] == 200


def test_configured_quota_is_bounded(monkeypatch):
    from app.engines.apex.research_tape import configured_max_bytes
    monkeypatch.delenv("STERLING_APEX_RESEARCH_TAPE_MAX_MIB",raising=False)
    assert configured_max_bytes() == 256*1024**2
    monkeypatch.setenv("STERLING_APEX_RESEARCH_TAPE_MAX_MIB","1024")
    assert configured_max_bytes() == 1024**3
    for value in ("0","255","2049","nan","-1","1e3",""):
        monkeypatch.setenv("STERLING_APEX_RESEARCH_TAPE_MAX_MIB",value)
        with pytest.raises(ValueError):
            configured_max_bytes()


def test_failed_recorder_exits_without_waiting_for_scanner(tmp_path):
    tape = ResearchTape(tmp_path/"failed.jsonl.gz",universe(),DAY,1,min_free_bytes=0)
    tape.abort("SCANNER_FAILED")
    tape.thread.join(5)
    assert not tape.thread.is_alive()
    assert not tape.path.exists()
    assert tape.report()["queued_batches"] == 0
    tape.offer([{"kind":"clock","now_ms":1}])
    assert tape.report()["dropped"] == 1


def test_recorder_benchmark_reproduces_every_event(tmp_path,monkeypatch):
    from app.engines.apex.recorder_benchmark import benchmark
    monkeypatch.delenv("STERLING_APEX_RESEARCH_TAPE_MAX_MIB",raising=False)
    from app.engines.apex import research_tape
    from types import SimpleNamespace
    monkeypatch.setattr(research_tape,"disk_usage",lambda path:SimpleNamespace(free=4*1024**3))
    tape = ResearchTape(tmp_path/"source.jsonl.gz",universe(),DAY,1,min_free_bytes=0)
    records = list(events())
    tape.offer(records)
    assert tape.close()["finished"]
    target = tmp_path/"copy.jsonl.gz"
    report = benchmark(tape.path,target,5000)
    assert report["events"] == len(records)
    assert report["event_parity"]
    assert report["dropped"] == 0
    assert replay(tape.path) == replay(target)
    with pytest.raises(ValueError,match="new output"):
        benchmark(tape.path,target,5000)
