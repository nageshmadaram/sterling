"""Snapback scalp risk per trade obeys Sterling's 2% cap (audit SG-02)."""
from __future__ import annotations

import json

import pytest

from app.engines.snapback import validate
from app.engines.sterling_kite_engine.schemas import MAX_RISK_PCT
from app.services import snapback


def test_scalp_risk_above_the_cap_is_rejected():
    with pytest.raises(ValueError, match="scalp_risk_pct"):
        validate({"scalp_risk_pct": 5.0})


def test_scalp_risk_at_the_cap_is_accepted():
    assert validate({"scalp_risk_pct": MAX_RISK_PCT}).scalp_risk_pct == MAX_RISK_PCT


def test_legacy_stored_scalp_risk_is_clamped_not_reset(monkeypatch):
    from app.services import db

    stored = {**snapback.SnapbackConfig().as_dict(), "enabled": True, "scalp_risk_pct": 5.0}
    monkeypatch.setattr(db, "get_config", lambda _key: json.dumps(stored))
    monkeypatch.setattr(db, "is_available", lambda: True, raising=False)
    cfg = snapback.get_config("cap-user")
    assert cfg.scalp_risk_pct == MAX_RISK_PCT
    assert cfg.enabled is True                    # the rest of the settings survive


def test_sizing_never_uses_more_than_the_cap():
    from dataclasses import replace

    from app.engines.snapback.intraday import make_plan

    base = validate({"scalp_risk_pct": 1.0, "capital_inr": 1_000_000.0, "max_lots": 100,
                     "sizing_mode": "PREMIUM_PCT", "premium_pct_of_capital": 100.0})
    lots = {pct: make_plan(200.0, 25, replace(base, scalp_risk_pct=pct))["lots"]
            for pct in (1.0, MAX_RISK_PCT, 5.0)}
    assert lots[MAX_RISK_PCT] > lots[1.0]          # risk is the binding limit here
    assert lots[5.0] == lots[MAX_RISK_PCT]         # an unvalidated 5% sizes like 2%
