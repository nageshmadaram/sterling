from types import SimpleNamespace

import pytest

from app.services import live_safety as safety


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(safety, "_OPEN_MTM", {})
    monkeypatch.setattr(safety, "daily_realized_pnl_inr", lambda positions: 0.0)
    monkeypatch.setattr(safety, "_account_daily_pnl_inr", lambda uid: -100.0)
    monkeypatch.setattr(safety, "daily_loss_config", lambda uid: SimpleNamespace(
        enabled=True, soft_warn_inr=-1000, hard_halt_inr=-1500, flatten_on_breach=False))
    monkeypatch.setattr(safety, "_is_sim_uid", lambda uid: False)
    monkeypatch.setattr(safety, "_ist_day", lambda: "2026-11-26")
    monkeypatch.setattr(safety, "_latch_active", lambda uid, day: False)
    monkeypatch.setattr(safety, "_set_latch", lambda uid, day: None)
    safety.record_open_mtm("u", -1600, account_id="A")
    safety.record_open_mtm("u", 200, account_id="B")
    safety.record_open_mtm("u", 200)


@pytest.mark.parametrize("scope,mark,known,pnl,level", [
    ("A", None, True, -1700, "halt"),
    ("B", None, True, 100, "clear"),
    ("C", None, False, -100, "clear"),
    ("A", 0, True, -100, "clear"),
    ("A", -2000, True, -2100, "halt"),
])
def test_daily_loss_reads_exact_account_mark(scope, mark, known, pnl, level):
    result = safety.daily_loss_state(uid="u", account_id=scope, unrealized_inr=mark)
    assert result["mtm_known"] is known
    assert result["pnl_inr"] == pnl
    assert result["level"] == level


@pytest.mark.parametrize("scope", ["", " A", True, 12])
def test_bad_account_identity_refused_even_with_explicit_mark(scope):
    with pytest.raises(ValueError, match="invalid MTM account identity"):
        safety.daily_loss_state(uid="u", account_id=scope, unrealized_inr=0)


def test_legacy_uid_view_retains_existing_contract():
    assert safety.daily_loss_state(uid="u")["pnl_inr"] == 100


def test_account_scope_retains_uid_wide_latch(monkeypatch):
    monkeypatch.setattr(safety, "_latch_active", lambda uid, day: True)
    assert safety.daily_loss_state(uid="u", account_id="B")["level"] == "halt"
