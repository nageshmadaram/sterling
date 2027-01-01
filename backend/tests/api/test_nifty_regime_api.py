"""API tests for authenticated read-only Nifty 50 Options Regime endpoints."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.nifty_regime import router
from app.core.auth import UserContext, get_current_user


def _build_client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: UserContext(
        user_id="test-user",
        username="tester",
        role="user",
    )
    return TestClient(app)


def test_signal_baseline_and_override():
    client = _build_client()
    resp = client.get("/api/v1/nifty-regime/signal")
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store, private"
    data = resp.json()
    assert data["schema"] == "STERLING_SIGNAL/v1"
    assert data["read_only"] is True
    assert data["live_execution"] is False
    assert data["order_eligible"] is False
    assert data["baseline_date"] == "2026-12-30"
    assert data["scenario_mode"] == "BASELINE"
    assert data["market"]["spot"] == 25078.65
    assert data["market"]["gamma_flip"] == 24905.0
    assert len(data["term_structure"]) == 7
    assert len(data["playbooks"]) == 4

    stress = client.get(
        "/api/v1/nifty-regime/signal",
        params={"vix": 25.0, "skew_25d_pts": 6.5, "term_spread_pts": -2.8, "gex_regime": "NEGATIVE"},
    )
    assert stress.status_code == 200
    sdata = stress.json()
    assert sdata["scenario_mode"] == "SCENARIO_OVERRIDE"
    assert sdata["regime"]["recommended_playbook_id"] == "PB4_STRESS_DEFENSIVE"
    assert sdata["regime"]["stand_aside_advised"] is True


def test_baseline_field_guide_and_playbooks():
    client = _build_client()
    base = client.get("/api/v1/nifty-regime/baseline")
    assert base.status_code == 200
    bdata = base.json()
    assert bdata["market"]["lot_size"] == 65
    assert bdata["market"]["forward"] == 25145.0
    assert bdata["chain"]["parity_passed"] == bdata["chain"]["parity_checked"]

    guide = client.get("/api/v1/nifty-regime/field-guide")
    assert guide.status_code == 200
    assert guide.json()["total_concepts"] == 20

    filtered = client.get("/api/v1/nifty-regime/field-guide", params={"q": "gamma flip"})
    assert filtered.status_code == 200
    assert filtered.json()["returned_concepts"] >= 1

    pbs = client.get("/api/v1/nifty-regime/playbooks", params={"lots": 2})
    assert pbs.status_code == 200
    assert pbs.json()["lots"] == 2
    assert len(pbs.json()["playbooks"]) == 4


def test_black76_price_and_iv_solve():
    client = _build_client()
    priced = client.post(
        "/api/v1/nifty-regime/price",
        json={"forward": 25145, "strike": 25100, "dte": 6, "side": "CE", "sigma": 0.118, "risk_free_rate": 0.0611},
    )
    assert priced.status_code == 200
    pdata = priced.json()
    assert pdata["model"] == "Black-76"
    assert pdata["price"] > 0

    pe = client.post(
        "/api/v1/nifty-regime/price",
        json={
            "forward": 25145,
            "strike": 25100,
            "dte": 6,
            "side": "PE",
            "sigma": 0.118,
            "risk_free_rate": 0.0611,
            "counterpart_price": pdata["price"],
        },
    )
    assert pe.status_code == 200
    assert pe.json()["parity_check"]["holds"] is True

    iv_res = client.post(
        "/api/v1/nifty-regime/price",
        json={"forward": 25145, "strike": 25100, "dte": 6, "side": "CE", "market_price": pdata["price"]},
    )
    assert iv_res.status_code == 200
    assert abs(iv_res.json()["implied_vol"] - 0.118) < 0.001

    bad = client.post(
        "/api/v1/nifty-regime/price",
        json={"forward": 25145, "strike": 25100, "dte": 6, "side": "CE"},
    )
    assert bad.status_code == 422


def test_signals_feed_no_silent_archive_and_opt_in_archive():
    client = _build_client()

    # Default live endpoint NEVER silently falls back to August 2026 sample rows.
    default_resp = client.get("/api/v1/nifty-regime/signals")
    assert default_resp.status_code == 200
    assert default_resp.headers.get("cache-control") == "no-store, private"
    empty = default_resp.json()
    assert empty["source"] != "historical_archive"
    assert empty["total_signals"] == 0
    assert empty["signals"] == []
    assert empty["scan_state"] in ("disconnected", "error", "idle")
    assert isinstance(empty["source_note"], str) and empty["source_note"]
    assert "archive" not in empty["source_note"].lower()
    assert empty["read_only"] is True
    assert empty["auto_execution"] is False

    # Unknown/disconnected account_id also stays honestly empty with clear reason.
    missing = client.get("/api/v1/nifty-regime/signals", params={"account_id": "missing-acct", "force": "true"})
    assert missing.status_code == 200
    mb = missing.json()
    assert mb["total_signals"] == 0
    assert mb["scan_state"] in ("disconnected", "account_mismatch", "error", "idle")
    assert "archive" not in (mb["source_note"] or "").lower()

    # Explicit opt-in include_archive=true preserves archive browsing & filtering.
    resp = client.get("/api/v1/nifty-regime/signals", params={"include_archive": "true"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "historical_archive"
    assert data["total_signals"] >= 4
    assert len(data["sessions"]) >= 3
    for row in data["signals"]:
        assert row["status"] in ("ACTIVE", "TARGET_HIT", "STOP_HIT", "EOD_EXIT", "CARRIED")
        assert row["historical"] is True
        assert row["order_eligible"] is False
        assert row["action"] == "BUY"
        assert row["side"] in ("CE", "PE")
        assert row["stop_loss"] < row["entry_price"] < row["target"]
        assert abs(row["points_diff"] - round(row["current_price"] - row["entry_price"], 2)) < 0.02

    first_date = data["sessions"][0]["date"]
    filtered = client.get(
        "/api/v1/nifty-regime/signals",
        params={"include_archive": "true", "session_date": first_date},
    )
    assert filtered.status_code == 200
    fdata = filtered.json()
    assert fdata["total_signals"] == data["sessions"][0]["count"]
    assert all(r["session_date"] == first_date for r in fdata["signals"])

    stocks_only = client.get(
        "/api/v1/nifty-regime/signals",
        params={"include_archive": "true", "scope": "stocks"},
    )
    assert stocks_only.status_code == 200
    assert stocks_only.json()["total_signals"] == 0


def test_all_nifty_regime_routes_require_current_user():
    routes = [r for r in router.routes if hasattr(r, "dependant")]
    assert len(routes) == 6
    for route in routes:
        deps = [d.call for d in route.dependant.dependencies]
        assert get_current_user in deps, f"Missing get_current_user on {route.path}"

