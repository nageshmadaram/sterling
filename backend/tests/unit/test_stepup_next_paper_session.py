from datetime import datetime
from types import SimpleNamespace

import pytest

from scripts.stepup_next_paper_session import ConditionalPolicy, NextPaperSession
from scripts.stepup_option_quotes import summarize_option_quote

DAY = "2026-12-10"
CONTRACT = {"key": "NFO:INFYTESTCE", "symbol": "INFY", "side": "CE", "lot_size": 50,
            "instrument_token": 1, "strike": 1000, "expiry": "2026-12-29"}


def dt(t):
    return datetime.fromisoformat(f"{DAY}T{t}+05:30")


def ms(t):
    return int(dt(t).timestamp()*1000)


def quote(t, bid=99.9, ask=100):
    return {CONTRACT["key"]: summarize_option_quote({"instrument_token": 1, "timestamp": dt(t).isoformat(),
        "last_price": ask, "depth": {"buy": [{"price": bid, "quantity": 50}],
                                    "sell": [{"price": ask, "quantity": 50}]}})}


def row(**overrides):
    return {"INFY": {"symbol": "INFY", "direction": "BUY", "transitions": 1,
        "status": "WATCH", "trigger_time": "09:15:20", "data_eligible": True,
        "ltp": 1001, "stop": 995, "target": 1019, "reward_risk": 3, **overrides}}


def candidate():
    events = []
    policy = ConditionalPolicy("standalone_raw_5", 20000, 0, events.append)
    policy.decide(row(), {("INFY", "CE"): CONTRACT}, dt("09:20:01"), options=quote("09:20:00"))
    assert policy.pending
    return policy, events


def test_cancel_if_receipt_invalidated():
    p, events = candidate()
    p.receive(row(), row(transitions=2), quote("09:20:15"), dt("09:20:15"), dt("09:20:16"))
    assert p.position is None and p.pending is None
    assert events[-1]["kind"] == "ENTRY_CANCELLED"


def test_cancel_intervening_state_even_if_restored():
    p, events = candidate()
    p.check_intent(row(data_eligible=False), ms("09:20:05"), "gap")
    p.receive(row(), row(), quote("09:20:15"), dt("09:20:15"), dt("09:20:16"))
    assert p.position is None and events[-1]["reason"] == "gap"


def test_old_option_exchange_time_cannot_fill():
    p, events = candidate()
    p.receive(row(), row(), quote("09:20:00"), dt("09:20:04"), dt("09:20:05"))
    assert p.position is None
    assert events[-1]["reason"] == "no_new_executable_depth"


def test_paper_lifecycle_and_later_exit_evidence():
    p, events = candidate()
    p.receive(row(), row(), quote("09:20:15"), dt("09:20:15"), dt("09:20:16"))
    assert p.position is not None and events[-1]["kind"] == "PAPER_OPEN"
    p.request_exit("test_stop", ms("09:20:17"))
    p.receive(row(), row(), quote("09:20:16"), dt("09:20:20"), dt("09:20:21"))
    assert p.position is not None
    p.receive(row(), row(), quote("09:20:30", 99, 100), dt("09:20:30"), dt("09:20:31"))
    assert p.position is None and events[-1]["kind"] == "PAPER_CLOSED"
    assert p.trades[0]["net"] < 0


def test_session_rejects_overlapping_and_noncausal_frames():
    session = NextPaperSession(DAY, {("INFY", "CE"): CONTRACT}, 20000, 10, lambda event: None)
    session.begin_request(dt("09:20:00"))
    with pytest.raises(ValueError):
        session.begin_request(dt("09:20:01"))
    with pytest.raises(ValueError):
        session.end_request(dt("09:19:59"), {})
    session.end_request(dt("09:20:01"), {})
    assert session.finish()["promotion_eligible"] is False
    with pytest.raises(ValueError):
        session.begin_request(dt("09:20:02"))
