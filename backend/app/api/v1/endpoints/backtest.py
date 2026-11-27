"""Unified backtesting for Indian indices and equities."""
from typing import Any, Dict, List, Tuple

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.auth import UserContext, get_current_user
from app.core.logging import get_logger
from app.schemas.backtest import UnifiedBacktestRequest, UnifiedBacktestResult, UnifiedWalkForwardRequest
from app.services.market_data.replay_history import IST, KITE_INTERVALS, historical_now, validate_history

log = get_logger(__name__)
router = APIRouter(prefix="/backtest", tags=["backtest"])

# ── Provider-backed history and explicitly qualified research replay ────────────

@router.get("/unified/strategies")
async def get_unified_strategies() -> List[Dict[str, Any]]:
    """Returns list of supported strategies with descriptions and default parameters."""
    return [
        {
            "id": "adaptive_edge",
            "name": "Adaptive Edge",
            "category": "Microstructure & Order Flow",
            "description": "Research proxy: rolling price-range breakout, session VWAP or EMA fallback, and volume/ATR expansion. Not order-flow or live-strategy parity.",
            "default_timeframe": "5m",
            "default_stop_points": 40.0,
            "default_target_points": 80.0,
            "default_trail_points": 25.0,
        },
        {
            "id": "supertrend",
            "name": "SuperTrend (two-indicator research proxy)",
            "category": "Trend Following",
            "description": "Research proxy: two SuperTrend directions and EMA50 on the selected candle interval. Not the live multi-timeframe strategy.",
            "default_timeframe": "5m",
            "default_stop_points": 50.0,
            "default_target_points": 100.0,
            "default_trail_points": 30.0,
        },
        {
            "id": "navigator",
            "name": "Value-Flow Navigator",
            "category": "Volatility & Range Expansion",
            "description": "Research proxy: Bollinger/Keltner expansion breakout; no verified gamma-wall or anchored-VWAP inputs.",
            "default_timeframe": "15m",
            "default_stop_points": 60.0,
            "default_target_points": 120.0,
            "default_trail_points": 35.0,
        },
        {
            "id": "directional",
            "name": "Directional Momentum Scalper",
            "category": "Momentum & Breakouts",
            "description": "Research proxy: prior rolling range breakout with observed volume surge or ATR range fallback.",
            "default_timeframe": "5m",
            "default_stop_points": 35.0,
            "default_target_points": 70.0,
            "default_trail_points": 20.0,
        },
        {
            "id": "mean_reversion",
            "name": "Mean Reversion / SMC",
            "category": "Liquidity Sweeps & Fades",
            "description": "Research proxy: Bollinger-band touch with RSI extreme and reversal slope; no verified liquidity or divergence model.",
            "default_timeframe": "5m",
            "default_stop_points": 30.0,
            "default_target_points": 60.0,
            "default_trail_points": 15.0,
        },
        {
            "id": "ema_trend", "name": "10/21 EMA + Supertrend",
            "category": "Selected Instrument Trend Following",
            "description": "Original Daily/Weekly EMA lifecycle with quarter exits, add-backs and estimated costs. Research only.",
            "default_timeframe": "day", "default_stop_points": 0.0,
            "default_target_points": 0.0, "default_trail_points": 0.0,
            "result_format": "EMA_TREND_LIFECYCLE_V1",
            "supported_contract_types": ["spot","future","option","auto"],
        },
    ]


