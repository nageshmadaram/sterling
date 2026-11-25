"""The lot cap measures an order against the broker's lot size, never the caller's.

A sizing bug that sends 150 with payload lot_size=150 used to read as one lot and slip
under a one-lot cap. The broker instrument dump is authoritative; the payload is used
only when the broker offers no lookup at all, and a disagreement refuses.
"""
from types import SimpleNamespace

import pytest

from app.services import db, live_minimum_gate as gate

SYMBOL = "NIFTY26OCT25000CE"


def _request(quantity, payload=None):
    return SimpleNamespace(
        uid="u1", account_id="acc1", strategy_id="sterling-kite", generation_id="g",
        signal_id="s", exchange="NFO", symbol=SYMBOL, side="BUY", quantity=quantity,
        price=100.0, payload=payload or {})


class _Lookup:
    def __init__(self, size=75, error=None):
        self.size, self.error = size, error

    async def instrument_lot_sizes(self, keys):
        if self.error:
            raise self.error
        return {k: self.size for k in keys} if self.size else {}


@pytest.mark.asyncio
async def test_the_broker_lot_size_wins_over_the_callers_payload():
    assert await gate._lot_size(_request(150, {"lot_size": 150}), [], _Lookup(75)) is None
    assert await gate._lot_size(_request(75, {"lot_size": 1}), [], _Lookup(75)) is None
    assert await gate._lot_size(_request(75, {"lot_size": 75}), [], _Lookup(75)) == 75
    assert await gate._lot_size(_request(150), [], _Lookup(75)) == 75


@pytest.mark.asyncio
async def test_a_broker_lookup_that_fails_or_knows_nothing_does_not_fall_back_to_the_payload():
    assert await gate._lot_size(
        _request(150, {"lot_size": 150}), [], _Lookup(error=RuntimeError("dump not loaded"))) is None
    assert await gate._lot_size(_request(150, {"lot_size": 150}), [], _Lookup(size=0)) is None


@pytest.mark.asyncio
async def test_the_payload_is_used_only_when_the_broker_offers_no_lookup():
    assert await gate._lot_size(_request(75, {"lot_size": 75}), [], object()) == 75
    assert await gate._lot_size(_request(75), [], object()) is None


@pytest.mark.asyncio
async def test_the_ledger_lot_size_must_agree_with_the_payload():
    held = [{"symbol": SYMBOL, "exchange": "NFO", "lot_size": 75, "reconciliation_required": 0}]
    assert await gate._lot_size(_request(75, {"lot_size": 75}), held, object()) == 75
    assert await gate._lot_size(_request(150, {"lot_size": 150}), held, object()) is None
    assert await gate._lot_size(_request(150), held, _Lookup(50)) is None


@pytest.mark.asyncio
async def test_two_real_lots_are_refused_under_a_one_lot_cap_even_with_a_matching_payload(
        tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "lot.db"))
    monkeypatch.setattr(db, "_available", True)
    db.init()
    monkeypatch.setenv("STERLING_LIVE_MINIMUM_MAX_LOTS", "1")

    verdict = await gate.evaluate_entry(
        request=_request(150, {"lot_size": 150}), order_value=15000.0,
        available_capital=500000.0, broker_client=_Lookup(75))

    assert verdict.allowed is False
    assert "MINIMUM_QUANTITY_UNKNOWN" in verdict.message()


@pytest.mark.parametrize("quantity,price,approval,expected", [
    (75, 100.0, 7500.0, 7500.0),
    (75, 100.0, None, 7500.0),
    (75, 100.0, 0, None),
    (75, 100.0, -1, None),
    (75, 100.0, True, None),
    (75, 100.0, float("nan"), None),
    (75, 100.0, float("inf"), None),
    (75, 100.0, "7500", None),
    (75, 100.0, 10**400, None),
    (True, 100.0, None, None),
    (75.5, 100.0, None, None),
    (75.0, 100.0, 7500.0, None),
    ("75", 100.0, None, None),
    (2**63, 100.0, None, None),
    (75, True, None, None),
    (75, float("inf"), None, None),
    (75, 1e308, None, None),
    (75, 0, None, None),
    (75, None, None, None),
    (75, "100", None, None),
    (75, 0, 7500, 7500.0),
    (0, 100.0, 7500, None),
])
def test_order_value_does_not_coerce_or_replace_invalid_capital_evidence(
        quantity, price, approval, expected):
    assert gate._order_value(SimpleNamespace(quantity=quantity, price=price), approval) == expected


