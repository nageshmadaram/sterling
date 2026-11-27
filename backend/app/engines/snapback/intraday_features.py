"""Causal indicator feature calculations for Snapback intraday and scalping mode.

Enforces strict prefix causality:
- Features evaluated at completed bar boundary t use only observations up to t.
- 30-bar contiguous same-session warmup required before producing valid setup features.
- Baseline calculation computes Bollinger Bands (20, 2); EMA, ADX, ATR are computed
  only when requested by configuration experiment flags.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.engines.snapback.config import SnapbackConfig
from app.engines.snapback.intraday_models import FeatureSnapshot


def calculate_bollinger_bands(
    closes: List[float], period: int = 20, num_std: float = 2.0
) -> Tuple[float, float, float, float]:
    """Compute Bollinger mean, upper, lower, and sample std dev from a sequence of closes.

    Requires len(closes) >= period.
    """
    if len(closes) < period:
        return math.nan, math.nan, math.nan, math.nan

    window = closes[-period:]
    mean = sum(window) / float(period)
    variance = sum((x - mean) ** 2 for x in window) / float(period - 1 if period > 1 else 1)
    std_dev = math.sqrt(variance)

    upper = mean + num_std * std_dev
    lower = mean - num_std * std_dev

    return mean, upper, lower, std_dev


def calculate_ema(closes: List[float], period: int = 9) -> Optional[float]:
    """Compute EMA for the given closes sequence."""
    if len(closes) < period:
        return None
    multiplier = 2.0 / (period + 1)
    ema = sum(closes[:period]) / float(period)
    for price in closes[period:]:
        ema = (price - ema) * multiplier + ema
    return ema


def calculate_tr(high: float, low: float, prev_close: float) -> float:
    """Calculate True Range."""
    return max(high - low, abs(high - prev_close), abs(low - prev_close))


def calculate_atr(
    highs: List[float], lows: List[float], closes: List[float], period: int = 14
) -> Optional[float]:
    """Compute Average True Range (ATR) over period bars."""
    if len(closes) < period + 1:
        return None
    tr_values: List[float] = []
    for i in range(1, len(closes)):
        tr_values.append(calculate_tr(highs[i], lows[i], closes[i - 1]))
    if len(tr_values) < period:
        return None
    atr = sum(tr_values[:period]) / float(period)
    for tr in tr_values[period:]:
        atr = (atr * (period - 1) + tr) / float(period)
    return atr


def calculate_adx(
    highs: List[float], lows: List[float], closes: List[float], period: int = 14
) -> Optional[float]:
    """Compute Average Directional Index (ADX)."""
    if len(closes) < 2 * period + 1:
        return None

    tr_list: List[float] = []
    dm_pos_list: List[float] = []
    dm_neg_list: List[float] = []

    for i in range(1, len(closes)):
        up_move = highs[i] - highs[i - 1]
        down_move = lows[i - 1] - lows[i]

        dm_pos = up_move if (up_move > down_move and up_move > 0) else 0.0
        dm_neg = down_move if (down_move > up_move and down_move > 0) else 0.0

        tr_list.append(calculate_tr(highs[i], lows[i], closes[i - 1]))
        dm_pos_list.append(dm_pos)
        dm_neg_list.append(dm_neg)

    if len(tr_list) < period:
        return None

    # Initial Wilder smoothing
    tr_smooth = sum(tr_list[:period])
    dm_pos_smooth = sum(dm_pos_list[:period])
    dm_neg_smooth = sum(dm_neg_list[:period])

    dx_list: List[float] = []

    for i in range(period, len(tr_list)):
        tr_smooth = tr_smooth - (tr_smooth / period) + tr_list[i]
        dm_pos_smooth = dm_pos_smooth - (dm_pos_smooth / period) + dm_pos_list[i]
        dm_neg_smooth = dm_neg_smooth - (dm_neg_smooth / period) + dm_neg_list[i]

        di_pos = (dm_pos_smooth / tr_smooth * 100.0) if tr_smooth > 0 else 0.0
        di_neg = (dm_neg_smooth / tr_smooth * 100.0) if tr_smooth > 0 else 0.0

        di_diff = abs(di_pos - di_neg)
        di_sum = di_pos + di_neg
        dx = (di_diff / di_sum * 100.0) if di_sum > 0 else 0.0
        dx_list.append(dx)

    if len(dx_list) < period:
        return None

    adx = sum(dx_list[:period]) / float(period)
    for dx in dx_list[period:]:
        adx = (adx * (period - 1) + dx) / float(period)

    return adx


def verified_warmup_predecessor(earlier_ms: int, later_ms: int, interval_ms: int,
                                exchange: str, cas_eligible: bool) -> bool:
    """Two complete cash-market bars on the verified regular-session grid.

    Across sessions only the final complete grid bar and first complete bar
    of the next verified regular trading day may be adjacent. No filling of
    missing bars and no arbitrary overnight gap tolerance.
    """
    from app.core.session_calendar import next_trading_session, CalendarUnavailable
    from app.services.kite_engine.market_hours import session_phase, continuous_close
    ist = timezone(timedelta(hours=5, minutes=30))
    step = timedelta(milliseconds=interval_ms)
    try:
        earlier = datetime.fromtimestamp(earlier_ms/1000, ist)
        later = datetime.fromtimestamp(later_ms/1000, ist)
        def grid(end):
            opened = end.replace(hour=9, minute=15, second=0, microsecond=0)
            closed = datetime.combine(end.date(), continuous_close(
                end.date(), exchange, cas_eligible=cas_eligible), ist)
            elapsed = end-opened
            return (elapsed >= step and elapsed % step == timedelta(0)
                    and end <= closed
                    and session_phase(end-step, exchange=exchange, cas_eligible=cas_eligible) == "continuous"
                    and session_phase(end-timedelta(milliseconds=1), exchange=exchange,
                                      cas_eligible=cas_eligible) == "continuous"), opened, closed
        a, ao, ac = grid(earlier)
        b, bo, bc = grid(later)
        if not a or not b or earlier >= later:
            return False
        if earlier.date() == later.date():
            return later-earlier == step
        return (earlier == ao + ((ac-ao)//step)*step
                and later == bo+step
                and next_trading_session(earlier.date(), exchange) == later.date())
    except (CalendarUnavailable, ValueError, TypeError, OverflowError, OSError, ZeroDivisionError):
        return False


def build_feature_snapshot(
    completed_bars: List[Dict[str, Any]],
    cfg: SnapbackConfig,
    *,
    min_warmup_bars: int = 30,
    period: int = 20,
    warmup_exchange: str | None = None,
    cash_cas_eligible: bool = False,
) -> Optional[FeatureSnapshot]:
    """Extract causal features from a sequence of completed bars.

    Default: same-session contiguous history. An explicit cash exchange opts
    into a separate research hypothesis over verified adjacent sessions,
    with a fixed trailing warmup window to avoid unbounded history drift.
    """
    if len(completed_bars) < min_warmup_bars:
        return None

    ist = timezone(timedelta(hours=5, minutes=30))
    interval_ms = cfg.scalp_timeframe_minutes * 60_000
    if interval_ms <= 0 or warmup_exchange not in (None,"NSE","BSE"):
        return None
    needed = max(min_warmup_bars, period)

    def stamp(bar):
        value = bar["time"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("invalid timestamp")
        if not math.isfinite(value) or value <= 0:
            raise ValueError("invalid timestamp")
        milliseconds = value * 1000 if value < 1e11 else value
        if int(milliseconds) != milliseconds:
            raise ValueError("fractional timestamp")
        return int(milliseconds)

    try:
        ts_ms = stamp(completed_bars[-1])
        day = datetime.fromtimestamp(ts_ms / 1000, ist).date()
        tail = []
        expected = ts_ms
        later = None
        for bar in reversed(completed_bars):
            at = stamp(bar)
            if warmup_exchange is None:
                if at != expected or datetime.fromtimestamp(at / 1000, ist).date() != day:
                    break
            elif later is not None and not verified_warmup_predecessor(
                    at,later,interval_ms,warmup_exchange,cash_cas_eligible):
                break
            raw = [bar[key] for key in ("open", "high", "low", "close")]
            if any(isinstance(v,bool) for v in raw):
                break
            o, h, l, c = map(float,raw)
            if (not all(math.isfinite(v) and v > 0 for v in (o, h, l, c))
                    or l > min(o, c) or h < max(o, c)):
                break
            tail.append((h, l, c))
            expected -= interval_ms
            later = at
            if warmup_exchange is not None and len(tail) >= needed:
                break
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None
    if len(tail) < needed:
        return None
    highs, lows, closes = map(list, zip(*reversed(tail)))

    mean, upper, lower, std_dev = calculate_bollinger_bands(closes, period=period)
    if not math.isfinite(mean) or not math.isfinite(upper) or not math.isfinite(lower):
        return None

    available: List[str] = ["bollinger"]

    ema9 = calculate_ema(closes, period=9) if cfg.use_ema_confirmation else None
    if ema9 is not None:
        available.append("ema9")

    adx14 = calculate_adx(highs, lows, closes, period=14) if cfg.use_adx_filter else None
    if adx14 is not None:
        available.append("adx14")

    atr14 = calculate_atr(highs, lows, closes, period=14)

    return FeatureSnapshot(
        completed_bar_id=f"{ts_ms}",
        timestamp_ms=ts_ms,
        close=closes[-1],
        mean=mean,
        upper_band=upper,
        lower_band=lower,
        std_dev=std_dev,
        ema9=ema9,
        adx14=adx14,
        atr14=atr14,
        warmup_bars=len(tail),
        available_features=available,
    )