@router.get("/unified/presets")
async def get_unified_presets() -> List[Dict[str, Any]]:
    """Returns recommended backtesting presets for major Indian indices and equities."""
    return [
        {
            "name": "NIFTY 50 • Adaptive Edge Intraday",
            "strategy": "adaptive_edge",
            "symbol": "NIFTY 50",
            "timeframe": "5m",
            "lookback_days": 30,
            "lot_size": 25,
            "num_lots": 2,
            "starting_capital": 150000.0,
            "stop_points": 40.0,
            "target_points": 80.0,
            "trail_points": 25.0,
            "slippage_points": 0.5,
        },
        {
            "name": "BANKNIFTY • SuperTrend Trend Scalper",
            "strategy": "supertrend",
            "symbol": "NIFTY BANK",
            "timeframe": "5m",
            "lookback_days": 30,
            "lot_size": 15,
            "num_lots": 2,
            "starting_capital": 200000.0,
            "stop_points": 80.0,
            "target_points": 160.0,
            "trail_points": 40.0,
            "slippage_points": 1.0,
        },
        {
            "name": "FINNIFTY • Navigator Volatility Squeeze",
            "strategy": "navigator",
            "symbol": "NIFTY FIN SERVICE",
            "timeframe": "15m",
            "lookback_days": 45,
            "lot_size": 25,
            "num_lots": 2,
            "starting_capital": 150000.0,
            "stop_points": 35.0,
            "target_points": 70.0,
            "trail_points": 20.0,
            "slippage_points": 0.5,
        },
        {
            "name": "SENSEX • Momentum VCP Breakouts",
            "strategy": "directional",
            "symbol": "SENSEX",
            "timeframe": "5m",
            "lookback_days": 30,
            "lot_size": 10,
            "num_lots": 2,
            "starting_capital": 250000.0,
            "stop_points": 120.0,
            "target_points": 240.0,
            "trail_points": 60.0,
            "slippage_points": 2.0,
        },
    ]


# Supported exact Kite historical instruments. Unknown symbols must fail closed.
_KITE_HISTORY_TOKENS = {
    "NIFTY 50": 256265,
    "NIFTY": 256265,
    "NIFTY BANK": 260105,
    "BANKNIFTY": 260105,
    "NIFTY FIN SERVICE": 257801,
    "FINNIFTY": 257801,
    "SENSEX": 265,
    "RELIANCE": 738561,
    "HDFCBANK": 341249,
    "INFY": 408065,
    "ICICIBANK": 1270529,
    "TCS": 2953215,
}


def _candle_symbol(body: UnifiedBacktestRequest) -> str:
    """Resolve exact Kite history identity; never substitute another instrument."""
    sym = body.symbol.strip().upper()
    if sym not in _KITE_HISTORY_TOKENS:
        raise HTTPException(
            status_code=422,
            detail="INSTRUMENT_HISTORY_UNSUPPORTED: exact Kite history token not configured for the requested symbol",
        )
    return sym


def _history_owner(user: UserContext) -> str:
    """Resolve the authenticated owner, never an ambient/default credential."""
    uid = user.owner_uid if getattr(user, "view", "") == "simulation" else user.user_id
    if not uid:
        raise HTTPException(status_code=401, detail="Authenticated history owner required")
    return uid


async def _history_kite_client(user: UserContext):
    # This existing provider permits only the owner's real, connected account.
    # It is used for historical market data, never for order submission.
    from app.services.exchanges.kite.accounts import owner_live_client_provider
    return await owner_live_client_provider(_history_owner(user))()


