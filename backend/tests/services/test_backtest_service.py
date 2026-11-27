"""Exercise the endpoint's orchestration with the real SuperTrend replay engine."""
import json
import math

import pytest

from app.engines.sterling_kite_engine.schemas import BacktestRequest
from app.schemas.market import Candle
from app.services.kite_engine import backtest_service as service


@pytest.mark.parametrize("mode, expected", [
    ("synthetic", ["synthetic"]), ("real", ["real"]), ("both", ["synthetic", "real"]),
])
async def test_requested_modes_execute_and_serialize(monkeypatch, mode, expected):
    async def underlying(_client, _symbol):
        return 111, "NIFTY 50", "NFO"

    async def option(_client, _symbol):
        return 222, "NFO", "2026-12-31", 50, 0.05

    class Client:
        calls = []

        async def get_candles(self, instrument, timeframe, count):
            self.calls.append((instrument.zerodha_token, timeframe, count))
            base = 22_000 if instrument.zerodha_token == 111 else 100
            return [Candle(
                timestamp_ms=1_700_000_000_000 + i * 3_600_000,
                open=base + i * 0.1 + math.sin(i / 8) * 5,
                high=base + i * 0.1 + math.sin(i / 8) * 5 + 2,
                low=base + i * 0.1 + math.sin(i / 8) * 5 - 2,
                close=base + i * 0.1 + math.sin(i / 8) * 5 + 0.2,
                volume=1000,
            ) for i in range(160)]

    monkeypatch.setattr(service, "_resolve_underlying_token", underlying)
    monkeypatch.setattr(service, "_resolve_option_token", option)
    client = Client()
    result = await service.run_backtest(client, BacktestRequest(
        symbol="NIFTY 50", option_symbol="NIFTY26DEC25000CE", data_mode=mode, lookback_bars=160,
    ))
    assert [run["mode"] for run in result["runs"]] == expected
    assert len(client.calls) == len(expected)
    assert all(tf == "1H" and count == 160 for _, tf, count in client.calls)
    assert all(run["equity_curve"] and run["stats"] for run in result["runs"])
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("horizon,minutes,interval", [
    ("ultra_scalping", 1, "1m"),
    ("scalping", 1, "1m"), ("scalping", 3, "3m"), ("scalping", 5, "5m"),
    ("intraday", 5, "5m"), ("intraday", 15, "15m"), ("intraday", 30, "30m"),
    ("overnight", 30, "30m"), ("overnight", 60, "1H"),
    ("swing", 60, "1H"),
])
async def test_horizon_requests_exact_interval(monkeypatch, horizon, minutes, interval):
    async def resolve(client, symbol):
        return 111, "NIFTY 50", "NFO"
    monkeypatch.setattr(service, "_resolve_underlying_token", resolve)
    calls = []
    class Client:
        async def get_candles(self, instrument, resolution, count):
            calls.append(resolution)
            return []
    result = await service.run_backtest(Client(), BacktestRequest(
        symbol="NIFTY 50", data_mode="synthetic", horizon_mode=horizon,
        signal_timeframe_minutes=minutes))
    assert calls == [interval]
    assert result["horizon_mode"] == horizon
    assert result["signal_timeframe_minutes"] == minutes
    assert result["replay_scope"] == "policy_constrained_signal_research"
    assert not result["runs"]


@pytest.mark.parametrize("horizon,minutes", [("swing", 1), ("intraday", 60), ("ultra_scalping", 5)])
def test_invalid_mode_interval_refused(horizon, minutes):
    with pytest.raises(ValueError):
        BacktestRequest(symbol="NIFTY 50", horizon_mode=horizon, signal_timeframe_minutes=minutes)


async def test_both_without_option_identity_never_fetches_proxy(monkeypatch):
    async def underlying(client, symbol):
        return None
    async def option(client, symbol):
        pytest.fail("Missing exact option must not be inferred from the underlying")
    monkeypatch.setattr(service, "_resolve_underlying_token", underlying)
    monkeypatch.setattr(service, "_resolve_option_token", option)
    result = await service.run_backtest(object(), BacktestRequest(symbol="NIFTY 50", data_mode="both"))
    assert not result["runs"]
    assert result["bs_vs_real_drift_pct"] is None
    assert any("missing option symbol" in note for note in result["notes"])


@pytest.mark.parametrize("rows,expected", [
    ([dict(tradingsymbol="TESTCE", exchange="NFO", instrument_type="CE", instrument_token=123,
           expiry="2026-12-31",lot_size=50,tick_size=0.05)], (123, "NFO", "2026-12-31",50,0.05)),
    ([dict(tradingsymbol="TESTCE", exchange="NFO", instrument_type="CE", instrument_token=123)], None),
    ([dict(tradingsymbol="TESTCE", exchange="NFO", instrument_type="FUT", instrument_token=123)], None),
    ([dict(tradingsymbol="TESTCE", exchange="NFO", instrument_type="CE", instrument_token=123,expiry="2026-12-31",lot_size=50,tick_size=0.05),
      dict(tradingsymbol="TESTCE", exchange="BFO", instrument_type="CE", instrument_token=456,expiry="2026-12-31",lot_size=50,tick_size=0.05)], None),
    ([dict(tradingsymbol="OTHERCE", exchange="NFO", instrument_type="CE", instrument_token=123)], None),
])
async def test_exact_option_identity(rows, expected):
    class Client:
        async def search_instruments(self, symbol, exchange, limit):
            return [row for row in rows if row["exchange"] == exchange]
    assert await service._resolve_option_token(Client(), "TESTCE") == expected


@pytest.mark.parametrize("field,value",[("qty",True),("qty",1.5),("qty",0),("starting_capital",float("nan")),
    ("iv",float("inf")),("dte_days",0),("slippage_pct",-1),("brokerage_per_order",float("inf"))])
def test_native_request_refuses_invalid_economic_inputs(field,value):
    with pytest.raises(ValueError):
        BacktestRequest(symbol="NIFTY 50",**{field:value})


async def test_native_real_replay_requires_one_actual_listed_lot(monkeypatch):
    async def resolve(client,symbol):
        return 222,"NFO","2026-12-31",65,0.05
    monkeypatch.setattr(service,"_resolve_option_token",resolve)
    class Client:
        async def get_candles(self,*args):
            pytest.fail("Invalid lot must not enter replay")
    result=await service.run_backtest(Client(),BacktestRequest(symbol="TESTCE",data_mode="real",qty=50))
    assert result["runs"]==[]
    assert any("one listed lot is 65 units" in note for note in result["notes"])
