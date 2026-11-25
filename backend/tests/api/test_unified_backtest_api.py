"""
API endpoint tests for the Unified Multi-Strategy Backtesting route.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import backtest
from app.core.auth import UserContext, get_current_user


@pytest.fixture(autouse=True)
def history_clock(monkeypatch):
    as_of = datetime(2026, 11, 25, 16, tzinfo=ZoneInfo("Asia/Kolkata"))
    monkeypatch.setattr(backtest, "_historical_now", lambda: as_of)


def get_client() -> TestClient:
    app = FastAPI()
    app.include_router(backtest.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: UserContext(
        user_id="test-backtest-owner", username="test-backtest-owner", role="user"
    )
    return TestClient(app)


def test_get_unified_strategies():
    client = get_client()
    res = client.get("/api/v1/backtest/unified/strategies")
    assert res.status_code == 200
    strategies = res.json()
    assert len(strategies) == 6
    ids = [s["id"] for s in strategies]
    assert "adaptive_edge" in ids
    assert "supertrend" in ids
    assert "navigator" in ids
    assert "directional" in ids
    assert "mean_reversion" in ids
    assert "ema_trend" in ids
    ema = next(s for s in strategies if s["id"] == "ema_trend")
    assert ema["result_format"] == "EMA_TREND_LIFECYCLE_V1"
    assert ema["supported_contract_types"] == ["spot","future","option","auto"]


def test_get_unified_presets():
    client = get_client()
    res = client.get("/api/v1/backtest/unified/presets")
    assert res.status_code == 200
    presets = res.json()
    assert len(presets) >= 4


def _history_bars():
    """Synthetic **unit-test fixture**, never presented as real market history."""
    from datetime import datetime, timedelta

    start = datetime(2026, 11, 19, 9, 15)
    candles = []
    for i in range(60):
        price = 24500.0 + (i % 13) * 1.5 + i * 0.3
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": round(price, 2),
            "high": round(price + 8, 2),
            "low": round(price - 6, 2),
            "close": round(price + (2 if i % 2 else -1), 2),
            "volume": 10000 + i * 40,
        })
    return candles


def test_unified_kite_source_with_explicit_stub_provider():
    client = get_client()

    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            assert token == 256265
            assert interval == "5minute"
            return {"candles": [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")] for r in _history_bars()]}

    client.app.state.kite_client = FakeKite()
    payload = {
        "strategy": "supertrend",
        "symbol": "NIFTY 50",
        "data_source": "kite",
        "timeframe": "5m",
        "lookback_days": 7,
        "starting_capital": 100000.0,
        "lot_size": 65,
        "num_lots": 1,
        "stop_points": 40.0,
        "target_points": 80.0,
    }
    response = client.post("/api/v1/backtest/unified/run", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["strategy"] == "supertrend"
    assert data["symbol"] == "NIFTY 50"
    assert data["data_source"] == "ZERODHA_KITE"
    assert "metrics" in data and "equity_curve" in data and "trades" in data
    assert data["starting_capital"] == 100000.0


def test_unified_truedata_source_with_explicit_stub_provider(monkeypatch):
    from types import SimpleNamespace
    from app.services.providers import truedata as provider
    from app.services.market_data import truedata as history_module

    class FakeTrueDataHistoricalClient:
        def __init__(self, **kwargs):
            assert kwargs["username"] == "test-account"

        async def get_bars(self, symbol, *, start, end, interval):
            assert symbol == "BANKNIFTY"
            assert interval == "5min"
            return _history_bars()

    monkeypatch.setattr(provider, "get_active", lambda user: SimpleNamespace(
        username="test-account", password="test-only-secret",
    ))
    monkeypatch.setattr(history_module, "TrueDataHistoricalClient", FakeTrueDataHistoricalClient)
    client = get_client()
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "adaptive_edge",
        "symbol": "NIFTY BANK",
        "data_source": "truedata",
        "timeframe": "5m",
        "lookback_days": 7,
        "lot_size": 30,
        "starting_capital": 150000.0,
        "num_lots": 2,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["data_source"] == "TRUEDATA_V2.6"
    assert data["symbol"] == "NIFTY BANK"
    assert "metrics" in data and "trades" in data


def test_unified_offline_kite_returns_503_not_synthetic_pnl():
    client = get_client()
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite",
        "lot_size": 65,
    })
    assert response.status_code == 503, response.text
    assert "HISTORICAL_DATA_UNAVAILABLE" in response.json()["detail"]
    assert "metrics" not in response.json()


def test_unified_offline_truedata_returns_503_not_synthetic_pnl(monkeypatch):
    from app.services.providers import truedata as provider
    monkeypatch.setattr(provider, "get_active", lambda user: None)
    response = get_client().post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY BANK",
        "data_source": "truedata", "lot_size": 30,
    })
    assert response.status_code == 503, response.text
    assert "HISTORICAL_DATA_UNAVAILABLE" in response.json()["detail"]


def test_unified_rejects_fake_multi_instrument_run():
    response = get_client().post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "instrument_scope": "indices",
        "symbol": "INDICES (NIFTY 50, NIFTY BANK)", "data_source": "kite",
    })
    assert response.status_code == 422, response.text
    assert "MULTI_INSTRUMENT_BACKTEST_UNAVAILABLE" in response.json()["detail"]


def test_unified_does_not_substitute_nifty_for_unknown_stock():
    client = get_client()

    class ForbiddenKite:
        async def get_historical(self, **kwargs):
            raise AssertionError("unsupported symbol unexpectedly accessed Kite")

    client.app.state.kite_client = ForbiddenKite()
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "SBIN",
        "data_source": "kite", "lot_size": 65,
    })
    assert response.status_code == 422, response.text
    assert "INSTRUMENT_HISTORY_UNSUPPORTED" in response.json()["detail"]


def test_unified_rejects_unsupported_data_source():
    response = get_client().post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50",
        "data_source": "invented", "lot_size": 65,
    })
    assert response.status_code == 422, response.text
    assert "UNSUPPORTED_HISTORICAL_PROVIDER" in response.json()["detail"]


def test_run_adaptive_edge_compare_endpoint_with_stub_market_history():
    client = get_client()

    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            assert token == 256265
            return {"candles": [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")] for r in _history_bars()]}

    client.app.state.kite_client = FakeKite()
    payload = {
        "strategy": "adaptive_edge", "symbol": "NIFTY 50",
        "data_source": "kite", "timeframe": "5m",
        "lookback_days": 10, "starting_capital": 150000.0,
        "lot_size": 65, "num_lots": 2,
    }
    response = client.post("/api/v1/backtest/adaptive-edge/compare", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert "v1" in data and "v2" in data and "comparison" in data
    cmp = data["comparison"]
    for key in ("net_pnl_delta_inr", "win_rate_delta_pct", "profit_factor_v1",
                "profit_factor_v2", "max_drawdown_reduction_pct", "toxic_trades_avoided"):
        assert key in cmp


def test_adaptive_edge_comparison_rejects_provider_outage():
    response = get_client().post("/api/v1/backtest/adaptive-edge/compare", json={
        "strategy": "adaptive_edge", "symbol": "NIFTY 50",
        "data_source": "kite", "lot_size": 65,
    })
    assert response.status_code == 503
    assert "HISTORICAL_DATA_UNAVAILABLE" in response.json()["detail"]


def test_adaptive_edge_comparison_rejects_another_strategy_before_history(monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError("invalid comparison reached the history loader")

    monkeypatch.setattr(backtest, "_load_backtest_candles", forbidden)
    response = get_client().post("/api/v1/backtest/adaptive-edge/compare", json={
        "strategy": "supertrend",
    })
    assert response.status_code == 422
    assert "requires the adaptive_edge strategy" in response.json()["detail"]


def test_unknown_strategy_rejected_before_any_data_loader(monkeypatch):
    from app.api.v1.endpoints import backtest
    async def forbidden(*args,**kwargs):
        raise AssertionError("invalid strategy reached data loader")
    monkeypatch.setattr(backtest,"_load_backtest_candles",forbidden)
    res=get_client().post("/api/v1/backtest/unified/run",json={"strategy":"typo_strategy","symbol":"NIFTY 50"})
    assert res.status_code==422
    assert "no EMA fallback" in res.json()["detail"]


def test_ema_provider_mismatch_rejected_without_legacy_fallback(monkeypatch):
    from types import SimpleNamespace
    from app.core.auth import get_current_user
    from app.api.v1.endpoints import backtest
    from app.services.ema_trend import scanner
    async def forbidden(*args,**kwargs):
        raise AssertionError("EMA invalid request reached market or legacy fallback")
    monkeypatch.setattr(backtest,"_load_backtest_candles",forbidden)
    monkeypatch.setattr(scanner,"market_client",forbidden)
    client=get_client()
    client.app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(user_id="alice")
    response=client.post("/api/v1/backtest/unified/run",json={"strategy":"ema_trend","symbol":"NSE:TCS",
        "contract_type":"spot","instrument_scope":"single","data_source":"truedata","timeframe":"1d"})
    assert response.status_code==422
    assert "no synthetic/provider fallback" in response.json()["detail"]


def test_ema_unified_backtest_rejects_added_modes_before_market_access(monkeypatch):
    from types import SimpleNamespace
    from app.core.auth import get_current_user
    from app.services.ema_trend import scanner
    async def forbidden(*args, **kwargs):
        raise AssertionError('Retired EMA backtest reached market data')
    monkeypatch.setattr(scanner, 'market_client', forbidden)
    client = get_client()
    client.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id='alice')
    for mode, timeframe in [('intraday','15m'), ('scalping','3m'), ('ultra_scalping','1m')]:
        response = client.post('/api/v1/backtest/unified/run', json={'strategy':'ema_trend',
            'symbol':'NSE:INFY', 'instrument_scope':'single', 'contract_type':'spot',
            'data_source':'kite', 'timeframe':timeframe, 'strategy_params':{'mode':mode}})
        assert response.status_code == 422, response.text
        assert 'EMA_ORIGINAL_DAILY_WEEKLY_ONLY' in response.text




def test_kite_malformed_history_rejected_without_metrics():
    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            rows = [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")]
                    for r in _history_bars()]
            rows[10] = rows[10][:5]
            return {"candles": rows}

    client = get_client()
    client.app.state.kite_client = FakeKite()
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite", "lot_size": 65})
    assert response.status_code == 503, response.text
    assert response.json()["detail"] == "INVALID_HISTORICAL_CANDLE"
    assert "metrics" not in response.json()


def test_kite_duplicate_history_rejected_without_metrics():
    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            rows = [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")]
                    for r in _history_bars()]
            rows[10][0] = rows[9][0]
            return {"candles": rows}

    client = get_client()
    client.app.state.kite_client = FakeKite()
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite", "lot_size": 65})
    assert response.status_code == 503, response.text
    assert response.json()["detail"] == "INVALID_HISTORICAL_CANDLE"
