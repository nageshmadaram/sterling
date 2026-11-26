"""Intraday OHLCV research proxies with modelled fills, funding and costs.

The five generic signal variants (Adaptive Edge, SuperTrend, Navigator,
Directional and Mean Reversion) do not establish live-strategy parity. Caller
input is unverified unless its loader supplies a source label. Options use a
premium surrogate, not native executable quotes. Shared dated costs, explicit
open exposure, conservative OHLC execution and conditional block-bootstrap
stress scenarios do not establish authoritative fills or economic acceptance.
"""

from __future__ import annotations

import math
import time
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from pydantic import ValidationError

from app.services import lot_sizes as _lot_sizes
from app.services import snapback_costs_v2 as _v2
from app.services.simulation import charges as _charges
from app.schemas.backtest import (
    AdaptiveEdgeV2ReplayParameters,
    BacktestTradeLog,
    BacktestOpenPosition,
    EquityPoint,
    MonteCarloResult,
    PerformanceMetrics,
    UnifiedBacktestRequest,
    UnifiedBacktestResult,
)


class ReplayObservationUnavailable(ValueError):
    """A required execution observation is absent; never invent a fill."""


class LotSizeUnavailable(ValueError):
    """No lot size for the symbol: not in the instrument master and not a tracked index."""


def _resolve_lot_size(symbol: str, override: Optional[int] = None, *, day: Optional[date] = None,
                      master: Optional[Dict[str, int]] = None) -> Tuple[int, str]:
    """Historical underlying-model sizing; current master is never historical evidence.

    The master argument is retained for compatibility with existing callers.
    """
    if day is None:
        raise LotSizeUnavailable("Historical lot sizing requires an entry date.")
    size, source = _lot_sizes.resolve_historical_lot_size(symbol, day, override=override)
    if not size:
        raise LotSizeUnavailable(
            f"No historical lot-size coverage for {symbol!r} on {day.isoformat()}. "
            "Supply an explicit research lot-size assumption; today's master is not historical evidence.")
    return int(size), source


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period, min_periods=1).mean()


def calculate_supertrend(
    df: pd.DataFrame, period: int = 10, multiplier: float = 3.0
) -> Tuple[pd.Series, pd.Series]:
    hl2 = (df["high"] + df["low"]) / 2.0
    atr = calculate_atr(df, period)
    upperband = hl2 + (multiplier * atr)
    lowerband = hl2 - (multiplier * atr)

    supertrend = [True] * len(df)  # True = Bullish / Lower band active
    st_line = [lowerband.iloc[0] if len(lowerband) > 0 else 0.0] * len(df)

    for i in range(1, len(df)):
        curr_close = df["close"].iloc[i]
        prev_st = st_line[i - 1]
        prev_trend = supertrend[i - 1]

        if prev_trend:  # Currently bullish
            st_line[i] = max(lowerband.iloc[i], prev_st)
            if curr_close < st_line[i]:
                supertrend[i] = False
                st_line[i] = upperband.iloc[i]
            else:
                supertrend[i] = True
        else:  # Currently bearish
            st_line[i] = min(upperband.iloc[i], prev_st)
            if curr_close > st_line[i]:
                supertrend[i] = True
                st_line[i] = lowerband.iloc[i]
            else:
                supertrend[i] = False

    return pd.Series(supertrend, index=df.index), pd.Series(st_line, index=df.index)


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    return 100.0 - (100.0 / (1.0 + rs))


