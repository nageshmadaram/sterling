"""GAMMA-UNWIND expiry/list and client HOI-1 strike selection."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable, Literal, Sequence

from app.core.exchange_calendar import EXCHANGE_VERIFIED_YEARS, holidays_in

from .config import CLIENT_TOP_N_OI, GammaMoveConfig

EPS = 1e-9
Side = Literal["PE", "CE"]

# The uploaded client config/nse_holidays.yaml (2026) equals the exchange list
# in app.core.exchange_calendar, so Gamma reads that one table instead of a
# third hand-copied list. Only exchange-verified years are loaded: for an
# unlisted year the reference calendar treats weekdays as trading days, and
# Gamma keeps exactly those counting semantics (no 2025 aggregator dates).
_NSE_HOLIDAYS = holidays_in(EXCHANGE_VERIFIED_YEARS)
_SMALL_TICK_BELOW = 250.0
_SMALL_TICK = 0.01
_STD_TICK = 0.05


def _is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day not in _NSE_HOLIDAYS


def is_trading_day(day: date) -> bool:
    """Public Gamma-Unwind calendar predicate."""
    return _is_trading_day(day)


def previous_trading_day(day: date, *, inclusive: bool = False) -> date:
    """Latest reference trading day before day, or including it."""
    current = day if inclusive else day - timedelta(days=1)
    while not _is_trading_day(current):
        current -= timedelta(days=1)
    return current


def recent_trading_days(day: date, count: int = 20) -> list[date]:
    """Newest-first reference trading sessions up to day."""
    out: list[date] = []
    current = day
    while len(out) < max(1, int(count)):
        if _is_trading_day(current):
            out.append(current)
        current -= timedelta(days=1)
    return out


def default_tick(ref_price: float) -> float:
    return _SMALL_TICK if float(ref_price) < _SMALL_TICK_BELOW else _STD_TICK


@dataclass(frozen=True)
class ListSpec:
    list_name: str
    side: Side
    expiry_date: date
    series: Literal["CURRENT", "NEXT"]


def trading_days_between(start: date, end: date) -> int:
    """Reference DTE: trading days with start < d <= end."""
    if end <= start:
        return 0
    n = 0
    day = start + timedelta(days=1)
    while day <= end:
        if _is_trading_day(day):
            n += 1
        day += timedelta(days=1)
    return n


def lists_for(trade_date: date, expiries: Iterable[str | date],
              cfg: GammaMoveConfig) -> list[ListSpec]:
    exps = sorted({
        e if isinstance(e, date) else date.fromisoformat(str(e)[:10])
        for e in expiries
    })
    current = next((e for e in exps if e >= trade_date), None)
    if current is None:
        return []
    dte = trading_days_between(trade_date, current)
    if dte > cfg.expiry_dte_threshold:
        return [
            ListSpec("BREAKDOWN-PE", "PE", current, "CURRENT"),
            ListSpec("BREAKOUT-CE", "CE", current, "CURRENT"),
        ]
    nxt = next((e for e in exps if e > current), None)
    if nxt is None:
        return []
    return [
        ListSpec("EXPIRY-PE", "PE", current, "CURRENT"),
        ListSpec("EXPIRY-CE", "CE", current, "CURRENT"),
        ListSpec("BREAKDOWN-PE", "PE", nxt, "NEXT"),
        ListSpec("BREAKOUT-CE", "CE", nxt, "NEXT"),
    ]


def in_band(strike: float, zone_edge: float, band_pct: float) -> bool:
    return abs(strike - zone_edge) * 100.0 <= band_pct * zone_edge + EPS


def select_strikes(rows: Sequence[dict], side: Side, ref_price: float,
                   zone_edge: float, lot_size: int | None,
                   cfg: GammaMoveConfig) -> list[dict]:
    """Reference Step 2 ranking, with the later requested HOI-1/HOI-2 update.

    Previous-session turnover is fail-open only when the broker cannot provide
    the previous volume/close values, matching the client reference.
    """
    candidates: list[dict] = []
    for row in rows:
        if str(row.get("option_type") or row.get("instrument_type") or "").upper() != side:
            continue
        strike = float(row.get("strike") or 0.0)
        oi = int(float(row.get("oi") or 0))
        if strike <= 0 or oi <= 0:
            continue
        if not (strike < ref_price if side == "PE" else strike > ref_price):
            continue
        if not in_band(strike, zone_edge, cfg.strike_band_pct):
            continue
        if lot_size is not None and lot_size > 0 and oi < cfg.min_oi_lots * lot_size - EPS:
            continue
        previous_volume = row.get("previous_volume")
        previous_close = row.get("previous_close")
        if (cfg.min_prev_turnover_rs > 0
                and previous_volume is not None
                and previous_close is not None
                and float(previous_volume) * float(previous_close)
                    < cfg.min_prev_turnover_rs - EPS):
            continue
        tick = float(row.get("tick_size") or default_tick(ref_price))
        premium = row.get("last_price", row.get("ltp"))
        if (cfg.min_premium_ticks > 0
                and (premium is None
                     or float(premium) < cfg.min_premium_ticks * tick - EPS)):
            continue
        candidates.append(row)
    candidates.sort(key=lambda row: (
        -int(float(row.get("oi") or 0)),
        abs(float(row.get("strike") or 0) - zone_edge),
        float(row.get("strike") or 0),
    ))
    total = len(candidates)
    out: list[dict] = []
    # Later operator-requested update selects top 2 contracts (HOI-1 and HOI-2) per stock/list.
    limit = getattr(cfg, "effective_top_n_oi", CLIENT_TOP_N_OI)
    for idx, row in enumerate(candidates[:limit], 1):
        item = dict(row)
        item["tag"] = f"HOI-{idx}"
        item["candidates_n"] = total
        out.append(item)
    return out
