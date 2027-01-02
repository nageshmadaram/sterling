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


def test_sector_rs_routes_require_auth(monkeypatch):
    routes = [r for r in router.routes if hasattr(r, "dependant")]
    assert len(routes) == 5
    for route in routes:
        deps = [d.call for d in route.dependant.dependencies]
        assert get_current_user in deps, f"Missing get_current_user on {route.path}"

    monkeypatch.setattr(svc.accounts, "get_active", lambda _uid: None)
    client = _build_client(authenticated=True)
    sig_resp = client.get("/api/v1/sector-rs/signals")
    assert sig_resp.status_code == 200
    assert sig_resp.headers.get("cache-control") == "no-store, private"
    sig_data = sig_resp.json()
    assert sig_data["scan_state"] == "disconnected"
    assert sig_data["signals"] == []
    assert sig_data["read_only"] is True
    assert sig_data["live_execution"] is False

    for method, path in (
        ("get", "/api/v1/sector-rs/snapshot?account_id=acc1"),
        ("get", "/api/v1/sector-rs/config?account_id=acc1"),
        ("get", "/api/v1/sector-rs/catalog-search?account_id=acc1"),
    ):
        resp = getattr(client, method)(path)
        assert resp.status_code in (401, 403)


def test_sector_rs_signals_feed_returns_persisted_multi_day_rows(monkeypatch, tmp_path):
    from app.engines.sector_rs import signal_store

    monkeypatch.setattr(signal_store, "_db_path", lambda: tmp_path / "srs_api.sqlite3")
    fake_acct = type("Acct", (), {"id": "acc1", "connected": True, "is_paper": False, "last_login_at_ms": 1})()
    monkeypatch.setattr(svc.accounts, "get_active", lambda _uid: fake_acct)
    monkeypatch.setattr(svc, "_recent_regular_sessions", lambda *_args, **_kw: [])
    monkeypatch.setattr(svc, "is_market_open", lambda *_args, **_kw: False)

    scope = signal_store.scope_key("test-user", "acc1")
    signal_store.upsert_feed(
        scope,
        [
            {
                "id": "srs-2027-01-01-M&M",
                "session_date": "2027-01-01",
                "signal_time": "10:00 IST",
                "symbol": "M&M",
                "symbol_key": "NSE:M&M",
                "exchange": "NSE",
                "sector_key": "NSE:NIFTY AUTO",
                "sector_label": "Auto",
                "direction": "LONG",
                "side": "BUY",
                "setup_type": "OR_BREAKOUT",
                "entry_price": 3022.0,
                "current_price": 3092.0,
                "stop_loss": 2994.0,
                "target": 3092.0,
                "target_2": 3130.0,
                "exit_price": 3092.0,
                "exit_time": "13:15 IST",
                "points_diff": 70.0,
                "points_pct": 2.32,
                "status": "TARGET_HIT",
                "proximity_state": "OPTIMAL_ENTRY",
                "signed_dist_pct": 0.08,
                "chase_risk_ratio": 0.08,
                "chase_band": 8.4,
                "nominal_rr": 2.5,
                "effective_rr": 2.3,
                "rs_vs_nifty": 1.5,
                "rs_vs_sector": 0.6,
                "consolidated_rank": 1,
                "selected_pick": True,
                "overlap_blocked": False,
                "levels": {"orh_30": 3020.0, "orl_30": 2992.0, "swing_high_15": 3025.0, "swing_low_15": 2996.0, "ema20_15": 3010.0, "atr_15": 10.0},
                "historical": True,
                "order_eligible": False,
                "reason": "Triggered cleanly.",
            }
        ],
        [
            {
                "session_date": "2027-01-01",
                "anchor": {"regime": "BULLISH", "symbol": "NSE:NIFTY 50", "chg_pct": 0.52, "clv": 0.85, "body_ratio": 0.77, "or_high": 24645, "or_low": 24530, "reason": "Bullish"},
                "sectors": [{"index_key": "NSE:NIFTY AUTO", "label": "Auto", "rs_score": 0.91, "chg_prev_pct": 1.55, "rank": 1, "picked": True, "overlap_warning": False, "available": True}],
                "unmapped_sectors": [],
            }
        ],
        today_iso="2027-01-02",
        universe_count=12,
        mapping_source="account_sector_map",
    )

    client = _build_client()
    resp = client.get("/api/v1/sector-rs/signals", params={"account_id": "acc1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["strategy"] == "sector_rs"
    assert body["total_signals"] == 1
    assert body["wins"] == 1
    assert body["net_points"] == 70.0
    assert len(body["days"]) == 1
    assert body["signals"][0]["symbol"] == "M&M"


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


def test_operator_classification_aliases_bank_split_and_lapsed_ttl(monkeypatch):
    master = _sample_master() + [
        {"exchange": "NSE", "segment": "NSE", "instrument_type": "EQ", "tradingsymbol": "SBIN", "name": "STATE BANK OF INDIA", "instrument_token": 302, "isin": "INE062A01020"},
        {"exchange": "NFO", "segment": "NFO-FUT", "instrument_type": "FUT", "tradingsymbol": "SBIN27JANFUT", "name": "SBIN", "expiry": "2027-01-28", "instrument_token": 9302},
        {"exchange": "NSE", "segment": "NSE", "instrument_type": "EQ", "tradingsymbol": "BAJFINANCE", "name": "BAJAJ FINANCE LTD", "instrument_token": 303, "isin": "INE296A01024"},
        {"exchange": "NFO", "segment": "NFO-FUT", "instrument_type": "FUT", "tradingsymbol": "BAJFINANCE27JANFUT", "name": "BAJFINANCE", "expiry": "2027-01-28", "instrument_token": 9303},
    ]
    from app.services.strategy_universe import discover, selected_keys

    day = date(2027, 1, 2)
    catalog = discover(master, [], day)
    selected = selected_keys(catalog, {"mode": "auto", "segments": ["NSE", "NFO"], "include": [], "exclude": []})

    doc_payload = {
        "source": "Nifty Total Market CSV",
        "known_at": "2026-12-11T09:00:00+05:30",
        "valid_until": "2026-12-19T00:40:00+05:30",
        "rows": [
            {"key": "NSE:M&M", "isin": "INE101A01026", "sector": "AUTOMOBILE AND AUTO COMPONENTS"},
            {"key": "NSE:SBIN", "isin": "INE062A01020", "sector": "FINANCIAL SERVICES"},
            {"key": "NSE:BAJFINANCE", "isin": "INE296A01024", "sector": "FINANCIAL SERVICES"},
        ],
    }

    monkeypatch.setattr(svc.strategy_universe_config, "load_classification", lambda _k, _now: (None, "CLASSIFICATION_EXPIRED_OR_INVALID"))
    monkeypatch.setattr(svc.db, "is_available", lambda: True)
    import json as _json
    monkeypatch.setattr(svc.db, "get_config_strict", lambda _k, _d="": _json.dumps(doc_payload))

    doc, issue = svc._load_sector_classification("u_key", datetime(2027, 1, 2, 20, 0, tzinfo=IST))
    assert doc is not None
    assert issue is None

    members, source = svc.resolve_sector_members(
        catalog,
        selected,
        tuple(k for k, _ in svc.DEFAULT_SECTOR_INDICES),
        {},
        doc,
    )
    assert source == "operator_classification"
    assert members["NSE:NIFTY AUTO"] == ["NSE:M&M"]
    assert members["NSE:NIFTY BANK"] == ["NSE:SBIN"]
    assert members["NSE:NIFTY FIN SERVICE"] == ["NSE:BAJFINANCE"]