def calculate_bollinger_bands(
    series: pd.Series, period: int = 20, num_std: float = 2.0
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    mid = series.rolling(window=period, min_periods=1).mean()
    std = series.rolling(window=period, min_periods=1).std().fillna(0.0)
    upper = mid + (num_std * std)
    lower = mid - (num_std * std)
    return upper, mid, lower


_SIGNAL_WARMUP_BARS = 15


def _exchange_clock(timestamps: pd.Series) -> pd.Series:
    """Use Kolkata session time for offset-aware bars; legacy naive bars are IST."""
    parsed = pd.to_datetime(timestamps)
    if parsed.dt.tz is not None:
        return parsed.dt.tz_convert("Asia/Kolkata")
    return parsed


class AdaptiveEdgeConfigError(ValueError):
    """Raised when the Adaptive Edge replay configuration is unsupported."""


def _adaptive_edge_version(params: Dict[str, Any]) -> str:
    canonical = params.get("strategy_version")
    alias = params.get("version")
    if canonical is not None and alias is not None and canonical != alias:
        raise AdaptiveEdgeConfigError("Conflicting Adaptive Edge strategy versions")
    version = canonical if canonical is not None else alias
    if version is None:
        return "v2_hardened"
    if not isinstance(version, str) or version not in ("v1_baseline", "v2_hardened"):
        raise AdaptiveEdgeConfigError("Unsupported Adaptive Edge strategy version")
    return version


def _adaptive_edge_config(
    params: Dict[str, Any],
) -> tuple[str, AdaptiveEdgeV2ReplayParameters | None]:
    version = _adaptive_edge_version(params)
    overrides = {key: value for key, value in params.items() if key not in {"strategy_version", "version"}}
    if version == "v1_baseline":
        if overrides:
            raise AdaptiveEdgeConfigError(
                f"Unsupported Adaptive Edge V1 parameters: {', '.join(sorted(overrides))}"
            )
        return version, None
    try:
        return version, AdaptiveEdgeV2ReplayParameters.model_validate(overrides)
    except ValidationError as exc:
        names = ", ".join(str(error["loc"][0]) for error in exc.errors(include_input=False))
        raise AdaptiveEdgeConfigError(f"Invalid Adaptive Edge V2 parameters: {names}") from exc


def generate_strategy_signals(
    df: pd.DataFrame, strategy: str, params: Optional[Dict[str, Any]] = None
) -> Tuple[pd.Series, pd.Series]:
    """
    Returns (long_signals: pd.Series[bool], short_signals: pd.Series[bool])
    """
    params = params or {}
    _, adaptive_v2 = _adaptive_edge_config(params) if strategy == "adaptive_edge" else (None, None)
    long_signals = pd.Series(False, index=df.index)
    short_signals = pd.Series(False, index=df.index)

    if len(df) < _SIGNAL_WARMUP_BARS:
        return long_signals, short_signals

    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = pd.to_numeric(df.get("volume", pd.Series(0.0, index=df.index)), errors="coerce")
    volume = volume.where(np.isfinite(volume) & (volume >= 0), 0.0)

    if strategy == "supertrend":
        period1 = params.get("period1", 10)
        mult1 = params.get("mult1", 1.5)
        period2 = params.get("period2", 14)
        mult2 = params.get("mult2", 3.0)

        trend1, _ = calculate_supertrend(df, period=period1, multiplier=mult1)
        trend2, _ = calculate_supertrend(df, period=period2, multiplier=mult2)
        ema50 = close.ewm(span=50, adjust=False).mean()

        # Confluence: Fast SuperTrend flips + Slow SuperTrend aligns + Price above EMA50
        st1_flipped_long = trend1 & (~trend1.shift(1, fill_value=False))
        st1_flipped_short = (~trend1) & (trend1.shift(1, fill_value=True))

        long_signals = st1_flipped_long & trend2 & (close > ema50)
        short_signals = st1_flipped_short & (~trend2) & (close < ema50)

    elif strategy == "adaptive_edge":
        # Multi-Regime Microstructure: Daily-Anchored VWAP + Value Area High/Low Breakout + Dynamic Volatility Surge
        timestamps = df.get("dt", df.get("timestamp"))
        clock = _exchange_clock(timestamps) if timestamps is not None else None
        session = clock.dt.date if clock is not None else pd.Series(0, index=df.index)
        atr = calculate_atr(df, 14)
        bar_range = high - low

        # Dynamic Value Area Structure (20-bar rolling VAH/VAL)
        vah = high.rolling(20, min_periods=5).max().shift(1)
        val = low.rolling(20, min_periods=5).min().shift(1)
        ema20 = close.ewm(span=20, adjust=False).mean()
        cumulative_volume = volume.groupby(session).cumsum()
        cumulative_value = (close * volume).groupby(session).cumsum()
        # Until session volume has been observed, the research proxy is EMA.
        vwap = (cumulative_value / cumulative_volume.where(cumulative_volume > 0)).combine_first(ema20)
        vol_ma = volume.rolling(20, min_periods=5).mean()

        if adaptive_v2 is None:
            # Legacy V1: Standard volume surge, unrestricted morning hours, no wick filter
            vol_surge = (volume > vol_ma * 1.25) | (bar_range > atr * 1.2)

            long_signals = (close > vah) & (close > vwap) & (close > ema20) & vol_surge
            short_signals = (close < val) & (close < vwap) & (close < ema20) & vol_surge

        else:
            # 1. Volume Surge + Expansion
            vol_surge = (
                (volume > vol_ma * adaptive_v2.vol_surge_mult)
                | (bar_range > atr * adaptive_v2.atr_mult)
            )

            # 2. Candle Body & Rejection Filter (Close near extreme, avoid exhaustion wicks)
            denom = bar_range.replace(0, 1e-9)
            long_body_ok = ((close - low) / denom) >= adaptive_v2.min_body_ratio
            short_body_ok = ((high - close) / denom) >= adaptive_v2.min_body_ratio

            # 3. Opening Toxic Window Lockout (09:15 - 09:28 IST)
            is_toxic_window = pd.Series(False, index=df.index)
            if clock is not None:
                is_toxic_window = (clock.dt.hour == 9) & (clock.dt.minute < 28)

            long_signals = (close > vah) & (close > vwap) & (close > ema20) & vol_surge & long_body_ok & (~is_toxic_window)
            short_signals = (close < val) & (close < vwap) & (close < ema20) & vol_surge & short_body_ok & (~is_toxic_window)

    elif strategy == "navigator":
        # Anchored VWAP + Volatility Squeeze Breakout
        bb_upper, _, bb_lower = calculate_bollinger_bands(close, period=20, num_std=2.0)
        atr = calculate_atr(df, 20)
        keltner_upper = close.rolling(20).mean() + (1.5 * atr)
        keltner_lower = close.rolling(20).mean() - (1.5 * atr)

        # Squeeze fire: Bollinger bands expand outside Keltner channels
        squeeze_release_long = (close > bb_upper) & (bb_upper > keltner_upper)
        squeeze_release_short = (close < bb_lower) & (bb_lower < keltner_lower)

        long_signals = squeeze_release_long & (~squeeze_release_long.shift(1, fill_value=False))
        short_signals = squeeze_release_short & (~squeeze_release_short.shift(1, fill_value=False))

    elif strategy == "directional":
        # High-Momentum VCP (Volatility Contraction Pattern) + Volume/Range Breakout
        atr = calculate_atr(df, 14)
        high_20 = high.rolling(20, min_periods=5).max().shift(1)
        low_20 = low.rolling(20, min_periods=5).min().shift(1)

        breakout_high = (close > high_20) & (close.shift(1) <= high_20)
        breakdown_low = (close < low_20) & (close.shift(1) >= low_20)

        has_observed_volume = volume.gt(0).cummax()
        observed_surge = volume > (volume.rolling(20, min_periods=5).mean() * 1.3)
        vol_surge = observed_surge.where(has_observed_volume, (high - low) > (atr * 1.1))

        long_signals = breakout_high & vol_surge
        short_signals = breakdown_low & vol_surge

    elif strategy == "mean_reversion":
        # RSI Extremes + Bollinger Band Touch
        rsi = calculate_rsi(close, period=14)
        bb_upper, _, bb_lower = calculate_bollinger_bands(close, period=20, num_std=2.0)

        # Bullish divergence: Low touches Lower BB + RSI crosses back above 30
        long_signals = (low <= bb_lower) & (rsi < 35) & (rsi > rsi.shift(1))
        short_signals = (high >= bb_upper) & (rsi > 65) & (rsi < rsi.shift(1))

    else:
        raise ValueError(f"Unsupported strategy {strategy!r}; no fallback strategy is permitted")

    warmed_up = pd.Series(np.arange(len(df)) >= _SIGNAL_WARMUP_BARS - 1, index=df.index)
    return warmed_up & long_signals.fillna(False), warmed_up & short_signals.fillna(False)


def _bar_date(ts: Any) -> Optional[date]:
    try:
        t = pd.Timestamp(ts)
        if t.tzinfo is not None:
            t = t.tz_convert("Asia/Kolkata")
        return t.date()
    except Exception:
        return None


def _option_charges(entry_premium: float, exit_premium: float, qty: int, *, brokerage_per_order: float,
                    exit_day: Optional[date], bse: bool) -> float:
    """Round-trip charges on a bought option, from the shared schedule (rates by exit date)."""
    buy_t, sell_t = entry_premium * qty, exit_premium * qty
    brokerage = brokerage_per_order * 2.0
    stt = sell_t * _charges.stt_sell_rate(_charges.KIND_OPTION, exit_day)
    exch = (buy_t + sell_t) * _v2.EXCHANGE_TXN[(_v2.EXCHANGE_BFO if bse else _v2.EXCHANGE_NFO, "OPTIONS")]
    stamp = buy_t * _v2.STAMP_DUTY_BUY_OPTIONS
    sebi = (buy_t + sell_t) * _v2.SEBI_CHARGES
    gst = (brokerage + exch + sebi) * _v2.GST_RATE
    return round(brokerage + stt + exch + stamp + sebi + gst, 2)


def _futures_charges(entry_price: float, exit_price: float, qty: int, *, brokerage_per_order: float,
                     exit_day: Optional[date], bse: bool, stt_override: Optional[float],
                     direction: str = "LONG", entry_day: Optional[date] = None) -> float:
    """Round-trip futures charges; statutory STT follows the actual sell side/date."""
    if direction == "SHORT":
        if entry_day is None:
            raise ValueError("Short futures charges require the entry date")
        buy_t, sell_t = exit_price * qty, entry_price * qty
        sell_day = entry_day
    else:
        buy_t, sell_t = entry_price * qty, exit_price * qty
        sell_day = exit_day
    brokerage = min(brokerage_per_order, buy_t * _v2.BROKERAGE_FUTURES_PCT) + \
        min(brokerage_per_order, sell_t * _v2.BROKERAGE_FUTURES_PCT)
    rate = stt_override if stt_override is not None else _charges.stt_sell_rate(_charges.KIND_FUTURE, sell_day)
    stt = sell_t * rate
    exch = (buy_t + sell_t) * _v2.EXCHANGE_TXN[(_v2.EXCHANGE_BFO if bse else _v2.EXCHANGE_NFO, "FUTURES")]
    stamp = buy_t * _v2.STAMP_DUTY_BUY_FUTURES
    sebi = (buy_t + sell_t) * _v2.SEBI_CHARGES
    gst = (brokerage + exch + sebi) * _v2.GST_RATE
    return round(brokerage + stt + exch + stamp + sebi + gst, 2)


OPTIONS_MODEL_NOTE = (
    "MODELLED PREMIUM: option P&L is the underlying move x a fixed per-moneyness delta minus an "
    "ATR-scaled theta, on a premium estimated at ~1% of spot. No gamma, no IV, no real option "
    "prices. Treat option results as indicative only, not go-live evidence."
)
EXIT_MODEL_NOTE = (
    "Exits use this engine's stop / target / trail model (dynamic mode: target 2.2R, break-even "
    "at 1R, 0.8x ATR trail beyond 1.8R), NOT the live SuperTrend red-counter exit. For live-exit "
    "parity use the Kite Engine backtest."
)
FILL_MODEL_NOTE = (
    "Entries fill at the next bar's open after the signal bar closes. Existing stop/target "
    "orders are evaluated at the open before intrabar touches. If both are touched and "
    "the order is unknown, stop wins; trailing upgrades become active on the next bar. "
    "A position still open at the last observation is reported separately as unresolved exposure; "
    "its modelled liquidation value contributes to equity but is not a completed trade."
)


def _standing_bar_exit(direction: str, bar_open: float, bar_high: float, bar_low: float,
                       sl_price: float, tsl_price: float, tp_price: Optional[float],
                       slippage: float) -> Tuple[Optional[float], Optional[str]]:
    """Evaluate only orders that were already active at this bar's open.

    Open gaps have known chronology. Intrabar OHLC touches have unknown order,
    so the stop takes precedence over the target if both are reachable.
    """
    is_long = direction == "LONG"
    stop = max(sl_price, tsl_price) if is_long else min(sl_price, tsl_price)
    stop_reason = "STOP_LOSS" if stop == sl_price else "TRAILING_STOP"
    slip = slippage if is_long else -slippage
    if (is_long and bar_open <= stop) or (not is_long and bar_open >= stop):
        return bar_open - slip, stop_reason
    if tp_price is not None and (
        (is_long and bar_open >= tp_price) or (not is_long and bar_open <= tp_price)
    ):
        return bar_open - slip, "TARGET"
    if (is_long and bar_low <= stop) or (not is_long and bar_high >= stop):
        return stop - slip, stop_reason
    if tp_price is not None and (
        (is_long and bar_high >= tp_price) or (not is_long and bar_low <= tp_price)
    ):
        return tp_price - slip, "TARGET"
    return None, None


def _contract_model(req: UnifiedBacktestRequest, entry: float) -> Tuple[bool, float, float, float]:
    """Explicit indicative option model; futures/spot use underlying points."""
    kind = req.contract_type
    if "options" not in kind:
        return False, 1.0, 0.0, entry
    delta, theta = {
        "options_itm_2": (0.80, 0.015), "options_deep_itm": (0.80, 0.015),
        "options_itm_1": (0.65, 0.025), "options_itm": (0.65, 0.025),
        "options_atm": (0.50, 0.045),
        "options_otm_1": (0.35, 0.075), "options_otm": (0.35, 0.075),
        "options_otm_2": (0.20, 0.110), "options_deep_otm": (0.20, 0.110),
    }[kind]
    cycle = 0.55 if req.expiry_cycle in ("next_week", "monthly") else 1.0
    return True, delta, theta * cycle, max(5.0, entry * 0.010 * (delta / 0.50))


def _order_charge(price: float, qty: int, *, buy: bool, option: bool,
                  day: date, req: UnifiedBacktestRequest, bse: bool) -> float:
    """Charge each modeled order once, including dated sell STT and buy stamp."""
    turnover = price * qty
    brokerage = (req.brokerage_per_order if option else
                 min(req.brokerage_per_order, turnover * _v2.BROKERAGE_FUTURES_PCT))
    venue = _v2.EXCHANGE_BFO if bse else _v2.EXCHANGE_NFO
    segment = "OPTIONS" if option else "FUTURES"
    exchange = turnover * _v2.EXCHANGE_TXN[(venue, segment)]
    sebi = turnover * _v2.SEBI_CHARGES
    stt = 0.0
    stamp = 0.0
    if buy:
        stamp = turnover * (_v2.STAMP_DUTY_BUY_OPTIONS if option else _v2.STAMP_DUTY_BUY_FUTURES)
    else:
        rate = (req.stt_pct if not option and req.stt_pct is not None else
                _charges.stt_sell_rate(_charges.KIND_OPTION if option else _charges.KIND_FUTURE, day))
        stt = turnover * rate
    return brokerage + exchange + sebi + stt + stamp + (brokerage + exchange + sebi) * _v2.GST_RATE


def _exit_leg(trade: Dict[str, Any], req: UnifiedBacktestRequest, *, price: float,
              qty: int, atr: float, bar_idx: int, day: date, bse: bool) -> Dict[str, Any]:
    """Freeze quantity, premium decay, gross P&L and costs at this leg's exit."""
    option, delta, theta, basis = _contract_model(req, trade["entry_price"])
    long = trade["direction"] == "LONG"
    move = (price - trade["entry_price"]) * (1 if long else -1)
    if option:
        # A bought option cannot have a negative premium or lose more than premium
        # before fees. This remains a proxy, never a historical option quote.
        model_price = max(0.0, basis + move * delta - atr * theta * max(1, bar_idx - trade["entry_bar_idx"]))
        gross = (model_price - basis) * qty
    else:
        model_price = price
        gross = move * qty
    fee = _order_charge(model_price, qty, buy=not option and not long,
                        option=option, day=day, req=req, bse=bse)
    return {"qty": qty, "price": price, "gross": gross, "fee": fee, "day": day}


def _position_value(trade: Dict[str, Any], req: UnifiedBacktestRequest, *, price: float,
                    atr: float, bar_idx: int, day: date, bse: bool) -> Tuple[float, float]:
    """Net liquidation value contribution including frozen exits and one entry fee."""
    legs = list(trade["exit_legs"])
    lot_size = trade["lot_size"]
    leg_quantities = [leg.get("qty") for leg in legs]
    if any(type(qty) is not int or qty <= 0 or qty % lot_size for qty in leg_quantities):
        raise ValueError("Invalid partial exit quantity")
    remaining = trade["qty"] - sum(leg_quantities)
    if remaining <= 0:
        raise ValueError("Position has no remaining quantity")
    legs.append(_exit_leg(trade, req, price=price, qty=remaining,
                          atr=atr, bar_idx=bar_idx, day=day, bse=bse))
    return sum(leg["gross"] for leg in legs), round(trade["entry_fee"] + sum(leg["fee"] for leg in legs), 2)


def run_unified_backtest(
    candles: List[Dict[str, Any]],
    req: UnifiedBacktestRequest,
    data_source_label: Optional[str] = None,
    master_lot_sizes: Optional[Dict[str, int]] = None,
    *,
    evaluation_start: Optional[date] = None,
) -> UnifiedBacktestResult:
    """
    Executes a bar-by-bar research replay on historical candles.
    """
    req = UnifiedBacktestRequest.model_validate(req)
    if req.strategy == "ema_trend":
        raise ValueError("EMA Trend requires the dedicated replay engine")
    if candles is None or len(candles) < 20:
        count = len(candles) if candles is not None else 0
        raise ValueError(f"Insufficient candle history ({count} bars). Need at least 20 bars.")

    df = pd.DataFrame(candles)
    prices = ["open", "high", "low", "close"]
    for col in prices:
        if col not in df.columns:
            raise ValueError(f"Missing historical candle column: {col}")
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if (
        not np.isfinite(df[prices]).all(axis=None)
        or (df[prices] <= 0).any(axis=None)
        or (df["low"] > df[["open", "close"]].min(axis=1)).any()
        or (df["high"] < df[["open", "close"]].max(axis=1)).any()
    ):
        raise ValueError("Invalid historical candle prices")
    if "volume" in df.columns:
        volume = pd.to_numeric(df["volume"], errors="coerce")
        if (df["volume"].notna() & (~np.isfinite(volume) | (volume < 0))).any():
            raise ValueError("Invalid historical candle volume")
        df["volume"] = volume

    if "timestamp" in df.columns:
        df["dt"] = _exchange_clock(df["timestamp"])
    elif "date" in df.columns:
        df["dt"] = _exchange_clock(df["date"])
    else:
        raise ValueError("Missing candle timestamps")
    if df["dt"].isna().any() or df["dt"].duplicated().any():
        raise ValueError("Missing or duplicate candle timestamps")

    df.sort_values("dt", inplace=True)
    df.reset_index(drop=True, inplace=True)

    # Lot size is resolved per trade by ENTRY date (exchange revisions mid-range), so
    # ``total_qty`` is set when a position opens. Validate up front so an unknown symbol
    # fails before any work, not on the first signal.
    evaluation_index = 0
    if evaluation_start is not None:
        if type(evaluation_start) is not date:
            raise ValueError("Evaluation start must be an exchange session date")
        indices = np.flatnonzero(df["dt"].dt.date >= evaluation_start)
        if not len(indices):
            raise ValueError("Evaluation window contains no bars")
        evaluation_index = int(indices[0])
    _first_day = _bar_date(df["dt"].iloc[evaluation_index])
    lot_size, _lot_src = _resolve_lot_size(req.symbol, req.lot_size, day=_first_day, master=master_lot_sizes)
    lot_sources: Dict[str, int] = {}
    executed_lot_sizes: set[int] = set()
    total_qty = lot_size * req.num_lots
    is_bse = _lot_sizes.canonical_underlying(req.symbol) in ("SENSEX", "BANKEX", "SENSEX50")
    pending_entry: Optional[Dict[str, Any]] = None
    capital = req.starting_capital
    initial_capital = capital

    strategy_params = dict(req.strategy_params or {})
    version, adaptive_v2 = (
        _adaptive_edge_config(strategy_params) if req.strategy == "adaptive_edge" else (None, None)
    )
    if version:
        strategy_params = {"strategy_version": version}
        if adaptive_v2 is not None:
            strategy_params.update(adaptive_v2.model_dump())
    long_signals, short_signals = generate_strategy_signals(df, req.strategy, strategy_params)

    trades: List[BacktestTradeLog] = []
    open_positions: List[BacktestOpenPosition] = []
    equity_curve: List[EquityPoint] = []
    current_trade: Optional[Dict[str, Any]] = None
    high_water_mark = capital
    rejected_funding = 0
    expired_entries = 0
    interval_minutes = {"1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
    bar_interval = pd.Timedelta(minutes=interval_minutes[req.timeframe])
    if "bar_close_timestamp" in df.columns:
        try:
            df["close_dt"] = _exchange_clock(df["bar_close_timestamp"])
            invalid_close = (df["close_dt"].isna().any()
                or (df["close_dt"] <= df["dt"]).any()
                or (df["close_dt"] > df["dt"] + bar_interval).any())
        except (TypeError, ValueError, OverflowError):
            invalid_close = True
        if invalid_close:
            raise ReplayObservationUnavailable("Invalid historical bar closing observation")
    else:
        # Direct research input has no provider attestation. Its time labels are
        # an explicit bar-open assumption, not verified provider timestamps.
        df["close_dt"] = df["dt"] + bar_interval
    # A later bar must not begin while the previous bar is still observing
    # prices. Otherwise close-derived indicators/equity can consume evidence
    # from beyond that later open, even when all individual labels are valid.
    if (df["close_dt"].iloc[:-1].reset_index(drop=True)
            > df["dt"].iloc[1:].reset_index(drop=True)).any():
        raise ReplayObservationUnavailable("Overlapping historical bar observations")
    cutoff_minutes = req.session_cutoff_hour * 60 + req.session_cutoff_min

    # Default stop/target ATR buffers if not explicitly supplied
    atr_series = calculate_atr(df, 14)

    eff_slippage = req.slippage_points  # identical friction for V1/V2 comparisons

    # The prefix initializes causal indicators only: no positions, funding,
    # signals awaiting execution, or equity observations carry into evaluation.
    for i in range(evaluation_index, len(df)):
        bar = df.iloc[i]
        bar_time = bar["dt"]
        curr_dt_str = bar_time.isoformat()
        close_time = bar["close_dt"]
        close_dt_str = close_time.isoformat()
        cutoff_time = bar_time.normalize() + pd.Timedelta(minutes=cutoff_minutes)
        minutes_from_midnight = bar_time.hour * 60 + bar_time.minute
        bar_open = float(bar["open"])
        bar_high = float(bar["high"])
        bar_low = float(bar["low"])
        bar_close = float(bar["close"])
        curr_atr = float(atr_series.iloc[i]) if not math.isnan(atr_series.iloc[i]) else (bar_close * 0.005)

        # ── 0. Fill a signal from the previous bar at THIS bar's open ─────────
        # The signal is only known once its bar has closed, so the earliest honest
        # fill is the next bar's open. Stop/target distances were sized at the signal
        # bar (from data available then) and are re-anchored to the actual fill.
        pe = pending_entry
        pending_entry = None
        if pe is not None and bar_interval is not None:
            signal_bar = pe["signal_bar"]
            contiguous = bar_time.date() == signal_bar.date() and bar_time - signal_bar == bar_interval
            if not contiguous or minutes_from_midnight >= cutoff_minutes:
                expired_entries += 1
                pe = None
        if pe is not None and current_trade is None:
            is_long = pe["direction"] == "LONG"
            entry_fill = bar_open + (eff_slippage if is_long else -eff_slippage)
            stop_dist, target_dist = pe["stop_dist"], pe["target_dist"]
            sl_price = (entry_fill - stop_dist) if is_long else (entry_fill + stop_dist)
            tp_price = (entry_fill + target_dist) if is_long else (entry_fill - target_dist)
            trade_lot, trade_src = _resolve_lot_size(req.symbol, req.lot_size, day=_bar_date(bar["dt"]),
                                                     master=master_lot_sizes)
            qty = trade_lot * req.num_lots
            option, _, _, basis = _contract_model(req, entry_fill)
            entry_fee = _order_charge(basis, qty, buy=option or is_long, option=option,
                                      day=_bar_date(bar["dt"]), req=req, bse=is_bse)
            # Premium is fully paid for bought options. For futures/spot, no
            # historical margin is available: use an explicit unlevered notional
            # reservation rather than inventing leverage or broker margin.
            required = basis * qty + entry_fee
            if (
                type(qty) is not int or qty <= 0
                or not all(math.isfinite(v) for v in (capital, basis, entry_fill, entry_fee, required))
                or basis <= 0 or entry_fill <= 0 or entry_fee < 0
            ):
                raise ValueError("Invalid replay funding evidence")
            if capital >= required:
                lot_sources[trade_src] = lot_sources.get(trade_src, 0) + 1
                executed_lot_sizes.add(trade_lot)
                current_trade = {
                    "direction": pe["direction"],
                    "entry_price": entry_fill,
                    "entry_time": curr_dt_str,
                    "entry_bar_idx": i,
                    "signal_time": pe["signal_time"],
                    "sl_price": sl_price,
                    "tp_price": tp_price,
                    "tsl_price": sl_price,
                    "sl_dist": stop_dist,
                    "tp_dist": target_dist,
                    "mae": 0.0,
                    "mfe": 0.0,
                    "qty": qty,
                    "lot_size": trade_lot,
                    "lot_size_source": trade_src,
                    "entry_fee": entry_fee,
                    "required_entry_capital": required,
                    "exit_legs": [],
                }
            else:
                rejected_funding += 1

        # ── 1. Check open position exit triggers ──────────────────────────────
        if current_trade is not None:
            direction = current_trade["direction"]
            entry_price = current_trade["entry_price"]
            sl_price = current_trade["sl_price"]
            tp_price = current_trade["tp_price"]
            tsl_price = current_trade["tsl_price"]
            bars_held = i - current_trade["entry_bar_idx"]
            total_qty = current_trade["qty"]

            # Standing orders must be evaluated before reading this bar's high/low
            # for trailing upgrades. Otherwise a future excursion can move a stop
            # retroactively to a price crossed earlier in the same bar.
            reversal_at_open = current_trade.pop("reversal_at_open", False)
            if (pd.Timestamp(current_trade["entry_time"]).date() != bar_time.date()
                    or bar_time > cutoff_time):
                raise ReplayObservationUnavailable("Missing cutoff observation for open replay position")
            coarse_cutoff = bar_time == cutoff_time or bar_time < cutoff_time < close_time
            pre_bar_atr = float(atr_series.iloc[i - 1])
            exit_atr = curr_atr
            # Opening gaps are known before later extrema. A coarse candle that
            # straddles the deadline can supply only its earlier OPEN, not a close
            # or target/stop reached after the permitted execution window.
            exit_price, exit_reason = _standing_bar_exit(
                direction, bar_open, bar_open, bar_open, sl_price, tsl_price,
                tp_price, eff_slippage,
            )
            exit_at_open = exit_price is not None
            if exit_price is None and (reversal_at_open or coarse_cutoff):
                exit_price = bar_open - (eff_slippage if direction == "LONG" else -eff_slippage)
                exit_reason = "SESSION_CUTOFF" if coarse_cutoff else "SIGNAL_REVERSAL"
                exit_at_open = True
            elif exit_price is None:
                exit_price, exit_reason = _standing_bar_exit(
                    direction, bar_open, bar_high, bar_low, sl_price, tsl_price,
                    tp_price, eff_slippage,
                )
            intrabar_exit = exit_price is not None and not exit_at_open
            if exit_price is not None:
                exit_atr = pre_bar_atr
            if exit_price is None:
                excursion_low, excursion_high = bar_low, bar_high
            else:
                # OHLC cannot establish which other extrema occurred before exit.
                # Retain only observed/assumed open and exit prices for that bar.
                excursion_low = min(bar_open, exit_price)
                excursion_high = max(bar_open, exit_price)
            if direction == "LONG":
                adverse = max(0.0, entry_price - excursion_low)
                favorable = max(0.0, excursion_high - entry_price)
            else:
                adverse = max(0.0, excursion_high - entry_price)
                favorable = max(0.0, entry_price - excursion_low)
            current_trade["mae"] = max(current_trade["mae"], adverse)
            current_trade["mfe"] = max(current_trade["mfe"], favorable)

            # V2 Hardened: 50/50 Partial Profit Scaling & Stagnation Stop
            sl_d = current_trade.get("sl_dist", curr_atr * 1.5)
            if adaptive_v2 is not None and not reversal_at_open and (exit_price is None or exit_reason == "TARGET"):
                tranche_a_r = adaptive_v2.tranche_a_r
                stag_bars = adaptive_v2.stagnation_bars

                # 1. Tranche A (50%) scale-out at configurable R (empirical sweet spot 1.0R) + Breakeven ratchet
                partial_qty = (total_qty // current_trade["lot_size"] // 2) * current_trade["lot_size"]
                if partial_qty > 0 and not current_trade.get("tranche_a_closed", False):
                    tranche_level = entry_price + sl_d * tranche_a_r if direction == "LONG" else entry_price - sl_d * tranche_a_r
                    # If the final target also trades, a closer tranche can fill
                    # first; a more distant tranche cannot fill after the full exit.
                    reachable = bar_high >= tranche_level if direction == "LONG" else bar_low <= tranche_level
                    before_target = exit_reason != "TARGET" or (
                        tranche_level < tp_price if direction == "LONG" else tranche_level > tp_price
                    )
                    if reachable and before_target:
                        current_trade["tranche_a_closed"] = True
                        current_trade["tranche_a_exit_price"] = (
                            max(bar_open, tranche_level) - eff_slippage if direction == "LONG"
                            else min(bar_open, tranche_level) + eff_slippage
                        )
                        current_trade["exit_legs"].append(_exit_leg(
                            current_trade, req, price=current_trade["tranche_a_exit_price"],
                            qty=partial_qty, atr=pre_bar_atr, bar_idx=i, day=_bar_date(bar["dt"]), bse=is_bse))
                        # Ratchet Tranche B stop to Breakeven + 0.15R friction buffer
                        be_price = (entry_price + sl_d * 0.15) if direction == "LONG" else (entry_price - sl_d * 0.15)
                        if (direction == "LONG" and be_price > tsl_price) or (direction == "SHORT" and be_price < tsl_price):
                            current_trade["tsl_price"] = be_price
                            tsl_price = be_price

                # 2. Stagnation / Theta Decay Stop: N bars without progress (< 0.4R favorable)
                if exit_price is None and not current_trade.get("tranche_a_closed", False) and bars_held >= stag_bars and current_trade["mfe"] < (sl_d * 0.4):
                    exit_price = bar_close - (eff_slippage if direction == "LONG" else -eff_slippage)
                    exit_reason = "STAGNATION_DECAY"

            # Dynamic or manual trailing stop upgrade
            if exit_price is None and getattr(req, "dynamic_mode", True):
                # Step 1: Break-even lock at 1.0R
                sl_d = current_trade.get("sl_dist", curr_atr * 1.5)
                if current_trade["mfe"] >= sl_d * 1.0:
                    be_price = (entry_price + sl_d * 0.15) if direction == "LONG" else (entry_price - sl_d * 0.15)
                    if direction == "LONG" and be_price > tsl_price:
                        current_trade["tsl_price"] = be_price
                        tsl_price = be_price
                    elif direction == "SHORT" and be_price < tsl_price:
                        current_trade["tsl_price"] = be_price
                        tsl_price = be_price

                # Step 2: Dynamic ATR Trailing beyond 1.8R
                if current_trade["mfe"] >= sl_d * 1.8:
                    if direction == "LONG":
                        dyn_tsl = bar_close - (curr_atr * 0.8)
                        if dyn_tsl > tsl_price:
                            current_trade["tsl_price"] = dyn_tsl
                            tsl_price = dyn_tsl
                    else:
                        dyn_tsl = bar_close + (curr_atr * 0.8)
                        if dyn_tsl < tsl_price:
                            current_trade["tsl_price"] = dyn_tsl
                            tsl_price = dyn_tsl

            elif exit_price is None and not getattr(req, "dynamic_mode", True) and req.trail_points and (bar_close - entry_price if direction == "LONG" else entry_price - bar_close) >= req.trail_points:
                new_tsl = (bar_close - req.trail_points) if direction == "LONG" else (bar_close + req.trail_points)
                if (direction == "LONG" and new_tsl > tsl_price) or (direction == "SHORT" and new_tsl < tsl_price):
                    current_trade["tsl_price"] = new_tsl
                    tsl_price = new_tsl

            # A close observed exactly at the cutoff is eligible. A candle
            # spanning it has already exited at its earlier opening observation.
            if exit_price is None and close_time == cutoff_time:
                exit_price = bar_close - (eff_slippage if direction == "LONG" else -eff_slippage)
                exit_reason = "SESSION_CUTOFF"

            # Queue close-derived reversal for a later executable observation.
            if exit_price is None and i < len(df) - 1:
                opposite_signal = short_signals.iloc[i] if direction == "LONG" else long_signals.iloc[i]
                if opposite_signal:
                    current_trade["reversal_at_open"] = True

            # Value unresolved exposure without inventing a completed exit.
            if exit_price is None and i == len(df) - 1:
                exit_price = bar_close - (eff_slippage if direction == "LONG" else -eff_slippage)
                exit_reason = "END_OF_DATA"

            # Process Trade Exit
            if exit_price is not None:
                _, delta, _, _ = _contract_model(req, entry_price)
                gross_pnl, total_friction = _position_value(
                    current_trade, req, price=exit_price, atr=exit_atr, bar_idx=i,
                    day=_bar_date(bar["dt"]), bse=is_bse)
                gross_pnl = round(gross_pnl, 2)
                contract_pts = gross_pnl / total_qty

                net_pnl = round(gross_pnl - total_friction, 2)
                return_pct = round((net_pnl / capital) * 100.0, 2) if capital > 0 else 0.0

                capital = round(capital + net_pnl, 2)

                sl_d = current_trade.get("sl_dist", round(abs(entry_price - sl_price), 2))
                tp_d = current_trade.get("tp_dist", round(abs(tp_price - entry_price), 2))
                rr_achieved = round(contract_pts / (sl_d * delta), 2) if (sl_d * delta) > 0 else 0.0

                if exit_reason == "END_OF_DATA":
                    partial_qty = sum(leg["qty"] for leg in current_trade["exit_legs"])
                    partial_gross = sum(leg["gross"] for leg in current_trade["exit_legs"])
                    paid_fees = current_trade["entry_fee"] + sum(leg["fee"] for leg in current_trade["exit_legs"])
                    realized = round(partial_gross - paid_fees, 2)
                    open_positions.append(BacktestOpenPosition(
                        trade_id=len(trades) + 1,
                        entry_time=current_trade["entry_time"], mark_time=close_dt_str,
                        symbol=req.symbol, direction=direction,
                        entry_price=round(entry_price, 2), mark_price=round(bar_close, 2),
                        estimated_liquidation_price=round(exit_price, 2),
                        qty=total_qty - partial_qty, partial_exit_qty=partial_qty,
                        modelled_realized_pnl_inr=realized,
                        modelled_unrealized_pnl_inr=round(net_pnl - realized, 2),
                        modelled_equity_pnl_inr=net_pnl,
                        estimated_exit_cost_inr=round(total_friction - paid_fees, 2),
                        total_modelled_friction_inr=total_friction,
                        mae_points=round(current_trade["mae"], 2),
                        mfe_points=round(current_trade["mfe"], 2),
                    ))
                else:
                    trades.append(
                        BacktestTradeLog(
                            trade_id=len(trades) + 1,
                            entry_time=current_trade["entry_time"],
                            exit_time=curr_dt_str if exit_at_open else close_dt_str,
                            exit_time_kind=("BAR_OPEN" if exit_at_open else
                                            "INTRABAR_ASSUMED" if intrabar_exit else "BAR_CLOSE"),
                            exit_time_lower_bound=curr_dt_str if exit_at_open or intrabar_exit else close_dt_str,
                            exit_time_upper_bound=curr_dt_str if exit_at_open else close_dt_str,
                            symbol=req.symbol,
                            direction=direction,
                            entry_price=round(entry_price, 2),
                            exit_price=round(exit_price, 2),
                            qty=total_qty,
                            lot_size=current_trade["lot_size"],
                            lot_size_source=current_trade["lot_size_source"],
                            required_entry_capital=current_trade["required_entry_capital"],
                            sl_points=round(sl_d, 2),
                            tp_points=round(tp_d, 2),
                            reward_to_risk=rr_achieved,
                            gross_pnl=round(gross_pnl, 2),
                            friction_cost=total_friction,
                            net_pnl=net_pnl,
                            return_pct=return_pct,
                            mae_points=round(current_trade["mae"], 2),
                            mfe_points=round(current_trade["mfe"], 2),
                            holding_bars=bars_held + 1,
                            exit_reason=exit_reason or "MANUAL_EXIT",
                            partial_exit_qty=sum(leg["qty"] for leg in current_trade["exit_legs"]),
                        )
                    )
                current_trade = None

        # ── 2. Check fresh entry signals (if flat) ────────────────────────────
        bar_time = bar["dt"]
        is_near_session_end = hasattr(bar_time, "hour") and (
            bar_time.hour > (req.session_cutoff_hour - 1)
            or (bar_time.hour == (req.session_cutoff_hour - 1) and bar_time.minute >= 45)
        )

        if current_trade is None and i < len(df) - 1 and not is_near_session_end:
            is_long = bool(long_signals.iloc[i])
            is_short = bool(short_signals.iloc[i])

            if is_long or is_short:
                direction = "LONG" if is_long else "SHORT"
                # Size stop/target from what is known at the signal bar's close; the fill
                # itself happens at the NEXT bar's open (step 0 above).
                ref_px = bar_close
                if getattr(req, "dynamic_mode", True):
                    lookback_w = min(5, i)
                    if is_long:
                        swing_low = df["low"].iloc[i - lookback_w : i + 1].min()
                        structure_sl = ref_px - swing_low
                    else:
                        swing_high = df["high"].iloc[i - lookback_w : i + 1].max()
                        structure_sl = swing_high - ref_px
                    stop_dist = max(curr_atr * 1.5, structure_sl, ref_px * 0.003)
                    target_dist = stop_dist * 2.2
                else:
                    stop_dist = req.stop_points if req.stop_points and req.stop_points > 0 else (curr_atr * 1.5)
                    target_dist = req.target_points if req.target_points and req.target_points > 0 else (stop_dist * 2.0)

                pending_entry = {
                    "direction": direction,
                    "signal_time": close_dt_str,
                    "signal_bar": bar_time,
                    "stop_dist": stop_dist,
                    "target_dist": target_dist,
                }

        # ── 3. Record Equity Curve ────────────────────────────────────────────
        marked_equity = capital
        if current_trade is not None:
            mark = bar_close - (eff_slippage if current_trade["direction"] == "LONG" else -eff_slippage)
            gross, fees = _position_value(current_trade, req, price=mark,
                                          atr=curr_atr, bar_idx=i, day=_bar_date(bar["dt"]), bse=is_bse)
            marked_equity = round(capital + gross - fees, 2)
        high_water_mark = max(high_water_mark, marked_equity)
        drawdown_pct = round(((high_water_mark - marked_equity) / high_water_mark) * 100.0, 2) if high_water_mark > 0 else 0.0
        equity_curve.append(
            EquityPoint(
                timestamp=close_dt_str,
                equity=marked_equity,
                drawdown_pct=drawdown_pct,
                high_water_mark=high_water_mark,
            )
        )

    # ── 4. Compute Comprehensive Performance Metrics ──────────────────────────
    metrics = _compute_metrics(
        trades, initial_capital, capital,
        start_dt=df["dt"].iloc[evaluation_index], end_dt=df["close_dt"].iloc[-1], equity_curve=equity_curve,
        terminal_friction=sum(p.total_modelled_friction_inr for p in open_positions))

    # ── 5. Run Monte Carlo Resampling ─────────────────────────────────────────
    monte_carlo = _run_monte_carlo(trades, initial_capital) if len(trades) >= 5 else None

    source_name = data_source_label or "UNVERIFIED_INPUT"

    return UnifiedBacktestResult(
        strategy=req.strategy,
        symbol=req.symbol,
        timeframe=req.timeframe,
        data_source=source_name,
        candles_evaluated=len(df) - evaluation_index,
        funding_rejections=rejected_funding,
        start_date=df["dt"].iloc[evaluation_index].isoformat(),
        end_date=df["close_dt"].iloc[-1].isoformat(),
        starting_capital=initial_capital,
        ending_capital=capital,
        metrics=metrics,
        equity_curve=equity_curve,
        trades=trades,
        open_positions=open_positions,
        monte_carlo=monte_carlo,
        timestamp_ms=int(time.time() * 1000),
        pricing_model=("modelled_premium" if "options" in getattr(req, "contract_type", "futures")
                       else "underlying_points"),
        lot_size=(next(iter(executed_lot_sizes)) if len(executed_lot_sizes) == 1
                  else None if executed_lot_sizes else lot_size),
        lot_size_source=",".join(sorted(lot_sources)) or _lot_src,
        model_notes=[n for n in (
            OPTIONS_MODEL_NOTE if "options" in getattr(req, "contract_type", "futures") else None,
            EXIT_MODEL_NOTE, FILL_MODEL_NOTE,
            (f"Adaptive Edge research version: {version}. VWAP uses an EMA proxy until "
             "positive volume is observed in that session." if version else None),
            ("Effective Adaptive Edge V2 parameters: "
             + ", ".join(f"{name}={value}" for name, value in adaptive_v2.model_dump().items())
             if adaptive_v2 is not None else None),
            ("Directional research uses a range proxy until positive volume is observed."
             if req.strategy == "directional" else None),
            "Exit-bar MAE/MFE omit extrema whose ordering cannot be established; "
            "equity is bar-close modelled net liquidation value, including fees and frozen partial exits. "
            "It is not intrabar or broker mark-to-market. Funding admission uses full modelled premium "
            "or unlevered underlying notional, not historical exchange margin. "
            "CAGR uses actual elapsed time (unrepresentable annualization is not reported as a gain).",
            "Sharpe/Sortino use observed session-end equity and a zero benchmark. Undefined ratios "
            "are null, not zero. Missing sessions are not reconstructed. Break-even trades are separate.",
            "Monte Carlo resamples contiguous blocks of paired fixed-quantity P&L and modelled entry funding. "
            "Unaffordable entries are skipped; nonpositive equity stops new trades, retaining debt. "
            "Block length is heuristic; these are conditional stress scenarios, not forecasts. "
            "Intratrade risk, changing position sizes, unobserved signals and historical margin are not modelled.",
            f"Funding admission rejected {rejected_funding} entries; leverage was not assumed.",
            (f"{expired_entries} intraday entries expired before a contiguous same-day opening "
             "within the exit deadline." if bar_interval is not None else None),
            "Signal reversals execute on the following observed open after standing opening-gap protection.",
            "Timestamps use the Asia/Kolkata exchange clock (naive direct input assumes IST). "
            "Candle labels are assumed opens; equity and terminal marks are dated at their closing observation. "
            "Intrabar fills have an assumed observation window, not an exact tick timestamp. "
            "A deadline inside a candle uses its earlier open; a missing required cutoff observation refuses.",
            ("Provider closing timestamps were not supplied; interval-derived close times and provider "
             "timestamp semantics remain research assumptions." if "bar_close_timestamp" not in df.columns else None),
            "Lot sizing is a research assumption: dated underlying bands or an explicit override, "
            "not archived expiry-specific contract metadata. Current instrument master is not used.",
            ("Multiple entry-date lot sizes were used; inspect each trade's lot size."
             if len(executed_lot_sizes) > 1 else None),
        ) if n],
    )


def _session_ratios(initial_capital: float, equity_curve: List[EquityPoint]) -> Tuple[Optional[float], Optional[float]]:
    """Annualized observed-session returns, zero risk-free/target rate.

    Missing market sessions are not reconstructed. Undefined ratios are null.
    """
    by_day: Dict[date, float] = {}
    for point in equity_curve:
        by_day[_bar_date(point.timestamp)] = point.equity
    if len(by_day) < 2:
        return None, None
    equity = np.array([initial_capital, *(by_day[d] for d in sorted(by_day))], dtype=float)
    if np.any(equity[:-1] <= 0) or np.any(~np.isfinite(equity)):
        return None, None
    returns = np.diff(equity) / equity[:-1]
    mean = float(np.mean(returns))
    sd = float(np.std(returns, ddof=1))
    downside = float(np.sqrt(np.mean(np.minimum(returns, 0.0) ** 2)))
    return (round(mean / sd * math.sqrt(252), 2) if sd > 1e-12 else None,
            round(mean / downside * math.sqrt(252), 2) if downside > 1e-12 else None)


def _compute_metrics(
    trades: List[BacktestTradeLog],
    initial_capital: float,
    ending_capital: float,
    *,
    start_dt: Any,
    end_dt: Any,
    equity_curve: Optional[List[EquityPoint]] = None,
    terminal_friction: float = 0.0,
) -> PerformanceMetrics:
    total_trades = len(trades)
    pnls = [t.net_pnl for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]

    winning_trades = len(wins)
    losing_trades = len(losses)
    breakeven_trades = total_trades - winning_trades - losing_trades
    win_rate_pct = round((winning_trades / total_trades) * 100.0, 2) if total_trades else 0.0

    gross_profit = sum(wins) if wins else 0.0
    gross_loss = abs(sum(losses)) if losses else 0.0
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else None

    net_pnl = round(ending_capital - initial_capital, 2)
    total_return_pct = round((net_pnl / initial_capital) * 100.0, 2)

    # Consecutive wins & losses
    max_cw = 0
    max_cl = 0
    cw = 0
    cl = 0
    for p in pnls:
        if p > 0:
            cw += 1
            cl = 0
            max_cw = max(max_cw, cw)
        elif p < 0:
            cl += 1
            cw = 0
            max_cl = max(max_cl, cl)
        else:
            cw = cl = 0

    # Max Drawdown
    equity = initial_capital
    hwm = initial_capital
    max_dd_inr = 0.0
    max_dd_pct = 0.0
    dd_duration = 0
    max_dd_duration = 0

    values = ([point.equity for point in equity_curve] if equity_curve is not None
              else (initial_capital + np.cumsum(pnls)).tolist())
    for equity in values:
        if equity >= hwm:
            hwm = equity
            dd_duration = 0
        else:
            dd_inr = hwm - equity
            dd_pct = (dd_inr / hwm) * 100.0 if hwm > 0 else 0.0
            max_dd_inr = max(max_dd_inr, dd_inr)
            max_dd_pct = max(max_dd_pct, dd_pct)
            dd_duration += 1
            max_dd_duration = max(max_dd_duration, dd_duration)

    avg_win_raw = gross_profit / winning_trades if winning_trades else 0.0
    avg_loss_raw = gross_loss / losing_trades if losing_trades else 0.0
    avg_win = round(avg_win_raw, 2)
    avg_loss = round(avg_loss_raw, 2)
    payoff_ratio = round(avg_win_raw / avg_loss_raw, 2) if winning_trades and losing_trades else None

    expectancy = round(math.fsum(pnls) / total_trades, 2) if total_trades else 0.0

    # Session-end equity returns, including observed sessions with no trades.
    # Do not annualize an arbitrary series of individual trades as daily returns.
    sharpe, sortino = _session_ratios(initial_capital, equity_curve or [])

    total_friction = round(sum(t.friction_cost for t in trades) + terminal_friction, 2)
    friction_drag_pct = round((total_friction / initial_capital) * 100.0, 2)

    # Actual elapsed calendar time, not a timeframe-dependent bar-count proxy.
    elapsed_years = (pd.Timestamp(end_dt) - pd.Timestamp(start_dt)).total_seconds() / (365.25 * 86400.0)
    if elapsed_years <= 0 or ending_capital < 0:
        cagr_val = None
    elif ending_capital == 0:
        cagr_val = -100.0
    else:
        log_growth = (math.log(ending_capital) - math.log(initial_capital)) / elapsed_years
        # Extreme annualizations are undefined in finite response precision.
        cagr_val = math.expm1(log_growth) * 100.0 if log_growth < 700 else None
    cagr_pct = round(cagr_val, 2) if cagr_val is not None else None
    calmar = round(cagr_val / max_dd_pct, 2) if cagr_val is not None and max_dd_pct > 0 else None

    return PerformanceMetrics(
        total_trades=total_trades,
        winning_trades=winning_trades,
        losing_trades=losing_trades,
        breakeven_trades=breakeven_trades,
        win_rate_pct=win_rate_pct,
        profit_factor=profit_factor,
        net_pnl_inr=net_pnl,
        total_return_pct=total_return_pct,
        cagr_pct=cagr_pct,
        max_drawdown_inr=round(max_dd_inr, 2),
        max_drawdown_pct=round(max_dd_pct, 2),
        max_drawdown_duration_bars=max_dd_duration,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        calmar_ratio=calmar,
        payoff_ratio=payoff_ratio,
        avg_win_inr=avg_win,
        avg_loss_inr=avg_loss,
        expectancy_inr=expectancy,
        max_consecutive_wins=max_cw,
        max_consecutive_losses=max_cl,
        total_friction_inr=total_friction,
        friction_drag_pct=friction_drag_pct,
    )


def _bootstrap_indices(rng, n_trades: int, block_length: int) -> np.ndarray:
    """Sample overlapping contiguous blocks without inventing end-to-start adjacency."""
    n_blocks = (n_trades + block_length - 1) // block_length
    starts = rng.integers(0, n_trades - block_length + 1, size=n_blocks)
    return (starts[:, None] + np.arange(block_length)).reshape(-1)[:n_trades]


def _stress_path(pnls: np.ndarray, funding: np.ndarray, indices: np.ndarray,
                 starting_capital: float) -> tuple[float, float, bool, bool]:
    equity = hwm = starting_capital
    max_drawdown = 0.0
    funding_rejected = False
    for index in indices:
        if equity <= 0:
            break  # no further exposure once capital is exhausted
        if equity < funding[index]:
            funding_rejected = True
            continue
        equity += pnls[index]
        if not math.isfinite(equity):
            raise ValueError("Nonfinite resampled equity")
        hwm = max(hwm, equity)
        max_drawdown = max(max_drawdown, (hwm - equity) / hwm * 100.0)
    # Do not clip debt at zero. A gap on a short future can exceed deposited funds.
    return ((equity - starting_capital) / starting_capital * 100.0,
            max_drawdown, funding_rejected, equity <= 0)


def _run_monte_carlo(trades: List[BacktestTradeLog], starting_capital: float,
                     n_sims: int = 500, *, block_length: Optional[int] = None) -> MonteCarloResult:
    pnls = np.asarray([t.net_pnl for t in trades], dtype=float)
    requirements = [t.required_entry_capital for t in trades]
    if any(value is None for value in requirements):
        raise ValueError("Missing resampled entry funding evidence")
    funding = np.asarray(requirements, dtype=float)
    n_trades = len(pnls)
    if (not n_trades or type(n_sims) is not int or n_sims <= 0
            or not math.isfinite(starting_capital) or starting_capital <= 0
            or not np.isfinite(pnls).all() or not np.isfinite(funding).all()
            or (funding <= 0).any()):
        raise ValueError("Invalid resampling evidence")
    if block_length is None:
        block_length = min(n_trades, max(1, math.ceil(math.sqrt(n_trades))))
    if type(block_length) is not int or not 1 <= block_length <= n_trades:
        raise ValueError("Invalid bootstrap block length")

    rng = np.random.default_rng(42)
    outcomes = [_stress_path(pnls, funding, _bootstrap_indices(rng, n_trades, block_length),
                             starting_capital) for _ in range(n_sims)]
    final_returns, max_dds, funding_rejected, exhausted = np.asarray(outcomes, dtype=float).T
    return MonteCarloResult(
        simulations=n_sims,
        method="moving_block_funding_aware_v1",
        seed=42,
        sample_trades=n_trades,
        block_length=block_length,
        mean_return_pct=round(float(np.mean(final_returns)), 2),
        median_return_pct=round(float(np.median(final_returns)), 2),
        p5_return_pct=round(float(np.percentile(final_returns, 5)), 2),
        p95_return_pct=round(float(np.percentile(final_returns, 95)), 2),
        p95_max_drawdown_pct=round(float(np.percentile(max_dds, 95)), 2),
        prob_profit_pct=round(float(np.mean(final_returns > 0) * 100.0), 2),
        funding_rejection_path_pct=round(float(np.mean(funding_rejected) * 100.0), 2),
        capital_exhaustion_path_pct=round(float(np.mean(exhausted) * 100.0), 2),
    )


def run_adaptive_edge_comparison(
    candles: List[Dict[str, Any]],
    req: UnifiedBacktestRequest,
    data_source_label: Optional[str] = None,
    master_lot_sizes: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Runs both V1 Legacy Baseline and V2 Production-Hardened models over identical candles

    Returns side-by-side backtest results and attribution deltas.
    """
    req = UnifiedBacktestRequest.model_validate(req)
    if req.strategy != "adaptive_edge":
        raise ValueError("Adaptive Edge comparison requires the Adaptive Edge strategy")

    # Comparison chooses both versions explicitly.
    params = dict(req.strategy_params or {})
    _adaptive_edge_version(params)
    params.pop("version", None)
    v1_params = {"strategy_version": "v1_baseline"}
    req_v1 = req.model_copy(update={"strategy_params": v1_params})
    res_v1 = run_unified_backtest(
        candles, req_v1, data_source_label=data_source_label, master_lot_sizes=master_lot_sizes,
    )

    # 2. Run V2 Production Hardened
    v2_params = dict(params)
    v2_params["strategy_version"] = "v2_hardened"
    req_v2 = req.model_copy(update={"strategy_params": v2_params})
    res_v2 = run_unified_backtest(
        candles, req_v2, data_source_label=data_source_label, master_lot_sizes=master_lot_sizes,
    )

    # 3. Compute Comparative Delta Attribution
    stagnation_exits = sum(1 for t in res_v2.trades if t.exit_reason == "STAGNATION_DECAY")
    tranche_a_scaled = sum(1 for t in res_v2.trades if t.partial_exit_qty > 0)

    comparison = {
        "net_pnl_delta_inr": round(res_v2.metrics.net_pnl_inr - res_v1.metrics.net_pnl_inr, 2),
        "total_return_delta_pct": round(res_v2.metrics.total_return_pct - res_v1.metrics.total_return_pct, 2),
        "win_rate_delta_pct": round(res_v2.metrics.win_rate_pct - res_v1.metrics.win_rate_pct, 2),
        "profit_factor_v1": res_v1.metrics.profit_factor,
        "profit_factor_v2": res_v2.metrics.profit_factor,
        "max_drawdown_reduction_pct": round(res_v1.metrics.max_drawdown_pct - res_v2.metrics.max_drawdown_pct, 2),
        "sharpe_delta": (round(res_v2.metrics.sharpe_ratio - res_v1.metrics.sharpe_ratio, 2)
                         if res_v2.metrics.sharpe_ratio is not None and res_v1.metrics.sharpe_ratio is not None else None),
        "sortino_delta": (round(res_v2.metrics.sortino_ratio - res_v1.metrics.sortino_ratio, 2)
                          if res_v2.metrics.sortino_ratio is not None and res_v1.metrics.sortino_ratio is not None else None),
        "trades_v1": res_v1.metrics.total_trades,
        "trades_v2": res_v2.metrics.total_trades,
        "trade_count_delta": res_v2.metrics.total_trades - res_v1.metrics.total_trades,
        "stagnation_exits": stagnation_exits,
        "tranche_a_scaled": tranche_a_scaled,
        "friction_saved_inr": round(res_v1.metrics.total_friction_inr - res_v2.metrics.total_friction_inr, 2),
    }

    return {
        "v1": res_v1,
        "v2": res_v2,
        "comparison": comparison,
    }

