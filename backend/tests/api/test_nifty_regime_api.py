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