_AVG_ROW = dict(symbol="X", exchange="NFO", net_quantity=50,
                average_cost=100.0, reconciliation_required=0)
_AVG_BUY = SimpleNamespace(symbol="X", exchange="NFO", side="BUY")
_AVG_SELL = SimpleNamespace(symbol="X", exchange="NFO", side="SELL")


@pytest.mark.parametrize("rows,request_obj,price,expected", [
    ([_AVG_ROW], _AVG_BUY, 90, True),
    ([_AVG_ROW], _AVG_BUY, 110, False),
    ([_AVG_ROW], _AVG_BUY, 100, False),
    ([dict(_AVG_ROW, net_quantity=-50)], _AVG_SELL, 110, True),
    ([dict(_AVG_ROW, net_quantity=-50)], _AVG_SELL, 90, False),
    ([], _AVG_BUY, 90, False),
    ([_AVG_ROW], _AVG_SELL, 90, False),
    (None, _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, exchange="BFO")], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, exchange="")], _AVG_BUY, 90, None),
    ([_AVG_ROW, _AVG_ROW], _AVG_BUY, 90, None),
    ([None, _AVG_ROW], _AVG_BUY, 90, None),
    ([_AVG_ROW], SimpleNamespace(symbol="X", exchange="NFO", side="OTHER"), 90, None),
    ([_AVG_ROW], SimpleNamespace(symbol="X", side="BUY"), 90, None),
    ([dict(_AVG_ROW, net_quantity=True)], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, net_quantity=0.5)], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, net_quantity=None)], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, net_quantity=2**63)], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, reconciliation_required=1)], _AVG_BUY, 90, None),
    ([{k: v for k, v in _AVG_ROW.items() if k != "reconciliation_required"}], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, average_cost=True)], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, average_cost=float("nan"))], _AVG_BUY, 90, None),
    ([dict(_AVG_ROW, average_cost="bad")], _AVG_BUY, 90, None),
    ([_AVG_ROW], _AVG_BUY, float("nan"), None),
    ([_AVG_ROW], _AVG_BUY, float("inf"), None),
    ([_AVG_ROW], _AVG_BUY, 0, None),
    ([_AVG_ROW], _AVG_BUY, True, None),
    ([_AVG_ROW], _AVG_BUY, "90", None),
    ([_AVG_ROW], _AVG_BUY, 10**400, None),
])
def test_averaging_down_requires_unambiguous_inventory(rows, request_obj, price, expected):
    assert gate._averaging_down(rows, request_obj, price) is expected


@pytest.mark.parametrize("quantity,price,payload,capital,expected", [
    (75, 100, {}, 7500, 100),
    (75, 0, {"limit_price": 90}, 7500, 90),
    (75, 0, {"price": 90}, None, 90),
    (75, 0, {"entry_price": 90}, None, 90),
    (75, 0, {"limit_price": 0, "price": 90}, None, 90),
    (75, 0, None, None, None),
    (75, 0, {}, 7500, None),
    (75, None, {}, 7500, None),
    (75, True, {}, 7500, None),
    (75, "100", {}, 7500, None),
    (75, float("nan"), {"price": 90}, 7500, None),
    (75, float("inf"), {}, 7500, None),
    (75, -1, {"price": 90}, 7500, None),
    (75, 10**400, {}, 7500, None),
    (75, 0, {"limit_price": "bad", "price": 90}, 7500, None),
    (75, 0, {"price": True}, 7500, None),
    (75, 0, {"price": float("inf")}, 7500, None),
    (75, 0, ["bad"], 7500, None),
    (75, 0, {}, True, None),
    (True, 100, {}, 7500, None),
    (75.5, 100, {}, 7500, None),
    ("75", 100, {}, 7500, None),
    (0, 100, {}, 7500, None),
    (2**63, 100, {}, 7500, None),
    (75, 100, {"entry_price": 90}, 7500, 100),
])
def test_unit_price_requires_explicit_finite_price_evidence(
        quantity, price, payload, capital, expected):
    request = SimpleNamespace(quantity=quantity, price=price, payload=payload)
    assert gate._unit_price(request, capital) == expected


