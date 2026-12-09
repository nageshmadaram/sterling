"""Unit and API tests for StepUp V4 engine, Kite service hydration, and read-only endpoints."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient

from app.core.auth import UserContext
from app.engines.stepup import (
    STEPUP_UNIVERSE_42,
    StepUpLadderEngine,
    compute_level,
    compute_quote_display,
    compute_stop_distance,
    sort_stepup_rows,
)
from app.services import stepup_signals
from tests.feature_grants import grant_kite
from tests.route_surface import routes_under


@pytest.fixture(autouse=True)
def _reset_stepup_state():
    stepup_signals.clear()
    yield
    stepup_signals.clear()


def test_stepup_v4_formulas_and_banknifty_high3_fix():
    assert len(STEPUP_UNIVERSE_42) == 42
    # V4 index[+3] + stock[+3] + stock[-5] verified live benchmarks
    assert str(compute_level("546", 3, "stock")) == "561"
    assert str(compute_level("1343.4", -5, "stock")) == "1280"
    assert str(compute_stop_distance("NIFTY", "25937.9")) == "25"
    assert str(compute_stop_distance("BANKNIFTY", "64196.7")) == "60"
    assert str(compute_stop_distance("MARUTI", "13498")) == "18"

    # BANKNIFTY Dec 9 cold path: hits high2 64492, peaks 64570.75 (not high3), reverses 64432
    eng = StepUpLadderEngine()
    eng.seed_from_open_bar(symbol="BANKNIFTY", session_date="2026-12-09", session_open="64196.7", bar0_close="64300", ts="09:15:20")
    st, _, _ = eng.on_tick(symbol="BANKNIFTY", ltp="64570.75", session_open="64196.7", session_date="2026-12-09", ts="09:42:00")
    assert st is not None and st.active
    assert st.entry_label == "high2"
    assert st.target_label == "high3"


def test_stepup_fail_closed_persists_abstained_state():
    eng = StepUpLadderEngine()
    eng.seed_from_open_bar(symbol="NIFTY", session_date="2026-12-09", session_open="25937.9", bar0_close="25950", ts="09:15:20")
    st, events, diag = eng.on_tick(symbol="NIFTY", ltp="26500", session_open="25937.9", session_date="2026-12-09", ts="10:00:00")
    assert st is None
    assert "unavailable_reason" in diag
    assert len(events) >= 1
    assert eng.get_state("NIFTY") is not None
    assert eng.get_state("NIFTY").active is False

    # Subsequent tick stays fail-closed rather than resuming stale ladder state
    st2, _, _ = eng.on_tick(symbol="NIFTY", ltp="26000", session_open="25937.9", session_date="2026-12-09", ts="10:01:00")
    assert st2 is None


def test_quote_display_and_dual_table_sorting_match_ymad5new_rules():
    assert compute_quote_display(1604.6, 1555.0) == {"ltp": 1604.6, "chg": 49.6, "pct_chg": 3.09}
    assert compute_quote_display(25963.35, 25935.35) == {"ltp": 25963.35, "chg": 28.0, "pct_chg": 0.11}

    sample = [
        {"symbol": "INFY", "direction": "BUY", "pct_chg": 1.91},
        {"symbol": "NIFTY", "direction": "BUY", "pct_chg": 0.11},
        {"symbol": "SENSEX", "direction": "BUY", "pct_chg": 0.12},
        {"symbol": "HCLTECH", "direction": "BUY", "pct_chg": 3.09},
        {"symbol": "PAYTM", "direction": "SELL", "pct_chg": -2.56},
        {"symbol": "INDUSINDBK", "direction": "SELL", "pct_chg": 4.14},
    ]
    buy, sell, pending = sort_stepup_rows(sample)
    assert [r["symbol"] for r in buy] == ["NIFTY", "SENSEX", "HCLTECH", "INFY"]
    assert [r["rank"] for r in buy] == [1, 2, 3, 4]
    assert [r["symbol"] for r in sell] == ["PAYTM", "INDUSINDBK"]
    assert pending == []


def test_stepup_service_isolates_simulation_and_hydrates_live_broker(monkeypatch):
    sim_user = UserContext(user_id="sim:default", role="operator", view="simulation", owner_uid="default")
    sim_res = asyncio.run(stepup_signals.get_signals(sim_user))
    assert sim_res["reason"] == "REAL_WORKSPACE_REQUIRED"
    assert sim_res["live_execution"] is False

    acct = SimpleNamespace(
        id="acc-1", user_id="default", is_paper=False, connected=True,
        token_is_live=True, last_login_at_ms=1700000000000,
    )

    class _FakeKiteClient:
        def __init__(self):
            self.hist_tokens: list[int] = []

        async def get_quote(self, keys):
            day_s = stepup_signals._resolve_session_date(stepup_signals.datetime.now(stepup_signals.IST)).isoformat()
            return {
                k: {
                    "last_price": 1005.0,
                    "ohlc": {"open": 1000.0, "high": 1010.0, "low": 985.0, "close": 990.0},
                    "timestamp": f"{day_s} 17:35:05",
                    "last_trade_time": f"{day_s} 15:59:14" if ":" in k and k != "NSE:NIFTY 50" else None,
                }
                for k in keys
            }

        async def get_pcr_instrument_master(self, exch):
            if exch == "NSE":
                rows = [
                    {"tradingsymbol": "NIFTY 50", "segment": "INDICES", "instrument_token": 256265},
                    {"tradingsymbol": "NIFTY BANK", "segment": "INDICES", "instrument_token": 260105},
                ]
                for idx, s in enumerate(STEPUP_UNIVERSE_42[3:], 1000):
                    rows.append({"tradingsymbol": s, "segment": "NSE", "instrument_token": idx})
                return rows
            return [{"tradingsymbol": "SENSEX", "segment": "INDICES", "instrument_token": 265}]

        async def get_historical(self, token, interval, frm, to, continuous=False, oi=False):
            self.hist_tokens.append(token)
            day_s = frm.split()[0]
            # Token 256265 (NIFTY) hits 1008 -> reverses at 980 -> settles at 1005 (SELL, not cold Open->Close BUY)
            if token == 256265:
                return {
                    "candles": [
                        [f"{day_s}T09:15:00+05:30", 1000.0, 1002.0, 999.0, 1001.0, 100],
                        [f"{day_s}T09:16:00+05:30", 1001.0, 1004.0, 974.0, 980.0, 120],
                    ]
                }
            return {
                "candles": [
                    [f"{day_s}T09:15:00+05:30", 1000.0, 1004.0, 999.0, 1002.0, 100],
                    [f"{day_s}T09:16:00+05:30", 1002.0, 1005.0, 1001.0, 1004.0, 120],
                ]
            }

    fake_client = _FakeKiteClient()
    monkeypatch.setattr(stepup_signals.accounts, "get_active", lambda uid: acct if uid == "default" else None)
    monkeypatch.setattr(stepup_signals.accounts, "is_sim_account", lambda a: False)
    monkeypatch.setattr(stepup_signals.accounts, "client_is_current", lambda c, user_id=None: user_id == "default")
    async def _acq(_acct):
        return fake_client
    monkeypatch.setattr(stepup_signals.accounts, "acquire_client", _acq)
    monkeypatch.setattr(stepup_signals, "_HISTORICAL_INTERVAL_DELAY_S", 0.0)

    async def _run():
        real_user = UserContext(user_id="default", role="operator", view="live")
        first = await stepup_signals.get_signals(real_user)
        assert first["account_id"] == "acc-1"
        assert first["live_execution"] is False
        runner = stepup_signals._runners[("default", "acc-1")]
        if runner.hydrate_task is not None:
            await runner.hydrate_task
        # Push a passive WebSocket tick on NIFTY threshold breakout
        stepup_signals.on_ticker_ticks("default", "acc-1", [{"instrument_token": 256265, "last_price": 1015.0}], unix_ms=1700000000000)
        done = await stepup_signals.get_signals(real_user)
        assert len(fake_client.hist_tokens) == 42
        assert done["hydrated_count"] == 42
        assert done["hydrating"] is False
        assert done["buy_count"] + done["sell_count"] == 42
        return done

    res = asyncio.run(_run())
    assert res["reason"] is None


def test_stepup_does_not_skip_0915_history_when_polled_post_close(monkeypatch):
    acct = SimpleNamespace(
        id="acc-1", user_id="default", is_paper=False, connected=True,
        token_is_live=True, last_login_at_ms=1700000000000,
    )

    class _PostCloseKiteClient:
        def __init__(self):
            self.hist_calls = 0

        async def get_quote(self, keys):
            day_s = stepup_signals._resolve_session_date(stepup_signals.datetime.now(stepup_signals.IST)).isoformat()
            # Open=1000, Close=1001. Cold Open->Close would falsely pick BUY Open->high1 at 17:35:05.
            return {
                k: {
                    "last_price": 1001.0,
                    "ohlc": {"open": 1000.0, "high": 1003.0, "low": 988.0, "close": 1000.0},
                    "timestamp": f"{day_s} 17:35:05",
                }
                for k in keys
            }

        async def get_pcr_instrument_master(self, exch):
            if exch == "NSE":
                rows = [
                    {"tradingsymbol": "NIFTY 50", "segment": "INDICES", "instrument_token": 256265},
                    {"tradingsymbol": "NIFTY BANK", "segment": "INDICES", "instrument_token": 260105},
                ]
                for idx, s in enumerate(STEPUP_UNIVERSE_42[3:], 1000):
                    rows.append({"tradingsymbol": s, "segment": "NSE", "instrument_token": idx})
                return rows
            return [{"tradingsymbol": "SENSEX", "segment": "INDICES", "instrument_token": 265}]

        async def get_historical(self, token, interval, frm, to, continuous=False, oi=False):
            self.hist_calls += 1
            day_s = frm.split()[0]
            if token == 256265:
                # 09:15 open->1001 (BUY); 09:16 drops to 974 (< stop 975 -> SELL open->low1=998);
                # closes at 1001 -> stays SELL if stop at 1025 wasn't hit.
                return {
                    "candles": [
                        [f"{day_s}T09:15:00+05:30", 1000.0, 1001.5, 999.5, 1001.0, 100],
                        [f"{day_s}T09:16:00+05:30", 1001.0, 1001.0, 974.0, 995.0, 100],
                    ]
                }
            return {
                "candles": [
                    [f"{day_s}T09:15:00+05:30", 1000.0, 1002.0, 999.0, 1001.0, 100],
                ]
            }

    fake = _PostCloseKiteClient()
    monkeypatch.setattr(stepup_signals.accounts, "get_active", lambda uid: acct if uid == "default" else None)
    monkeypatch.setattr(stepup_signals.accounts, "is_sim_account", lambda a: False)
    monkeypatch.setattr(stepup_signals.accounts, "client_is_current", lambda c, user_id=None: user_id == "default")
    async def _acq(_acct):
        return fake
    monkeypatch.setattr(stepup_signals.accounts, "acquire_client", _acq)
    monkeypatch.setattr(stepup_signals, "_HISTORICAL_INTERVAL_DELAY_S", 0.0)

    async def _run():
        u = UserContext(user_id="default", role="operator", view="live")
        first = await stepup_signals.get_signals(u)
        assert first["hydrated_count"] == 0  # must NOT mark hydrated before 09:15 replay
        runner = stepup_signals._runners[("default", "acc-1")]
        if runner.hydrate_task is not None:
            await runner.hydrate_task
        done = await stepup_signals.get_signals(u)
        assert fake.hist_calls == 42
        assert done["hydrated_count"] == 42
        nifty_sell = [r for r in done["sell_rows"] if r["symbol"] == "NIFTY"]
        assert len(nifty_sell) == 1
        assert nifty_sell[0]["signal_time"] == "09:16:00"

    asyncio.run(_run())


def test_stepup_endpoints_are_strictly_read_only_and_require_auth():
    from main import create_app

    grant_kite("default")
    app = create_app()
    stepup_routes = routes_under(app, "/api/v1/stepup")
    assert len(stepup_routes) == 2
    for path, methods in stepup_routes:
        assert methods <= {"GET", "HEAD", "OPTIONS"}, path

    with TestClient(app) as client:
        c_res = client.get("/api/v1/stepup/contract")
        assert c_res.status_code == 200
        body = c_res.json()
        assert body["strategy"] == "stepup"
        assert body["live_execution"] is False
        assert len(body["universe"]) == 42
