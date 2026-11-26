"""
API endpoint tests for the Unified Multi-Strategy Backtesting route.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.backtest import router


def _stub_kite(monkeypatch, client):
    from app.services.exchanges.kite import accounts

    def provider(owner):
        async def acquire():
            if client is None:
                raise RuntimeError("test history unavailable")
            return client
        return acquire

    monkeypatch.setattr(accounts, "owner_live_client_provider", provider)


@pytest.fixture(autouse=True)
def _no_real_broker(monkeypatch):
    from datetime import datetime
    from app.api.v1.endpoints import backtest
    from app.services.market_data.replay_history import IST

    _stub_kite(monkeypatch, None)
    monkeypatch.setattr(backtest, "historical_now",
                        lambda: datetime(2026, 11, 25, 15, 30, tzinfo=IST))


def get_client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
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
    # Two ordinary sessions; never create overnight or post-close fixture bars.
    for i in range(120):
        price = 24500.0 + (i % 13) * 1.5 + i * 0.3
        candles.append({
            "timestamp": (start + timedelta(days=i // 60, minutes=5 * (i % 60))).isoformat(),
            "open": round(price, 2),
            "high": round(price + 8, 2),
            "low": round(price - 6, 2),
            "close": round(price + (2 if i % 2 else -1), 2),
            "volume": 10000 + i * 40,
        })
    return candles


def test_unified_kite_source_with_explicit_stub_provider(monkeypatch):
    client = get_client()

    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            assert token == 256265
            assert interval == "5minute"
            return {"candles": [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")] for r in _history_bars()]}

    _stub_kite(monkeypatch, FakeKite())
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
            assert symbol == "RELIANCE"
            assert interval == "5min"
            return _history_bars()

    def own_account(user):
        assert user == "alice"
        return SimpleNamespace(username="test-account", password="test-only-secret")

    monkeypatch.setattr(provider, "get_active", own_account)
    monkeypatch.setattr(history_module, "TrueDataHistoricalClient", FakeTrueDataHistoricalClient)
    client = get_client()
    from app.core.auth import get_current_user
    client.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id="alice")
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "adaptive_edge",
        "symbol": "RELIANCE",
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
    assert data["symbol"] == "RELIANCE"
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
        "strategy": "supertrend", "symbol": "RELIANCE",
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


def test_unified_does_not_substitute_nifty_for_unknown_stock(monkeypatch):
    client = get_client()

    class ForbiddenKite:
        async def get_historical(self, **kwargs):
            raise AssertionError("unsupported symbol unexpectedly accessed Kite")

    _stub_kite(monkeypatch, ForbiddenKite())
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


def test_run_adaptive_edge_compare_endpoint_with_stub_market_history(monkeypatch):
    client = get_client()

    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            assert token == 256265
            return {"candles": [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")] for r in _history_bars()]}

    _stub_kite(monkeypatch, FakeKite())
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
                "profit_factor_v2", "max_drawdown_reduction_pct", "trade_count_delta"):
        assert key in cmp


def test_adaptive_edge_comparison_rejects_provider_outage():
    response = get_client().post("/api/v1/backtest/adaptive-edge/compare", json={
        "strategy": "adaptive_edge", "symbol": "NIFTY 50",
        "data_source": "kite", "lot_size": 65,
    })
    assert response.status_code == 503
    assert "HISTORICAL_DATA_UNAVAILABLE" in response.json()["detail"]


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




def test_kite_malformed_history_rejected_without_metrics(monkeypatch):
    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            rows = [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")]
                    for r in _history_bars()]
            rows[10] = rows[10][:5]
            return {"candles": rows}

    client = get_client()
    _stub_kite(monkeypatch, FakeKite())
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite", "lot_size": 65})
    assert response.status_code == 503, response.text
    assert response.json()["detail"] == "INVALID_HISTORICAL_CANDLE"
    assert "metrics" not in response.json()


def test_kite_duplicate_history_rejected_without_metrics(monkeypatch):
    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            rows = [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")]
                    for r in _history_bars()]
            rows[10][0] = rows[9][0]
            return {"candles": rows}

    client = get_client()
    _stub_kite(monkeypatch, FakeKite())
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite", "lot_size": 65})
    assert response.status_code == 503, response.text
    assert response.json()["detail"] == "INVALID_HISTORICAL_CANDLE"


@pytest.mark.parametrize("view,uid,owner_uid,expected", [
    ("", "alice", "", "alice"),
    ("simulation", "virtual-alice", "alice", "alice"),
])
def test_kite_history_uses_authenticated_owner_not_global_client(monkeypatch, view, uid, owner_uid, expected):
    from types import SimpleNamespace
    from app.core.auth import get_current_user
    from app.services.exchanges.kite import accounts

    seen = []

    def provider(owner):
        seen.append(owner)
        async def acquire():
            raise RuntimeError("no connected history account")
        return acquire

    monkeypatch.setattr(accounts, "owner_live_client_provider", provider)
    client = get_client()
    client.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        user_id=uid, view=view, owner_uid=owner_uid)
    client.app.state.kite_client = object()  # Must not be used as a fallback.
    res = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite", "lot_size": 65})
    assert res.status_code == 503, res.text
    assert seen == [expected]
    assert "metrics" not in res.json()


def test_truedata_refuses_unverified_index_identity_before_provider_access(monkeypatch):
    from app.services.providers import truedata as provider

    def forbidden(*args):
        pytest.fail("unverified index accessed TrueData credentials")

    monkeypatch.setattr(provider, "get_active", forbidden)
    res = get_client().post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY BANK", "data_source": "truedata", "lot_size": 30})
    assert res.status_code == 422
    assert res.json()["detail"] == "TRUEDATA_INDEX_IDENTITY_UNVERIFIED"


def test_adaptive_edge_comparison_binds_strategy_before_loading_market_data(monkeypatch):
    from app.api.v1.endpoints import backtest

    async def forbidden(*args):
        raise AssertionError("a wrong strategy must not reach the data loader")

    monkeypatch.setattr(backtest, "_load_backtest_candles", forbidden)
    response = get_client().post("/api/v1/backtest/adaptive-edge/compare", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "lot_size": 65,
    })
    assert response.status_code == 422, response.text
    assert "requires the Adaptive Edge strategy" in response.json()["detail"]


@pytest.mark.parametrize("shift,expected", [
    (-60, "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"),
    (10, "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"),
])
def test_owner_scoped_loader_rejects_wrong_history_window(monkeypatch, shift, expected):
    from datetime import datetime, timedelta

    class FakeKite:
        async def get_historical(self, token, interval, frm, to):
            assert token == 256265
            assert interval == "5minute"
            assert to == "2026-11-25 15:30:00"
            assert frm == "2026-11-13 00:00:00"
            rows = _history_bars()
            for row in rows:
                row["timestamp"] = (datetime.fromisoformat(row["timestamp"])
                                    + timedelta(days=shift)).isoformat()
            return {"candles": [[r[k] for k in ("timestamp", "open", "high", "low", "close", "volume")]
                                for r in rows]}

    _stub_kite(monkeypatch, FakeKite())
    response = get_client().post("/api/v1/backtest/unified/run", json={
        "strategy": "supertrend", "symbol": "NIFTY 50", "data_source": "kite",
        "timeframe": "5m", "lookback_days": 7, "lot_size": 65})
    assert response.status_code == 503, response.text
    assert response.json()["detail"] == expected
    assert "metrics" not in response.json()


def test_ema_rejects_all_stock_flag_before_market_access(monkeypatch):
    from types import SimpleNamespace
    from app.core.auth import get_current_user
    from app.services.ema_trend import scanner

    async def forbidden(*args, **kwargs):
        pytest.fail("unsupported universe request accessed market data")

    monkeypatch.setattr(scanner, "market_client", forbidden)
    client = get_client()
    client.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id="alice")
    response = client.post("/api/v1/backtest/unified/run", json={
        "strategy": "ema_trend", "symbol": "NSE:TCS", "contract_type": "spot",
        "instrument_scope": "single", "scan_all_stocks": True,
        "data_source": "kite", "timeframe": "day",
    })
    assert response.status_code == 422
    assert "single exact listed instrument" in response.json()["detail"]


def test_generic_research_catalog_discloses_proxy_not_live_strategy():
    response = get_client().get("/api/v1/backtest/unified/strategies")
    assert response.status_code == 200
    descriptors = {row["id"]: row for row in response.json()}
    for strategy in ("adaptive_edge", "supertrend", "navigator", "directional", "mean_reversion"):
        assert descriptors[strategy]["description"].startswith("Research proxy:")


@pytest.mark.parametrize('route',['unified/run','adaptive-edge/compare'])
def test_missing_replay_execution_observation_is_typed_unavailable(monkeypatch,route):
    import pandas as pd
    from app.api.v1.endpoints import backtest as endpoint
    from app.engines.backtest import unified_engine as engine
    dates=list(pd.date_range('2026-05-04 13:00',periods=20,freq='5min'))+list(pd.date_range('2026-05-04 14:50',periods=5,freq='5min'))
    bars=[dict(timestamp=t.isoformat(),open=100.,high=101.,low=99.,close=100.,volume=1000.) for t in dates]
    async def history(*_):return bars,'TEST_FIXTURE'
    monkeypatch.setattr(endpoint,'_load_backtest_candles',history)
    monkeypatch.setattr(engine,'generate_strategy_signals',lambda f,*_: (pd.Series(f.index==0),pd.Series(False,index=f.index)))
    response=get_client().post('/api/v1/backtest/'+route,json={
        'strategy':'adaptive_edge','symbol':'NIFTY 50','lot_size':1,'dynamic_mode':False,
        'stop_points':20.,'target_points':20.,'session_cutoff_hour':14,'session_cutoff_min':45,
        'strategy_params':{'strategy_version':'v1_baseline'}})
    assert response.status_code==503,response.text
    assert response.json()['detail']=='HISTORICAL_EXECUTION_OBSERVATION_UNAVAILABLE'
    assert 'metrics' not in response.json()


@pytest.mark.parametrize('timeframe',['day','mtf_confluence','unrecognised'])
def test_generic_unsupported_timeframe_refused_before_history(monkeypatch,timeframe):
    from app.api.v1.endpoints import backtest as endpoint
    async def forbidden(*_):raise AssertionError('unsupported timeframe reached market access')
    monkeypatch.setattr(endpoint,'_load_backtest_candles',forbidden)
    response=get_client().post('/api/v1/backtest/unified/run',json={'strategy':'supertrend','timeframe':timeframe})
    assert response.status_code==422,response.text


def test_walk_forward_missing_observation_remains_a_failed_owner_bound_exposure(monkeypatch):
    from uuid import uuid4
    from app.api.v1.endpoints import backtest as endpoint
    from app.engines.backtest import walk_forward, research_registry as registry
    from app.engines.backtest.unified_engine import ReplayObservationUnavailable
    from app.services import db
    assert db.init()
    owner=uuid4().hex
    async def history(*_):return [],'TEST_FIXTURE'
    def fail_after_registration(candles,body,**kwargs):
        kwargs['register_exposure'](plan_hash='a'*64,data_hash='b'*64,
            start='2026-05-04',end='2026-05-08',holdout_dates=['2026-05-08'])
        raise ReplayObservationUnavailable('Missing cutoff observation for open replay position')
    monkeypatch.setattr(endpoint,'_load_backtest_candles',history)
    monkeypatch.setattr(walk_forward,'run_supertrend_walk_forward',fail_after_registration)
    body=dict(replay=dict(strategy='supertrend',symbol='NIFTY',timeframe='5m',lot_size=1),
        candidates=[dict(period1=10,mult1=1.5)],warmup_sessions=1,validation_sessions=1,
        embargo_sessions=1,holdout_sessions=1,folds=1,min_validation_trades=1)
    client=get_client();response=client.post('/api/v1/backtest/unified/walk-forward',json=body,headers={'X-User-Id':owner})
    assert response.status_code==503,response.text
    assert response.json()['detail']=='HISTORICAL_EXECUTION_OBSERVATION_UNAVAILABLE'
    experiment=response.headers['X-Sterling-Research-Experiment']
    saved=registry.status(owner,experiment)
    assert saved['state']=='FAILED' and not saved['promotion_authorized']
    readback=client.get('/api/v1/backtest/unified/walk-forward/'+experiment,headers={'X-User-Id':owner})
    assert readback.status_code==200 and readback.json()['state']=='FAILED'
    other=client.get('/api/v1/backtest/unified/walk-forward/'+experiment,headers={'X-User-Id':uuid4().hex})
    assert other.status_code==404