@pytest.mark.parametrize("pnl,halt,expected", [
    (-100, -1500, (100., 1500.)), (100, -1500, (0., 1500.)),
    (0, 1500, (0., 1500.)), (0, 0, (0., None)),
    (True, -1500, (None, None)), (False, -1500, (None, None)),
    (-100, True, (None, None)), ("0", -1500, (None, None)),
    (-100, "-1500", (None, None)), (float("nan"), -1500, (None, None)),
    (float("inf"), -1500, (None, None)), (-100, float("inf"), (None, None)),
    (10**400, -1500, (None, None)), (0, None, (None, None)),
])
def test_daily_loss_rejects_invalid_numeric_evidence(monkeypatch, pnl, halt, expected):
    from app.services import live_safety
    monkeypatch.setattr(live_safety, "daily_loss_state",
                        lambda **kw: dict(pnl_inr=pnl, hard_halt_inr=halt))
    assert gate._daily_loss("test") == expected


@pytest.mark.parametrize("changes,explicit_changes,expected", [
    ({}, {}, (1500., 6000.)),
    ({"deployed_pct": 100}, {}, (1500., 12000.)),
    ({"open_gross": 0}, {}, (1500., 5000.)),
    ({"deployed_pct": .5}, {}, (1500., 60.)),
    ({"hard_halt_inr": True}, {}, (None, 6000.)),
    ({"hard_halt_inr": "1500"}, {}, (None, 6000.)),
    ({"hard_halt_inr": float("nan")}, {}, (None, 6000.)),
    ({"hard_halt_inr": -1500}, {}, (None, 6000.)),
    ({"hard_halt_inr": 10**400}, {}, (None, 6000.)),
    ({"available_capital": True}, {}, (1500., None)),
    ({"available_capital": "10000"}, {}, (1500., None)),
    ({"available_capital": float("inf")}, {}, (1500., None)),
    ({"available_capital": 10**400}, {}, (1500., None)),
    ({"available_capital": 0}, {}, (1500., None)),
    ({"open_gross": True}, {}, (1500., None)),
    ({"open_gross": -2000}, {}, (1500., None)),
    ({"open_gross": "2000"}, {}, (1500., None)),
    ({"open_gross": float("nan")}, {}, (1500., None)),
    ({"deployed_pct": True}, {}, (1500., None)),
    ({"deployed_pct": 101}, {}, (1500., None)),
    ({"deployed_pct": 0}, {}, (1500., None)),
    ({"deployed_pct": -1}, {}, (1500., None)),
    ({"deployed_pct": float("nan")}, {}, (1500., None)),
    ({"deployed_pct": "50"}, {}, (1500., None)),
    ({"available_capital": 1e308, "open_gross": 1e308}, {}, (1500., None)),
    ({"available_capital": 1e308, "open_gross": 0, "deployed_pct": 100}, {}, (1500., 1e308)),
    ({"available_capital": True}, {"daily_loss_budget": 1000, "gross_exposure_limit": 5000}, (1000, 5000)),
    ({}, {"invalid": (gate.DAILY_LOSS_ENV, gate.GROSS_EXPOSURE_ENV)}, (None, None)),
])
def test_derived_envelope_does_not_coerce_invalid_evidence(changes, explicit_changes, expected):
    from app.core.live_minimum import LiveMinimumEnvelope
    explicit = LiveMinimumEnvelope(**explicit_changes)
    inputs = dict(hard_halt_inr=1500, available_capital=10000,
                  open_gross=2000, deployed_pct=50)
    result = gate.resolve_envelope(explicit, **(inputs | changes))
    assert (result.daily_loss_budget, result.gross_exposure_limit) == expected
    assert result.invalid == explicit.invalid


_LOT_ROW = dict(symbol="X", exchange="NFO", lot_size=75, reconciliation_required=0)


