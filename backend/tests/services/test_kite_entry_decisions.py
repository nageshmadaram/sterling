"""Audit UI-ST-03-1: each SuperTrend signal carries why automatic entry did or did not take it."""
from __future__ import annotations

import asyncio

import pytest

from app.engines.sterling_kite_engine.schemas import AlignmentChip, EngineSignalRow, OptionLeg
from app.services.kite_engine import entry_decisions, state

UID = "decisions-test-user"
TS = 1_794_000_000_000


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    entry_decisions.clear()
    recorded = []
    from app.services import trade_journal as tj

    monkeypatch.setattr(tj, "record_skip", lambda **kw: recorded.append(kw) or True)
    yield recorded
    entry_decisions.clear()


def _row(underlying="NIFTY", ts=TS, direction="long", **over):
    leg = OptionLeg(moneyness="ATM", option_type="CE", option_symbol=f"{underlying}26NOV25000CE",
                    strike=25000, expiry="2026-11-27", signal_timestamp_ms=ts)
    base = dict(underlying=underlying, token=1, exchange="NFO", regime="BULL",
                alignment=AlignmentChip(fast=1, mid=1, slow=1), direction=direction,
                option_type="CE", legs=[leg], spot=25000.0, stop_loss=24800.0, score=80,
                timestamp_ms=ts, is_fresh=True)
    base.update(over)
    return EngineSignalRow(**{k: v for k, v in base.items() if k in EngineSignalRow.model_fields})


def _decide(row, *logs, raises=None):
    with entry_decisions.scope(UID, row):
        for kind, msg in logs:
            state.log(UID, kind, msg)
        if raises:
            raise raises


def _annotated(row, armed=True):
    return entry_decisions.annotate(UID, [row], auto_armed=armed)[0].entry_decision


def test_breaker_refusal_is_attached_to_the_row_with_a_code():
    row = _row()
    _decide(row, ("order_blocked", "NIFTY: circuit breaker [HALT] on equity ₹90000 — new entries halted"))
    d = _annotated(row)
    assert d.outcome == "blocked"
    assert d.code != "blocked"                     # classified, not the generic bucket
    assert "circuit breaker" in d.detail
    assert d.reason


def test_daily_loss_refusal_is_classified():
    row = _row()
    _decide(row, ("order_blocked",
                  "NIFTY: daily loss ₹1600 (realized+unrealized) ≥ ₹1500 — new entries halted for today"))
    d = _annotated(row)
    assert d.outcome == "blocked" and "daily" in d.code


def test_first_refusal_wins_over_later_lines():
    row = _row()
    _decide(row, ("order_blocked", "unreconciled_exit_or_pnl"), ("order_blocked", "something later"))
    assert _annotated(row).detail == "unreconciled_exit_or_pnl"


def test_an_entry_is_reported_as_entered():
    row = _row()
    _decide(row, ("order_placed", "BUY 75 (1 lot) NIFTY26NOV25000CE @ market (#1)"))
    d = _annotated(row)
    assert d.outcome == "entered" and d.code == "entered"


def test_a_silent_return_is_not_taken_and_journaled(_clean):
    row = _row()
    _decide(row)
    d = _annotated(row)
    assert d.outcome == "not_taken" and d.code == "not_taken"
    assert _clean and _clean[-1]["code"] == "not_taken" and _clean[-1]["strategy"] == "supertrend"


def test_an_exception_is_reported_as_failed_and_re_raised():
    row = _row()
    with pytest.raises(RuntimeError):
        _decide(row, raises=RuntimeError("boom"))
    assert _annotated(row).outcome == "failed"


def test_a_decision_from_an_older_bar_is_not_shown_on_a_newer_signal():
    _decide(_row(ts=TS), ("order_blocked", "unreconciled_exit_or_pnl"))
    newer = _row(ts=TS + 3_600_000)
    assert _annotated(newer) is None


def test_auto_off_is_explained_on_fresh_rows_only():
    assert _annotated(_row(), armed=False).code == "auto_off"
    assert _annotated(_row(is_fresh=False), armed=False) is None
    assert _annotated(_row(), armed=True) is None


def test_annotate_never_mutates_input_and_skips_view_only_rows():
    row = _row()
    _decide(row, ("order_blocked", "unreconciled_exit_or_pnl"))
    out = entry_decisions.annotate(UID, [row], auto_armed=True)
    assert row.entry_decision is None and out[0].entry_decision is not None
    view = _row(view_only=True)
    assert entry_decisions.annotate(UID, [view], auto_armed=False)[0].entry_decision is None


def test_logs_outside_a_scope_or_for_another_user_are_ignored():
    row = _row()
    state.log(UID, "order_blocked", "outside any scope")
    with entry_decisions.scope(UID, row):
        state.log("someone-else", "order_blocked", "other user")
    assert _annotated(row).outcome == "not_taken"


def test_place_cb_wraps_every_decision_in_a_scope(monkeypatch):
    """The real ``_make_place_cb`` wrapper records a decision for the row it was given."""
    from app.services.kite_engine import service

    row = _row(underlying="BANKNIFTY")

    class _Cfg:
        horizon_mode = "intraday"            # differs from the row: ``_cb`` refuses at its first gate
        signal_timeframe_minutes = 60

    monkeypatch.setattr(state, "get_effective_config", lambda uid: _Cfg())
    cb = service._make_place_cb(object(), UID)
    asyncio.run(cb(row, None))
    d = _annotated(row)
    assert d.outcome == "blocked" and "rescan" in d.detail.lower()
