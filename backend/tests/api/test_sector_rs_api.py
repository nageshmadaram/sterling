"""API tests for authenticated read-only Sector RS endpoints."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.sector_rs import router
from app.core.auth import UserContext, get_current_user
from app.services import sector_rs_service as svc

IST = ZoneInfo("Asia/Kolkata")


def _build_client(authenticated: bool = True) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: UserContext(
            user_id="test-user",
            username="tester",
            role="user",
        )
    return TestClient(app)


class _FakeKiteClient:
    def __init__(self, master_rows):
        self._master = master_rows

    async def get_strategy_instrument_catalog(self):
        return self._master, [], False

    async def get_historical(self, token, interval, frm, to, continuous=False, oi=False):
        if token == 100:  # NIFTY 50
            return {
                "candles": [
                    ["2027-01-01T15:00:00+05:30", 24480, 24510, 24470, 24500, 0],
                    ["2027-01-02T09:15:00+05:30", 24540, 24645, 24530, 24628, 0],
                ]
            }
        if token == 201:  # NIFTY AUTO
            return {
                "candles": [
                    ["2027-01-01T15:00:00+05:30", 21950, 22010, 21920, 22000, 0],
                    ["2027-01-02T09:15:00+05:30", 22100, 22360, 22080, 22340, 0],
                ]
            }
        if token == 202:  # NIFTY IT
            return {
                "candles": [
                    ["2027-01-01T15:00:00+05:30", 39950, 40020, 39900, 40000, 0],
                    ["2027-01-02T09:15:00+05:30", 40200, 40450, 40180, 40420, 0],
                ]
            }
        if token == 301:  # M&M
            if interval == "30minute":
                return {
                    "candles": [
                        ["2027-01-01T15:00:00+05:30", 2960, 3095, 2955, 2970, 10000],
                        ["2027-01-02T09:15:00+05:30", 2998, 3020, 2992, 3017, 25000],
                        ["2027-01-02T09:45:00+05:30", 3017, 3027, 3012, 3024, 18000],
                    ]
                }
            return {
                "candles": [
                    ["2027-01-02T09:15:00+05:30", 2998, 3012, 2992, 3008, 12000],
                    ["2027-01-02T09:30:00+05:30", 3008, 3020, 3002, 3017, 13000],
                    ["2027-01-02T09:45:00+05:30", 3017, 3025, 3012, 3023, 14000],
                ]
            }
        return {"candles": []}

    async def get_quote(self, keys):
        return {"NSE:M&M": {"last_price": 3024.0}}


def _sample_master():
    return [
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY 50", "name": "NIFTY 50", "instrument_token": 100},
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY BANK", "name": "NIFTY BANK", "instrument_token": 200},
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY AUTO", "name": "NIFTY AUTO", "instrument_token": 201},
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY IT", "name": "NIFTY IT", "instrument_token": 202},
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY PHARMA", "name": "NIFTY PHARMA", "instrument_token": 203},
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY FIN SERVICE", "name": "NIFTY FIN SERVICE", "instrument_token": 204},
        {"exchange": "NSE", "segment": "INDICES", "instrument_type": "INDEX", "tradingsymbol": "NIFTY REALTY", "name": "NIFTY REALTY", "instrument_token": 205},
        {"exchange": "NSE", "segment": "NSE", "instrument_type": "EQ", "tradingsymbol": "M&M", "name": "MAHINDRA & MAHINDRA", "instrument_token": 301, "isin": "INE101A01026"},
        {"exchange": "NFO", "segment": "NFO-FUT", "instrument_type": "FUT", "tradingsymbol": "M&M27JANFUT", "name": "M&M", "expiry": "2027-01-28", "instrument_token": 9301},
    ]


def test_sector_rs_routes_require_auth():
    client = _build_client(authenticated=False)
    for method, path in (
        ("get", "/api/v1/sector-rs/snapshot?account_id=acc1"),
        ("get", "/api/v1/sector-rs/config?account_id=acc1"),
        ("get", "/api/v1/sector-rs/catalog-search?account_id=acc1"),
    ):
        resp = getattr(client, method)(path)
        assert resp.status_code in (401, 403)


def test_sector_rs_snapshot_reports_unmapped_without_static_fallback(monkeypatch):
    fake_acct = type("Acct", (), {"id": "acc1", "connected": True, "is_paper": False, "last_login_at_ms": 1})()
    fake_client = _FakeKiteClient(_sample_master())

    monkeypatch.setattr(svc.accounts, "get_active", lambda _uid: fake_acct)
    async def _acq(_acct):
        return fake_client
    monkeypatch.setattr(svc.accounts, "acquire_client", _acq)
    monkeypatch.setattr(svc.strategy_universe_config, "load_config", lambda _k: {"mode": "auto", "segments": ["NSE", "NFO"], "include": [], "exclude": []})
    monkeypatch.setattr(svc.strategy_universe_config, "load_classification", lambda _k, _now: (None, "CLASSIFICATION_NOT_IMPORTED"))
    monkeypatch.setattr(svc, "load_account_config", lambda _u, _a: svc.default_account_config())
    monkeypatch.setattr(svc, "is_trading_day", lambda _d, _ex="NSE": True)

    client = _build_client()
    resp = client.get("/api/v1/sector-rs/snapshot", params={"account_id": "acc1", "session_date": "2027-01-01"})
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store, private"
    data = resp.json()
    assert data["strategy"] == "sector_rs"
    assert data["read_only"] is True
    assert data["live_execution"] is False
    assert data["auto_execution"] is False
    assert data["mapping_source"] == "unmapped"
    assert data["candidates"] == []

    # Now verify account-configured catalog stock mapping produces real candidates without any static list
    cfg_with_mm = svc.default_account_config()
    cfg_with_mm["sector_members"] = {"NSE:NIFTY AUTO": ["NSE:M&M"]}
    monkeypatch.setattr(svc, "load_account_config", lambda _u, _a: cfg_with_mm)

    class _FrozenDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 2, 10, 15, tzinfo=tz or IST)

    monkeypatch.setattr(svc, "datetime", _FrozenDT)
    resp2 = client.get("/api/v1/sector-rs/snapshot", params={"account_id": "acc1", "session_date": "2027-01-02"})
    assert resp2.status_code == 200
    d2 = resp2.json()
    assert d2["mapping_source"] == "account_sector_map"
    assert d2["anchor"]["regime"] == "BULLISH"
    assert len(d2["candidates"]) == 1
    assert d2["candidates"][0]["tradingsymbol"] == "M&M"
    assert d2["winner"]["tradingsymbol"] == "M&M"


def test_sector_rs_config_rejects_unknown_catalog_stock(monkeypatch):
    fake_acct = type("Acct", (), {"id": "acc1", "connected": True, "is_paper": False, "last_login_at_ms": 1})()
    fake_client = _FakeKiteClient(_sample_master())
    monkeypatch.setattr(svc.accounts, "get_active", lambda _uid: fake_acct)
    async def _acq(_acct):
        return fake_client
    monkeypatch.setattr(svc.accounts, "acquire_client", _acq)
    monkeypatch.setattr(svc.strategy_universe_config, "load_config", lambda _k: {"mode": "auto", "segments": ["NSE", "NFO"], "include": [], "exclude": []})

    client = _build_client()
    bad = client.put(
        "/api/v1/sector-rs/config?account_id=acc1",
        json={
            "sector_keys": ["NSE:NIFTY AUTO"],
            "sector_members": {"NSE:NIFTY AUTO": ["NSE:NOT_A_REAL_STOCK"]},
        },
    )
    assert bad.status_code == 422

    search = client.get("/api/v1/sector-rs/catalog-search", params={"account_id": "acc1", "kind": "stock", "q": "M&M"})
    assert search.status_code == 200
    assert search.json()["items"][0]["key"] == "NSE:M&M"
