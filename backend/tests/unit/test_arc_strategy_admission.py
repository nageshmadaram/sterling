"""Regression fixtures for strategy entry admission; no broker writes."""
import pytest
from app.services.kite_engine.sizing import fill_envelope_refusal
from app.services.gamma_move_runner import gamma_entry_book_refusal


@pytest.mark.parametrize("direction,price,stop,qty,capital,pct,expected", [
    ("long", 100, 90, 20, 10000, 2, ""),
    ("long", 101, 90, 20, 10000, 2, "exceeds_risk_budget"),
    ("short", 100, 110, 20, 10000, 2, ""),
    ("short", 99, 110, 20, 10000, 2, "exceeds_risk_budget"),
    ("long", 100, 110, 20, 10000, 2, "invalid_stop_direction"),
    ("short", 100, 90, 20, 10000, 2, "invalid_stop_direction"),
    ("long", float("nan"), 90, 20, 10000, 2, "invalid_risk_evidence"),
    ("long", 100, 90, 20, 0, 2, "invalid_risk_evidence"),
    ("long", 100, 90, 20, 10000, float("inf"), "invalid_risk_evidence"),
    ("long", 100, 90, 20.5, 10000, 2, "invalid_risk_evidence"),
])
def test_fill_envelope(direction, price, stop, qty, capital, pct, expected):
    assert fill_envelope_refusal(price, stop, qty, capital, pct,
                                 direction=direction) == expected


@pytest.mark.parametrize("overrides,expected", [
    ({}, ""),
    ({"ask_qty": 9}, "gamma_entry_depth_unavailable"),
    ({"bid": 101}, "gamma_entry_depth_unavailable"),
    ({"bid": 90}, "gamma_entry_spread_exceeded"),
    ({"ask": 101}, "gamma_entry_ask_above_limit"),
    ({"capital": 900}, "gamma_entry_capital_insufficient"),
    ({"stop": 70}, "exceeds_risk_budget"),
    ({"stop": 101}, "invalid_stop_direction"),
    ({"ask": float("nan")}, "gamma_entry_evidence_invalid"),
])
def test_gamma_entry_book(overrides, expected):
    inputs = dict(bid=99, ask=100, ask_qty=10, quantity=10, limit=100,
                  stop=80, capital=10000, risk_pct=2, max_spread_pct=5)
    inputs.update(overrides)
    assert gamma_entry_book_refusal(**inputs) == expected