async def _load_backtest_candles(
    body: UnifiedBacktestRequest,
    user: UserContext,
) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch verified provider candles or fail closed. No synthetic or proxy data."""
    from datetime import datetime, time, timedelta

    if body.instrument_scope != "single" or body.scan_all_stocks:
        raise HTTPException(
            status_code=422,
            detail="MULTI_INSTRUMENT_BACKTEST_UNAVAILABLE: use a single exact instrument",
        )

    sym = body.symbol.strip().upper()
    data_provider = body.data_source.lower()
    if data_provider not in {"kite", "auto", "truedata"}:
        raise HTTPException(status_code=422, detail="UNSUPPORTED_HISTORICAL_PROVIDER")

    # The historical Kite API cannot resolve a symbol without a known exact token.
    # Never silently fetch NIFTY 50 on behalf of an unrelated stock or universe label.
    if data_provider in {"kite", "auto"}:
        _candle_symbol(body)

    candles: List[Dict[str, Any]] = []
    resolved_source = "ZERODHA_KITE" if data_provider != "truedata" else "TRUEDATA_V2.6"

    owner = _history_owner(user)
    as_of = historical_now()
    if data_provider == "truedata":
        # The former "-I" aliases are continuous futures, not the requested
        # cash indices. Until exact provider metadata is available, refuse them.
        if sym in {"NIFTY", "NIFTY 50", "BANKNIFTY", "NIFTY BANK",
                   "FINNIFTY", "NIFTY FIN SERVICE"}:
            raise HTTPException(status_code=422, detail="TRUEDATA_INDEX_IDENTITY_UNVERIFIED")
        _candle_symbol(body)
        try:
            from app.services.providers import truedata as truedata_service
            from app.services.market_data.truedata import TrueDataHistoricalClient

            acct = truedata_service.get_active(owner)
            if acct and acct.username and acct.password:
                client = TrueDataHistoricalClient(username=acct.username, password=acct.password)
                tf_map = {
                    "1m": "1min", "3m": "3min", "5m": "5min",
                    "15m": "15min", "30m": "30min", "1h": "60min",
                }
                if body.timeframe not in tf_map:
                    raise HTTPException(status_code=422, detail="UNSUPPORTED_HISTORICAL_TIMEFRAME")
                window_start = datetime.combine(
                    (as_of - timedelta(days=body.lookback_days + 3)).date(), time(9, 15), IST)
                window_end = min(as_of, datetime.combine(as_of.date(), time(15, 30), IST))
                bars = await client.get_bars(
                    sym,
                    start=window_start.strftime("%y%m%d%H%M%S"),
                    end=window_end.strftime("%y%m%d%H%M%S"),
                    interval=tf_map[body.timeframe],
                )
                if isinstance(bars, list):
                    candles = bars
        except HTTPException:
            raise
        except Exception as exc:
            log.warning("TrueData history lookup failed (%s)", type(exc).__name__)
    else:
        try:
            kite_client = await _history_kite_client(user)
        except HTTPException:
            raise
        except Exception as exc:
            log.warning("Owner Kite history unavailable (%s)", type(exc).__name__)
            kite_client = None
        if kite_client is not None:
            try:
                if body.timeframe not in KITE_INTERVALS:
                    raise HTTPException(status_code=422, detail="UNSUPPORTED_HISTORICAL_TIMEFRAME")
                kite_interval, _ = KITE_INTERVALS[body.timeframe]
                window_start = (as_of - timedelta(days=body.lookback_days + 5)).replace(
                    hour=0, minute=0, second=0)
                window_end = as_of
                payload = await kite_client.get_historical(
                    _KITE_HISTORY_TOKENS[sym],
                    kite_interval,
                    window_start.strftime("%Y-%m-%d %H:%M:%S"),
                    window_end.strftime("%Y-%m-%d %H:%M:%S"),
                )
                # KiteClient returns {"candles": [[timestamp, O, H, L, C, V], ...]}.
                # Reject malformed payloads rather than accepting a partial price series.
                rows = payload.get("candles") if isinstance(payload, dict) else None
                if isinstance(rows, list):
                    if any(not isinstance(row, (list, tuple)) or len(row) < 6 for row in rows):
                        raise HTTPException(status_code=503, detail="INVALID_HISTORICAL_CANDLE")
                    candles = [
                        dict(zip(("timestamp", "open", "high", "low", "close", "volume"), row[:6]))
                        for row in rows
                    ]
            except HTTPException:
                raise
            except Exception as exc:
                log.warning("Kite history lookup failed (%s)", type(exc).__name__)

    if len(candles) < 20:
        # Synthetic fixtures are permitted in unit tests of the engine only.
        # This API must never present simulated bars as historical performance.
        raise HTTPException(
            status_code=503,
            detail="HISTORICAL_DATA_UNAVAILABLE: provider returned fewer than 20 real bars or could not be reached",
        )
    return validate_history(
        candles, provider=data_provider, symbol=sym, timeframe=body.timeframe,
        window_start=window_start, window_end=window_end, as_of=as_of,
    ), resolved_source


async def _sized_replay_request(
    body: UnifiedBacktestRequest, user: UserContext,
) -> tuple[UnifiedBacktestRequest, Dict[str, int]]:
    # Today's derivatives dump cannot attest a historical contract's lot size.
    # Preserve identity and size from dated research assumptions in the engine.
    sized = body.symbol.strip().upper()
    run_req = body if sized == body.symbol else body.model_copy(update={"symbol": sized})
    return run_req, {}


@router.post("/unified/run")
async def run_unified_backtest_endpoint(
    body: UnifiedBacktestRequest,
    request: Request,
    _user: UserContext = Depends(get_current_user),
) -> UnifiedBacktestResult | Dict[str, Any]:
    """Runs a qualified research replay after authenticated provider history validation."""
    from app.core.rate_limit import check_backtest
    check_backtest(request)

    from app.engines.backtest.unified_engine import (
        AdaptiveEdgeConfigError, LotSizeUnavailable, ReplayObservationUnavailable, run_unified_backtest,
    )

    known = {"adaptive_edge", "supertrend", "navigator", "directional", "mean_reversion", "ema_trend"}
    if body.strategy not in known:
        raise HTTPException(status_code=422, detail="Unsupported strategy; no EMA fallback is permitted")
    if body.strategy == "ema_trend":
        return await _run_ema_trend_backtest(body, _user)

    candles, resolved_source = await _load_backtest_candles(body, _user)
    run_req, master = await _sized_replay_request(body, _user)
    try:
        result = run_unified_backtest(candles=candles, req=run_req, data_source_label=resolved_source,
                                      master_lot_sizes=master)
        return result
    except ReplayObservationUnavailable:
        raise HTTPException(status_code=503, detail="HISTORICAL_EXECUTION_OBSERVATION_UNAVAILABLE") from None
    except (AdaptiveEdgeConfigError, LotSizeUnavailable) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        log.warning("Backtest calculation failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Backtest calculation failed") from None


async def _run_ema_trend_backtest(body: UnifiedBacktestRequest, user: UserContext) -> dict:
    """Dedicated lifecycle dispatcher. Never reaches the legacy synthetic fallback."""
    from datetime import datetime, timedelta
    from decimal import Decimal
    from app.engines.ema_trend.config import EmaTrendConfig, PROFILES, canonical_mode
    from app.engines.ema_trend.features import IST, aggregate_completed_bars
    from app.engines.ema_trend.backtest import run_replay
    from app.services.ema_trend import scanner

    uid = getattr(user, "user_id", None) or getattr(user, "uid", None)
    if not uid:
        raise HTTPException(status_code=401, detail="Authenticated owner required")
    if (body.contract_type not in {"spot","future","futures","option","options","auto"}
            or body.instrument_scope != "single" or body.scan_all_stocks):
        raise HTTPException(status_code=422, detail="EMA Trend requires a single exact listed instrument")
    if body.data_source != "kite":
        raise HTTPException(status_code=422, detail="EMA Trend requires explicit Kite data; no synthetic/provider fallback")
    try:
        from app.services.ema_trend.original_policy import require_original
        mode = require_original(body.strategy_params.get("mode", "swing"))
        profile = PROFILES[mode]
        expected_tf = {1440: {"day", "D", "1d"}, 60: {"60m", "1h"}, 15: {"15m"}, 3: {"3m"}, 1: {"1m"}}[profile.signal_minutes]
        if body.timeframe not in expected_tf:
            raise ValueError(f"mode {mode} requires timeframe {sorted(expected_tf)}")
        symbol = body.symbol.strip().upper()
        supplied = body.strategy_params.get("config", {})
        cfg = EmaTrendConfig.model_validate({**supplied, "symbols": [symbol], "modes": [mode],
            "allocation_inr": Decimal(str(body.starting_capital)), "execution_mode": "PAPER"})
        client = await scanner.market_client(uid)
        meta = await scanner.equity_metadata(uid, symbol, client=client)
        actual_type="spot" if meta.instrument_type=="EQ" else "future" if meta.instrument_type=="FUT" else "option"
        requested={"futures":"future","options":"option"}.get(body.contract_type,body.contract_type)
        if requested!="auto" and requested!=actual_type:
            raise ValueError("CONTRACT_TYPE_DOES_NOT_MATCH_BROKER_METADATA")
        now = datetime.now(IST)
        bars = await scanner.fetch_bars(client, meta, profile.signal_minutes, now)
        if profile.context_minutes == 10080:
            context = aggregate_completed_bars(bars, 10080, int(now.timestamp()*1000), meta.exchange)
        else:
            context = await scanner.fetch_bars(client, meta, profile.context_minutes, now)
        report = run_replay(symbol, mode, bars, context, cfg, uid=uid,
                            activation_ms=int((now-timedelta(days=body.lookback_days)).timestamp()*1000),instrument_meta={**meta.as_meta(),"instrument_token":meta.token})
        return {"format": "EMA_TREND_LIFECYCLE_V1", "strategy": "ema_trend", "report": report}
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("EMA Trend recorded data unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="EMA Trend recorded data unavailable") from None


@router.post("/adaptive-edge/compare")
async def run_adaptive_edge_comparison_endpoint(
    body: UnifiedBacktestRequest,
    request: Request,
    _user: UserContext = Depends(get_current_user),
) -> Dict[str, Any]:
    """Runs A/B comparative simulation between V1 Legacy Baseline and V2 Production-Hardened."""
    from app.core.rate_limit import check_backtest
    check_backtest(request)

    from app.engines.backtest.unified_engine import (
        AdaptiveEdgeConfigError, LotSizeUnavailable, ReplayObservationUnavailable, run_adaptive_edge_comparison,
    )

    if body.strategy != "adaptive_edge":
        raise HTTPException(status_code=422, detail="Adaptive Edge comparison requires the Adaptive Edge strategy")

    candles, resolved_source = await _load_backtest_candles(body, _user)
    run_req, master = await _sized_replay_request(body, _user)
    try:
        return run_adaptive_edge_comparison(
            candles=candles, req=run_req, data_source_label=resolved_source, master_lot_sizes=master,
        )
    except ReplayObservationUnavailable:
        raise HTTPException(status_code=503, detail="HISTORICAL_EXECUTION_OBSERVATION_UNAVAILABLE") from None
    except (AdaptiveEdgeConfigError, LotSizeUnavailable) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        log.warning("Adaptive Edge comparison failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Adaptive Edge comparison failed") from None



@router.post("/unified/walk-forward")
async def run_unified_walk_forward_endpoint(
    body: UnifiedWalkForwardRequest,
    request: Request,
    user: UserContext = Depends(get_current_user),
) -> Dict[str, Any]:
    """Owner-scoped historical research only; never a promotion authority."""
    from app.core.rate_limit import check_backtest
    from app.engines.backtest.walk_forward import run_supertrend_walk_forward
    from app.engines.backtest import research_registry as registry
    from starlette.concurrency import run_in_threadpool

    check_backtest(request)
    owner = _history_owner(user)
    candles, source = await _load_backtest_candles(body.replay, user)
    experiment_id = None

    def register_exposure(**evidence):
        nonlocal experiment_id
        experiment_id = registry.start(owner, body.replay.symbol, **evidence)

    def evaluate():
        report = run_supertrend_walk_forward(candles, body, data_source_label=source,
                                            register_exposure=register_exposure)
        registry.complete(owner, experiment_id, report)
        report["experiment"] = registry.status(owner, experiment_id)
        return report

    try:
        return await run_in_threadpool(evaluate)
    except Exception as exc:
        if experiment_id:
            try:
                registry.fail(owner, experiment_id)
            except Exception:
                log.exception("Research experiment failure could not be recorded")
        from app.engines.backtest.unified_engine import ReplayObservationUnavailable
        headers = {"X-Sterling-Research-Experiment": experiment_id} if experiment_id else None
        if isinstance(exc, ReplayObservationUnavailable):
            raise HTTPException(status_code=503,
                detail="HISTORICAL_EXECUTION_OBSERVATION_UNAVAILABLE", headers=headers) from None
        if isinstance(exc, ValueError):
            raise HTTPException(status_code=422, detail=str(exc), headers=headers) from exc
        log.warning("Walk-forward calculation failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Walk-forward research unavailable", headers=headers) from None


@router.get("/unified/walk-forward/{experiment_id}")
async def get_unified_walk_forward_status(
    experiment_id: str, user: UserContext = Depends(get_current_user),
) -> Dict[str, Any]:
    from app.engines.backtest import research_registry as registry
    try:
        return registry.status(_history_owner(user), experiment_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Research experiment not found") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Research registry unavailable") from exc