@pytest.mark.asyncio
@pytest.mark.parametrize("rows,payload,size,overrides,expected", [
    ([], {}, 75, {}, 75),
    ([], {"lot_size": 150}, 75, {}, None),
    ([_LOT_ROW], {}, 75, {}, 75),
    ([_LOT_ROW], {"lot_size": 75}, None, {}, 75),
    ([], {"lot_size": 75}, None, {}, 75),
    ([dict(_LOT_ROW, lot_size=0)], {}, 75, {}, 75),
    ([dict(_LOT_ROW, lot_size=50)], {}, 75, {}, None),
    (None, {"lot_size": 75}, 75, {}, None),
    ({}, {"lot_size": 75}, 75, {}, None),
    ([None], {}, 75, {}, None),
    ([_LOT_ROW, _LOT_ROW], {}, 75, {}, None),
    ([_LOT_ROW, dict(_LOT_ROW, lot_size=50)], {}, 75, {}, None),
    ([dict(_LOT_ROW, exchange="")], {}, 75, {}, None),
    ([dict(_LOT_ROW, exchange="BFO")], {}, 75, {}, None),
    ([dict(_LOT_ROW, reconciliation_required=1)], {}, 75, {}, None),
    ([{k: v for k, v in _LOT_ROW.items() if k != "reconciliation_required"}], {}, 75, {}, None),
    ([dict(_LOT_ROW, reconciliation_required="0")], {}, 75, {}, None),
    ([], ["bad"], 75, {}, None),
    ([], {}, 75, {"symbol": ""}, None),
    ([], {}, 75, {"exchange": ""}, None),
    ([], {"lot_size": True}, 75, {}, None),
    ([], {"lot_size": 75.5}, 75, {}, None),
    ([], {}, True, {}, None),
    ([], {}, 2**63, {}, None),
])
async def test_lot_size_requires_unambiguous_reconciled_inventory(rows, payload, size, overrides, expected):
    request = SimpleNamespace(**(dict(symbol="X", exchange="NFO", payload=payload) | overrides))
    broker = _Lookup(size) if size is not None else object()
    assert await gate._lot_size(request, rows, broker) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("account,client_account,uid,mark,known,pnl,halt,fail,expected", [
    ("A", "A", "u", 0, True, -100, -1500, False, (100., 1500.)),
    ("A", "A", "u", -1600, True, -100, -1500, False, (1700., 1500.)),
    ("A", "A", "u", 200, True, -100, -1500, False, (0., 1500.)),
    ("A", "A", "u", None, True, -100, -1500, False, (None, None)),
    ("A", "A", "u", 0, False, -100, -1500, False, (None, None)),
    ("A", "A", "u", 0, None, -100, -1500, False, (None, None)),
    ("A", "A", "u", 0, 1, -100, -1500, False, (None, None)),
    ("A", "A", "u", 0, True, -100, -1500, True, (None, None)),
    ("A", "B", "u", 0, True, -100, -1500, False, (None, None)),
    ("A", None, "u", 0, True, -100, -1500, False, (None, None)),
    ("", "", "u", 0, True, -100, -1500, False, (None, None)),
    ("A", "A", "", 0, True, -100, -1500, False, (None, None)),
    ("A", "A", "u", True, True, -100, -1500, False, (None, None)),
    ("A", "A", "u", "0", True, -100, -1500, False, (None, None)),
    ("A", "A", "u", float("nan"), True, -100, -1500, False, (None, None)),
    ("A", "A", "u", float("inf"), True, -100, -1500, False, (None, None)),
    ("A", "A", "u", 10**400, True, -100, -1500, False, (None, None)),
    ("A", "A", "u", 0, True, True, -1500, False, (None, None)),
    ("A", "A", "u", 0, True, -100, True, False, (None, None)),
    ("A", "A", "u", 0, True, -100, 0, False, (100., None)),
])
async def test_live_loss_uses_fresh_account_matched_mtm(
        monkeypatch, account, client_account, uid, mark, known, pnl, halt, fail, expected):
    from app.services import live_safety

    async def refresh(uid, client):
        if fail:
            raise RuntimeError("broker read unavailable")
        return mark

    def loss_state(**kw):
        effective_pnl = pnl
        if "unrealized_inr" in kw and type(pnl) in (int, float):
            effective_pnl = pnl + kw["unrealized_inr"]
        result = dict(pnl_inr=effective_pnl, hard_halt_inr=halt)
        if known is not None:
            result["mtm_known"] = known
        return result

    monkeypatch.setattr(live_safety, "refresh_open_mtm", refresh)
    monkeypatch.setattr(live_safety, "daily_loss_state", loss_state)
    request = SimpleNamespace(uid=uid, account_id=account)
    client = SimpleNamespace(_account_id=client_account)
    assert await gate._fresh_daily_loss(request, client) == expected
