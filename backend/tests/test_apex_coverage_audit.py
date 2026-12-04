from datetime import date
from decimal import Decimal as D
import gzip
import json

import pytest

from app.engines.apex.capture import Frame
from app.engines.apex.coverage_audit import audit
from app.engines.apex.research_tape import ResearchTape
from app.engines.apex.scanner import Contract, Snapshot
from app.engines.apex.universe import Universe


def test_audit_distinguishes_raw_gaps_from_unusable_books(tmp_path):
    day = date(2026,12,4)
    contract = Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
                        date(2026,12,29),D("100"),D(".05"),100)
    universe = Universe((contract,),{"TEST":456},1,1)
    tape = ResearchTape(tmp_path/"audit.jsonl.gz",universe,day,1,min_free_bytes=0)
    events = [{"kind":"sync","connected":True,"epoch":2}]
    # Raw quotes every 3s, but invalid books between two usable books.
    # A later 6s raw gap is distinct from that validation-induced gap.
    for seq,(offset,issue) in enumerate([
        (0,None),(3000,"book"),(6000,None),(12000,None),
        (15000,"receipt"),(18000,"exchange"),(21000,"partial")
    ],start=1):
        t = 1000000+offset
        tick = {"instrument_token":123,"mode":"full","tradable":True,
                "exchange_timestamp":t//1000,"volume_traded":1000,
                "depth":{"buy":[{"price":"20","quantity":100}],
                         "sell":[{"price":"20.05","quantity":100}]}}
        now = t
        if issue == "book":
            tick["depth"]["sell"] = []
        elif issue == "receipt":
            now += 6000
        elif issue == "exchange":
            tick["exchange_timestamp"] -= 6
        elif issue == "partial":
            tick["mode"] = "quote"
        events.append({"kind":"frame","frame":Frame(seq,t,Snapshot(tick,t,2)),
                       "now_ms":now,"connected":True,"epoch":2})
    events.append({"kind":"sync","connected":False,"epoch":2})
    tape.offer(events)
    assert tape.close()["finished"]
    result = audit(tape.path)
    d = result["counts"]
    assert result["contracts_with_valid_books"] == 1
    assert d["raw_option_frames"] == 7
    assert d["valid_full_lot_books"] == 3
    assert d["raw_gap_over_5s"] == 1
    assert d["valid_gap_over_5s"] == 2
    assert d["option_invalid_book_or_metadata"] == 1
    assert d["option_invalid_receipt_age"] == 1
    assert d["option_invalid_exchange_age"] == 1
    assert d["option_not_full_tradable"] == 1
    assert d["stream_boundaries"] == 1
    assert result["recorded_span_ms"] == 21000


def test_audit_refuses_partial_or_missing_footer(tmp_path):
    partial = tmp_path/"audit.jsonl.gz.part"
    partial.touch()
    with pytest.raises(ValueError,match="finalized"):
        audit(partial)
    path = tmp_path/"incomplete.jsonl.gz"
    with gzip.open(path,"wt") as out:
        out.write(json.dumps({"kind":"header","version":1,
                              "date":"2026-12-04","min_lot":1,
                              "universe":{"contracts":[],"stock_tokens":{}}})+"\n")
    with pytest.raises(ValueError,match="incomplete"):
        audit(path)


def test_audit_does_not_count_gaps_across_epoch_change(tmp_path):
    day = date(2026,12,4)
    contract = Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
                        date(2026,12,29),D("100"),D(".05"),100)
    tape = ResearchTape(tmp_path/"epoch.jsonl.gz",
                        Universe((contract,),{"TEST":456},1,1),day,1,min_free_bytes=0)
    events = []
    for epoch,t in [(2,1000000),(3,1060000)]:
        tick = {"instrument_token":123,"mode":"full","tradable":True,
                "exchange_timestamp":t//1000,"volume_traded":1000,
                "depth":{"buy":[{"price":"20","quantity":100}],
                         "sell":[{"price":"20.05","quantity":100}]}}
        events.append({"kind":"sync","connected":True,"epoch":epoch})
        events.append({"kind":"frame","frame":Frame(1,t,Snapshot(tick,t,epoch)),
                       "now_ms":t,"connected":True,"epoch":epoch})
    tape.offer(events)
    assert tape.close()["finished"]
    d = audit(tape.path)["counts"]
    assert d["stream_boundaries"] == 1
    assert d["valid_full_lot_books"] == 2
    assert d.get("raw_gap_over_5s",0) == 0
    assert d.get("valid_gap_over_5s",0) == 0
