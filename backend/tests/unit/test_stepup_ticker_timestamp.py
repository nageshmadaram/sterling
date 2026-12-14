"""Regression of actual binary ticker decoder -> StepUp ingress; no broker I/O."""
from datetime import datetime
import struct
from types import SimpleNamespace
from collections import deque
import pytest
from app.services import stepup_signals as svc
from app.services.exchanges.kite import ticker, constants as K

DAY = "2026-12-14"
AT = datetime.fromisoformat(DAY + "T09:15:03+05:30")
SEC = int(AT.timestamp())

def packet(token, index):
    p = bytearray(K.PACKET_INDEX_FULL if index else K.PACKET_FULL)
    def put(offset, value):
        struct.pack_into(">I", p, offset, value)
    put(0, token)
    price = int(1000 * K.price_divisor(token))
    put(4, price)
    if index:
        for off in (8, 12, 16, 20): put(off, price)
        put(28, SEC)
    else:
        for off in (28, 32, 36, 40): put(off, price)
        put(44, SEC)
        put(60, SEC)
    return ticker.parse_packet(bytes(p))

@pytest.mark.parametrize("token,sym,index", [(519937,"M&M",False),(256265,"NIFTY",True),(265,"SENSEX",True)])
def test_binary_full_packet_reaches_stepup_tape_and_queue(monkeypatch, token, sym, index):
    tick = packet(token,index)
    assert tick["exchange_timestamp"] == SEC
    assert isinstance(tick["exchange_timestamp"], int)
    writes = []
    runner = SimpleNamespace(session_date=DAY, token_to_sym={token:sym},
        tick_tape=SimpleNamespace(record_tick=lambda **kwargs: writes.append(kwargs)),
        tick_queue=deque(maxlen=100), tick_queue_overflow=False,
        next_book=SimpleNamespace(overflow=False),next_queue=deque(maxlen=100))
    monkeypatch.setattr(svc, "_runners", {("test-user","test-acct"): runner})
    svc.on_ticker_ticks("test-user","test-acct",[tick],unix_ms=SEC*1000+100)
    assert len(writes)==len(runner.tick_queue)==1
    assert writes[0]["source"]=="ticker"
    assert writes[0]["sym"]==sym and writes[0]["ts_s"]==SEC
    assert writes[0]["hms"]=="09:15:03"
    assert writes[0]["received_ms"]==SEC*1000+100
    assert writes[0]["observation_id"]
    assert runner.tick_queue[0][1].session_open==1000

def test_rest_and_ticker_clocks_normalize_identically():
    for val in (SEC,AT,DAY+" 09:15:03",DAY+"T03:45:03+00:00"):
        assert svc._parse_ts(val)==AT
    for bad in (None,"",True,False,0,-1,SEC*1000,2**32,1.5,float("nan"),"not a clock"):
        assert svc._parse_ts(bad) is None

def test_missing_previous_session_and_inconsistent_clocks_rejected():
    for q in ({}, {"exchange_timestamp":SEC-86400},
              {"last_trade_time":SEC+1,"exchange_timestamp":SEC},
              {"exchange_timestamp":SEC*1000}):
        with pytest.raises(ValueError):
            svc._extract_quote_timing(q,DAY,"09:15:03")

def test_integer_settlement_clock_is_still_classified_after_hours():
    close=int(datetime.fromisoformat(DAY+"T16:20:29+05:30").timestamp())
    hms, epoch, note, post=svc._extract_quote_timing({"last_trade_time":SEC,"exchange_timestamp":close},DAY,"16:20:30")
    assert hms=="16:20:29" and epoch==close and post and note
