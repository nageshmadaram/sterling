"""Honest options backtest for the Kite Sterling Kite Engine (workstream H).

Three data modes, all replaying the SAME signal logic the live engine uses
(Sterling Kite Engine full-alignment entries, red-count ``exit_mode`` exit):

  * ``synthetic`` — run the ST on the underlying's real multi-year candles. Each
    bar the option premium is priced with Black-Scholes (underlying + a fixed IV
    assumption + theta decay toward expiry). Full history, but the premium is
    MODELED — surfaced as an explicit caveat. This is the only mode that can test
    the strategy over real market history (expired strikes' premium is unfetchable).

  * ``real`` — run the ST directly on an actual fetched option-premium candle
    series (what live "derivatives" mode does). True prices, but limited to a
    currently-listed contract → short lookback, small-sample.

  * ``both`` — run synthetic over history AND real on the live contract, and report
    how far the BS model drifts from the real premium (calibration overlay).

Costs are modeled with a real Indian F&O-options charge schedule (STT on sell
premium, brokerage, exchange txn, GST, SEBI, stamp) so net results are honest.

Pure-ish: the engine functions take candle arrays and return result dicts. The
service layer fetches candles and calls in.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import List, Optional
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from app.engines.sterling_kite_engine import exits
from app.engines.sterling_kite_engine.config import SterlingKiteEngineConfig
from app.engines.sterling_kite_engine.regime import compute_regime, entry_transitions
from app.services.kite_engine.greeks import bs_price
from app.services import snapback_costs_v2 as _v2
from app.services.simulation import charges as _charges


# ── Indian options cost model ────────────────────────────────────────────────
@dataclass
class OptionCosts:
    """Per-leg charge schedule for NSE/BSE F&O *options*, as fractions of premium
    turnover unless noted. Defaults track the common 2026 retail schedule; the UI
    can override. STT applies to the SELL side only (on premium)."""
    brokerage_per_order: float = 20.0      # ₹ flat per order (typical discount broker)
    stt_sell_pct: Optional[float] = None   # None = effective-date statutory schedule
    exchange_txn_pct: float = _v2.EXCHANGE_TXN[(_v2.EXCHANGE_NFO, "OPTIONS")]  # NSE options, shared schedule
    gst_pct: float = 0.18                  # on (brokerage + exchange txn)
    sebi_pct: float = 0.000001             # ₹10 per crore
    stamp_pct: float = 0.00003             # 0.003% on buy side
    slippage_pct: float = 0.01             # 1% of premium per side (wide OTM spreads)

    def round_trip(self, entry_premium: float, exit_premium: float, qty: int, *, exit_ms: int | None = None) -> float:
        """Total charges (₹) for a buy-then-sell of ``qty`` units."""
        buy_turnover = entry_premium * qty
        sell_turnover = exit_premium * qty
        brokerage = self.brokerage_per_order * 2
        day = (datetime.fromtimestamp(exit_ms / 1000, ZoneInfo("Asia/Kolkata")).date()
               if exit_ms is not None else date.today())
        rate = _charges.stt_sell_rate(_charges.KIND_OPTION, day)
        stt = sell_turnover * (rate if self.stt_sell_pct is None else self.stt_sell_pct)
        exch = (buy_turnover + sell_turnover) * self.exchange_txn_pct
        sebi = (buy_turnover + sell_turnover) * self.sebi_pct
        gst = (brokerage + exch + sebi) * self.gst_pct
        stamp = buy_turnover * self.stamp_pct
        slip = (buy_turnover + sell_turnover) * self.slippage_pct
        return brokerage + stt + exch + gst + sebi + stamp + slip


@dataclass
class FuturesCosts:
    """Per-leg charge schedule for NSE/BSE F&O *futures*, as fractions of turnover.

    Not a variant of :class:`OptionCosts` — the two differ in the places that decide
    whether a strategy is profitable. Futures turnover is NOTIONAL (contract value),
    not premium, so a rate that is negligible on a ₹120 option premium is the whole
    edge on a ₹24,000 index future. STT on the sell side is 0.05% of notional (from
    2026-04-01; dated via ``simulation.charges.stt_sell_rate``) against 0.15% on option premium, and the exchange charge is ~20x smaller. Passing OptionCosts
    to a futures replay understates nothing — it overstates costs by roughly an order
    of magnitude and would reject a strategy that works.

    ``slippage_pct`` is the one number here that is not a published rate. It is an
    assumption, and results should be reported across a range of it rather than at
    one flattering value.
    """
    brokerage_per_order: float = 20.0      # ₹ flat per order (typical discount broker)
    stt_sell_pct: Optional[float] = None   # None = effective-date statutory schedule
    exchange_txn_pct: float = _v2.EXCHANGE_TXN[(_v2.EXCHANGE_NFO, "FUTURES")]  # NSE futures, shared schedule
    gst_pct: float = 0.18                  # on (brokerage + exchange txn + sebi)
    sebi_pct: float = 0.000001             # ₹10 per crore
    stamp_pct: float = 0.00002             # 0.002% on the buy side
    slippage_pct: float = 0.0002           # ASSUMPTION: ~1 index-future tick per side

    def round_trip(self, entry_price: float, exit_price: float, qty: int, *,
                   exit_ms: int | None = None) -> float:
        """Total charges (₹) for a buy-then-sell of ``qty`` units of notional."""
        buy_turnover = entry_price * qty
        sell_turnover = exit_price * qty
        brokerage = self.brokerage_per_order * 2
        day = (datetime.fromtimestamp(exit_ms / 1000, ZoneInfo("Asia/Kolkata")).date()
               if exit_ms is not None else date.today())
        # STT on the sale of a futures contract, from the shared dated schedule
        # (0.05% from 2026-04-01, 0.02% from 2024-10-01, 0.0125% from 2023-04-01).
        rate = _charges.stt_sell_rate(_charges.KIND_FUTURE, day)
        stt = sell_turnover * (rate if self.stt_sell_pct is None else self.stt_sell_pct)
        exch = (buy_turnover + sell_turnover) * self.exchange_txn_pct
        sebi = (buy_turnover + sell_turnover) * self.sebi_pct
        gst = (brokerage + exch + sebi) * self.gst_pct
        stamp = buy_turnover * self.stamp_pct
        slip = (buy_turnover + sell_turnover) * self.slippage_pct
        return brokerage + stt + exch + gst + sebi + stamp + slip


@dataclass
class BacktestTrade:
    entry_ms: int
    exit_ms: int
    direction: str          # long-call / long-put
    entry_premium: float
    exit_premium: float
    qty: int
    gross_pnl: float
    costs: float
    net_pnl: float
    bars_held: int
    exit_reason: str


@dataclass
class BacktestStats:
    trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    gross_pnl: float = 0.0
    total_costs: float = 0.0
    net_pnl: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    max_drawdown: float = 0.0
    sharpe: float = 0.0
    return_pct: float = 0.0
    final_capital: float = 0.0


@dataclass
class BacktestRun:
    mode: str
    caveat: str
    trades: List[BacktestTrade] = field(default_factory=list)
    equity_curve: List[float] = field(default_factory=list)
    stats: BacktestStats = field(default_factory=BacktestStats)
    policy_rejections: dict = field(default_factory=dict)
    unresolved_positions: List[dict] = field(default_factory=list)
    evidence_class: str = "NATIVE_SIGNAL_OHLC_MODEL"
    authoritative_profitability: bool = False


def _terminal_valuation(trade: BacktestTrade) -> dict:
    """A terminal mark is not a completed execution or realized P&L."""
    return {
        "entry_ms": trade.entry_ms, "mark_ms": trade.exit_ms,
        "direction": trade.direction, "entry_premium": trade.entry_premium,
        "mark_premium": trade.exit_premium, "qty": trade.qty,
        "modeled_gross_pnl": trade.gross_pnl,
        "estimated_round_trip_costs": trade.costs,
        "modeled_liquidation_pnl": trade.net_pnl,
        "bars_held": trade.bars_held, "reason": trade.exit_reason,
        "verified_fill": False,
    }


def _stats_from_trades(trades: List[BacktestTrade], starting_capital: float) -> tuple:
    """Compute summary stats + equity curve from a trade list."""
    stats = BacktestStats(final_capital=starting_capital)
    equity = [starting_capital]
    if not trades:
        return stats, equity

    cap = starting_capital
    peak = starting_capital
    max_dd = 0.0
    wins = [t.net_pnl for t in trades if t.net_pnl > 0]
    losses = [t.net_pnl for t in trades if t.net_pnl <= 0]
    rets = []
    for t in trades:
        prev = cap
        cap += t.net_pnl
        equity.append(cap)
        rets.append((cap - prev) / prev if prev > 0 else 0.0)
        peak = max(peak, cap)
        if peak > 0:
            max_dd = max(max_dd, (peak - cap) / peak)

    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    stats.trades = len(trades)
    stats.wins = len(wins)
    stats.losses = len(losses)
    stats.win_rate = len(wins) / len(trades) if trades else 0.0
    stats.gross_pnl = round(sum(t.gross_pnl for t in trades), 2)
    stats.total_costs = round(sum(t.costs for t in trades), 2)
    stats.net_pnl = round(sum(t.net_pnl for t in trades), 2)
    stats.profit_factor = round(gross_win / gross_loss, 3) if gross_loss > 0 else (
        float("inf") if gross_win > 0 else 0.0)
    stats.expectancy = round(stats.net_pnl / len(trades), 2)
    stats.avg_win = round(np.mean(wins), 2) if wins else 0.0
    stats.avg_loss = round(np.mean(losses), 2) if losses else 0.0
    stats.max_drawdown = round(max_dd * 100, 2)
    if len(rets) > 1 and np.std(rets) > 0:
        stats.sharpe = round(float(np.mean(rets) / np.std(rets)), 3)
    stats.final_capital = round(cap, 2)
    stats.return_pct = round((cap - starting_capital) / starting_capital * 100, 2)
    return stats, [round(e, 2) for e in equity]


def _exit_bar(r, entry_i: int, want: int, longs, shorts, exit_mode: str, n: int,
              cfg: SterlingKiteEngineConfig, trail_target: str, is_stock: bool = False) -> tuple:
    """First exit bar after ``entry_i``, using the SAME rule the live engine runs.

    Delegates to ``sterling_kite_engine.exits.resolve_exit`` so the replay cannot drift
    from the scanner: red counter OR trailing-stop breach, whichever fires first. This
    used to be a local red-count-only copy annotated "identical to the live
    scanner.is_active loop" — true when written, and silently false the moment the live
    loop gained the trail rule. Returns ``(exit_i, reason)``; an entry that never exits
    is closed at the series end, as before.
    """
    effective = replace(cfg, exit_mode=exit_mode, trail_target=trail_target)
    direction = "long" if want == 1 else "short"
    exit_i, reason = exits.resolve_exit(r, direction, entry_i, n - 1, effective, longs, shorts, is_stock=is_stock)
    if exit_i is None:
        return n - 1, "series end"
    return int(exit_i), reason


def _valid_replay_times(timestamps) -> bool:
    return all(type(t) is int or isinstance(t,np.integer) for t in timestamps) and all(
        0 < int(t) < 253402300799000 for t in timestamps)


def _policy_exit_open(timestamps_ms, signal_i, entry_i, cfg, *, exchange, expiry, cash_signal):
    """Return a scheduled early-exit bar index, or None if the tape ends first.

    Use the live frozen deadline and a regular-session grid. For coarse OHLC,
    exit at the scheduled bar OPEN at/before the deadline, never its later close.
    A missing scheduled observation with subsequent data is an unresolved replay,
    not a fill at the last available price. No price enters this calculation.
    """
    from app.core import mode_execution as policy
    from app.core.session_calendar import is_trading_session, next_trading_session
    from app.services.kite_engine.market_hours import entry_block_reason

    ist = ZoneInfo("Asia/Kolkata")
    now = datetime.fromtimestamp(timestamps_ms[entry_i] / 1000, ist)
    signal = datetime.fromtimestamp(timestamps_ms[signal_i] / 1000, ist)
    minutes = policy.timeframe_minutes(cfg.horizon_mode, cfg.signal_timeframe_minutes)
    if (now.date() != signal.date()
            or timestamps_ms[entry_i] - timestamps_ms[signal_i] != minutes * 60000):
        return None, "signal_not_contiguous"
    if not is_trading_session(now.date(), exchange):
        return None, "entry_not_trading_session"
    reason = entry_block_reason(now, exchange=exchange, cash_signal=cash_signal)
    if reason:
        return None, reason
    plan = policy.freeze_policy("sterling-kite", cfg.horizon_mode, now, exchange=exchange)
    if cfg.horizon_mode == "overnight":
        reason = policy.carry_entry_refusal(plan, expiry=expiry or "", now=now, stop_mode="both")
        if reason:
            return None, reason
    deadline = datetime.fromtimestamp(plan["hard_exit_ms"] / 1000, ist)
    # Never carry an exact listed contract beyond its final session. Synthetic
    # expiry remains a separate modeled horizon, not a listed expiry.
    if expiry:
        expiration = date.fromisoformat(str(expiry)[:10])
        if expiration < now.date() or not is_trading_session(expiration, exchange):
            return None, "invalid_expiry_session"
        deadline = min(deadline, datetime.combine(expiration, time(15, 15), tzinfo=ist))
    if plan["no_weekend_carry"]:
        day = now.date()
        while day <= deadline.date():
            following = next_trading_session(day, exchange)
            if (following - day).days > 1:
                deadline = min(deadline, datetime.combine(day, time(15, 20), tzinfo=ist))
                break
            day = following
    session_open = datetime.combine(deadline.date(), time(9, 15), tzinfo=ist)
    # A deadline outside the regular grid is not safe to extrapolate.
    if deadline < session_open:
        return None, "deadline_outside_regular_session"
    grid_minutes = int((deadline - session_open).total_seconds() // (60 * minutes)) * minutes
    target = session_open + timedelta(minutes=grid_minutes)
    target_ms = int(target.timestamp() * 1000)
    if target_ms <= timestamps_ms[entry_i]:
        return None, "holding_window_below_replay_resolution"
    index = int(np.searchsorted(timestamps_ms, target_ms, side="left"))
    if index >= len(timestamps_ms):
        return None, ""  # explicit terminal mark; deadline not observed
    if timestamps_ms[index] != target_ms:
        raise ValueError("Missing scheduled policy-exit candle; replay cannot establish liquidation")
    return index, ""


def _policy_admission(timestamps_ms, signal_i, entry_i, cfg, *, exchange, expiry, cash_signal,
                      entries_by_day, rejections):
    from app.core.horizon import timeline_for
    from app.core.session_calendar import CalendarUnavailable
    from app.core.trade_horizon import HorizonUnavailable
    day = datetime.fromtimestamp(timestamps_ms[entry_i] / 1000, ZoneInfo("Asia/Kolkata")).date()
    if entries_by_day.get(day, 0) >= timeline_for(cfg.horizon_mode).max_new_entries_per_session:
        reason, index = "mode_daily_entry_cap", None
    else:
        try:
            index, reason = _policy_exit_open(timestamps_ms, signal_i, entry_i, cfg,
                                               exchange=exchange, expiry=expiry, cash_signal=cash_signal)
        except (CalendarUnavailable, HorizonUnavailable):
            index, reason = None, "mode_calendar_or_horizon_unavailable"
    if reason:
        rejections[reason] = rejections.get(reason, 0) + 1
    return index, reason, day


def replay_premium_series(
    *,
    timestamps_ms: List[int],
    premium_open: List[float],
    premium_high: List[float],
    premium_low: List[float],
    premium_close: List[float],
    cfg: SterlingKiteEngineConfig,
    trail_target: str,
    exit_mode: str = "one_red",
    qty: int,
    costs: OptionCosts,
    starting_capital: float,
    direction_label: str = "long",
    side: str = "long",
    entry_from: Optional[str] = None,
    is_stock: bool = False,
    enforce_horizon: bool = False,
    policy_exchange: str = "NFO",
    contract_expiry: Optional[str] = None,
) -> BacktestRun:
    """Replay the ST on a PREMIUM series (the 'real' mode, and the inner loop the
    'synthetic' mode reuses on its modeled premium series). BUY on a fresh up-
    transition of the premium's own SuperTrend; exit on the red-count ``exit_mode``.

    ``side`` selects which transition opens a trade. ``"long"`` is the options
    behaviour and the default, so every existing caller is unchanged. ``"short"``
    is only meaningful for a vehicle that can actually be sold short — futures —
    and it is not a sign flip on the result: the entry signal is the DOWN
    transition, the resting stop sits ABOVE price so a gap fills no BETTER than
    the open, and the exit machinery is asked about a short. Getting any one of
    those three wrong produces a plausible-looking equity curve that no order
    could have made.
    """
    if side not in ("long", "short"):
        raise ValueError("side must be 'long' or 'short'")
    if entry_from not in (None, "long", "short"):
        raise ValueError("entry_from must be None, 'long' or 'short'")
    o = np.asarray(premium_open, float)
    h = np.asarray(premium_high, float)
    l = np.asarray(premium_low, float)
    c = np.asarray(premium_close, float)
    n = len(c)
    if (not all(len(x) == n for x in (o, h, l, timestamps_ms))
            or not all(np.isfinite(x).all() for x in (o, h, l, c))
            or any(np.any(x <= 0) for x in (o, h, l, c))
            or np.any(l > np.minimum(o, c)) or np.any(h < np.maximum(o, c))
            or not _valid_replay_times(timestamps_ms)
            or np.any(np.diff(timestamps_ms) <= 0)
            or type(qty) is not int or qty <= 0
            or isinstance(starting_capital,bool) or not np.isfinite(starting_capital)
            or starting_capital <= 0):
        raise ValueError("invalid raw OHLC, timestamps, quantity or capital")
    trades: List[BacktestTrade] = []
    unresolved_positions: List[dict] = []
    if n <= cfg.warmup + 2:
        run = BacktestRun(mode="", caveat="Raw next-open entries; gap-aware stops; OHLC execution/slippage estimates, not observed fills.")
        run.stats, run.equity_curve = _stats_from_trades(trades, starting_capital)
        return run

    r = compute_regime(o, h, l, c, cfg)
    longs, shorts = entry_transitions(r)     # premium up-transition = BUY
    is_long = side == "long"
    want = 1 if is_long else -1
    # ``entry_from`` decouples WHICH signal opens a trade from WHICH WAY the trade
    # is taken. Only a research path uses it: the forward-return study found the
    # bear alignment is anti-predictive — price RISES after it — so "buy the bear
    # signal" is a hypothesis that has to be testable without editing the engine.
    # Exits still resolve for the side actually held.
    entries = (longs if is_long else shorts) if entry_from is None else (
        longs if entry_from == "long" else shorts)
    entries_by_day, rejections = {}, {}

    i = 0
    while i < n:
        if not entries[i]:
            i += 1
            continue
        # The signal becomes known at close; entry is next observed raw open.
        signal_i = i
        entry_i = i + 1
        if entry_i >= n:
            break
        policy_i, day = None, None
        if enforce_horizon:
            if cfg.horizon_mode in ("overnight", "swing") and not contract_expiry:
                rejections["listed_expiry_unavailable"] = rejections.get("listed_expiry_unavailable", 0) + 1
                i += 1
                continue
            policy_i, refusal, day = _policy_admission(
                timestamps_ms, signal_i, entry_i, cfg, exchange=policy_exchange,
                expiry=contract_expiry, cash_signal=False, entries_by_day=entries_by_day, rejections=rejections)
            if refusal:
                i += 1
                continue
        entry_px = float(o[entry_i])
        # Scheduled policy exit is at open; do not inspect that bar's later extrema.
        exit_limit = policy_i if policy_i is not None else n
        exit_signal_i, reason = _exit_bar(r, signal_i, want, longs, shorts, exit_mode, exit_limit, cfg, trail_target, is_stock)
        if policy_i is not None and (reason == "series end" or
                                     (not reason.startswith("trail breach") and exit_signal_i + 1 >= policy_i)):
            exit_i, exit_px = policy_i, float(o[policy_i])
            reason = "scheduled policy exit (OHLC open estimate)"
        elif reason.startswith("trail breach"):
            exit_i = exit_signal_i
            # Gap-aware stop: resting stop fills no better than the opening gap.
            # For a short the stop is ABOVE price, so "no better" is the MAXIMUM.
            effective = replace(cfg, exit_mode=exit_mode, trail_target=trail_target)
            level = exits.ratcheted_trail_level(r, side, signal_i, exit_i - 1, effective)
            exit_px = (min(float(o[exit_i]), level) if is_long
                       else max(float(o[exit_i]), level))
        elif reason == "series end":
            exit_i, exit_px = n - 1, float(o[-1])
            reason = "series-end mark (not a verified executable exit)"
        else:
            exit_i = exit_signal_i + 1
            if exit_i >= n:
                exit_i, exit_px = n - 1, float(o[-1])
                reason = "series-end mark (not a verified executable exit)"
            else:
                exit_px = float(o[exit_i])
        if entry_px * qty > starting_capital + sum(t.net_pnl for t in trades):
            i += 1
            continue
        gross = (exit_px - entry_px) * qty if is_long else (entry_px - exit_px) * qty
        ch = costs.round_trip(entry_px, exit_px, qty, exit_ms=int(timestamps_ms[exit_i]))
        trade = BacktestTrade(
            entry_ms=int(timestamps_ms[entry_i]), exit_ms=int(timestamps_ms[exit_i]),
            direction=direction_label if is_long else "short",
            entry_premium=round(entry_px, 2),
            exit_premium=round(exit_px, 2), qty=qty,
            gross_pnl=round(gross, 2), costs=round(ch, 2), net_pnl=round(gross - ch, 2),
            bars_held=exit_i - entry_i, exit_reason=reason)
        if reason.startswith("series-end mark"):
            unresolved_positions.append(_terminal_valuation(trade))
        else:
            trades.append(trade)
        if enforce_horizon:
            entries_by_day[day] = entries_by_day.get(day, 0) + 1
        i = exit_i + 1   # no overlapping positions

    run = BacktestRun(mode="", caveat="Raw next-open entries; gap-aware stops; OHLC execution/slippage estimates, not observed fills.")
    run.trades = trades
    run.unresolved_positions = unresolved_positions
    run.policy_rejections = rejections
    run.stats, run.equity_curve = _stats_from_trades(trades, starting_capital)
    return run


def synthesize_premium(
    *,
    underlying_close: List[float],
    strike: float,
    iv: float,
    dte_days_start: float,
    bars_per_day: float,
    option_type: str,
) -> List[float]:
    """Model an option premium path from the underlying close path via Black-
    Scholes, decaying DTE one bar at a time (captures theta). Returns a premium
    close series aligned to ``underlying_close``."""
    out = []
    for k, spot in enumerate(underlying_close):
        dte = max(0.0, dte_days_start - k / max(bars_per_day, 1e-9))
        out.append(bs_price(spot=float(spot), strike=float(strike), dte_days=dte,
                            iv=float(iv), option_type=option_type))
    return out


def run_synthetic(
    *,
    timestamps_ms: List[int],
    u_open: List[float], u_high: List[float], u_low: List[float], u_close: List[float],
    cfg: SterlingKiteEngineConfig,
    trail_target: str,
    exit_mode: str = "two_red",
    iv: float,
    dte_days: float,
    bars_per_day: float,
    moneyness_offset_pct: float,
    qty: int,
    costs: OptionCosts,
    starting_capital: float,
    is_stock: bool = False,
    enforce_horizon: bool = False,
    policy_exchange: str = "NFO",
) -> BacktestRun:
    """Synthetic mode: ST on the UNDERLYING decides direction/entries; the option
    premium each bar is modeled with BS. For each entry we pick an ATM(+offset)
    call (bull) or put (bear) and price its premium path forward to the exit."""
    o = np.asarray(u_open, float)
    h = np.asarray(u_high, float)
    l = np.asarray(u_low, float)
    c = np.asarray(u_close, float)
    n = len(c)
    if (not all(len(x) == n for x in (o, h, l, timestamps_ms))
            or not all(np.isfinite(x).all() for x in (o, h, l, c))
            or any(np.any(x <= 0) for x in (o, h, l, c))
            or np.any(l > np.minimum(o, c)) or np.any(h < np.maximum(o, c))
            or not _valid_replay_times(timestamps_ms)
            or np.any(np.diff(timestamps_ms) <= 0)
            or not np.isfinite([starting_capital, iv, dte_days, bars_per_day, moneyness_offset_pct]).all()
            or type(qty) is not int or qty <= 0 or starting_capital <= 0 or iv <= 0 or dte_days <= 0 or bars_per_day <= 0):
        raise ValueError("invalid synthetic replay inputs")
    trades: List[BacktestTrade] = []
    unresolved_positions: List[dict] = []
    if n <= cfg.warmup + 2:
        run = BacktestRun(mode="synthetic", caveat="Insufficient history for warmed-up signals",
                          evidence_class="NATIVE_SIGNAL_SYNTHETIC_PREMIUM")
        run.stats, run.equity_curve = _stats_from_trades(trades, starting_capital)
        return run

    r = compute_regime(o, h, l, c, cfg)
    longs, shorts = entry_transitions(r)
    entries_by_day, rejections = {}, {}

    i = 0
    while i < n:
        is_long = longs[i]
        is_short = shorts[i]
        if not (is_long or is_short):
            i += 1
            continue
        opt_type = "CE" if is_long else "PE"
        signal_i = i
        entry_i = signal_i + 1
        if entry_i >= n:
            break
        # Strike selection uses the completed signal bar. Execution is at the
        # next observed open, not the close that generated the signal.
        spot0 = float(o[entry_i])
        sign = 1.0 if is_long else -1.0
        strike = round(float(c[signal_i]) * (1.0 + sign * moneyness_offset_pct / 100.0), 0)
        if strike <= 0:
            raise ValueError("invalid synthetic strike")
        want = 1 if is_long else -1
        # Model a calendar-time horizon, NOT a listed exchange expiry. Never
        # keep pricing a zero-DTE contract through later market sessions.
        expiry_ms = timestamps_ms[entry_i] + dte_days * 86400000
        policy_i, day = None, None
        if enforce_horizon:
            # A synthetic expiry cannot establish listed-contract eligibility.
            if cfg.horizon_mode == "overnight":
                rejections["overnight_listed_expiry_unavailable"] = rejections.get("overnight_listed_expiry_unavailable", 0) + 1
                i += 1
                continue
            policy_i, refusal, day = _policy_admission(
                timestamps_ms, signal_i, entry_i, cfg, exchange=policy_exchange,
                expiry=None, cash_signal=True, entries_by_day=entries_by_day, rejections=rejections)
            if refusal:
                i += 1
                continue
        # Only complete bars ending by the modeled expiry may contribute
        # intrabar extrema or closing signals. A bar starting at/before the
        # expiry is not automatically a valid completed observation.
        interval_ms = int(375*60_000/bars_per_day)
        last_valid_i = int(np.searchsorted(timestamps_ms, expiry_ms-interval_ms, side="right")) - 1
        if last_valid_i < entry_i:
            rejections["model_horizon_below_replay_resolution"] = rejections.get("model_horizon_below_replay_resolution",0)+1
            i += 1
            continue
        last_valid_i = min(last_valid_i, n - 1)
        if policy_i is not None and policy_i > last_valid_i:
            policy_i = None
        exit_limit = policy_i if policy_i is not None else last_valid_i + 1
        exit_signal_i, reason = _exit_bar(
            r, signal_i, want, longs, shorts, exit_mode, exit_limit,
            cfg, trail_target, is_stock)
        if policy_i is not None and (reason == "series end" or
                                     (not reason.startswith("trail breach") and exit_signal_i + 1 >= policy_i)):
            exit_i, exit_spot = policy_i, float(o[policy_i])
            reason = "scheduled policy exit (OHLC open estimate)"
        elif reason.startswith("trail breach"):
            exit_i = exit_signal_i
            effective = replace(cfg, exit_mode=exit_mode, trail_target=trail_target)
            level = exits.ratcheted_trail_level(r, "long" if is_long else "short",
                                              signal_i, exit_i - 1, effective)
            exit_spot = min(float(o[exit_i]), level) if is_long else max(float(o[exit_i]), level)
        elif reason == "series end" or exit_signal_i + 1 > last_valid_i:
            exit_i = last_valid_i
            # Use the observed opening mark at its actual timestamp rather
            # than valuing a later close as though it was known at the open.
            exit_spot = float(o[exit_i])
            reason = "model horizon mark" if last_valid_i < n - 1 else "series-end mark"
        else:
            exit_i = exit_signal_i + 1
            exit_spot = float(o[exit_i])
        held = exit_i - entry_i
        exit_dte = max(0.0, (expiry_ms - timestamps_ms[exit_i]) / 86400000)
        entry_px = bs_price(spot=spot0, strike=strike, dte_days=dte_days, iv=iv, option_type=opt_type)
        if not np.isfinite(entry_px) or entry_px <= 0 or entry_px * qty > starting_capital + sum(t.net_pnl for t in trades):
            i += 1
            continue
        exit_px = bs_price(spot=exit_spot, strike=strike, dte_days=exit_dte, iv=iv, option_type=opt_type)
        gross = (exit_px - entry_px) * qty
        ch = costs.round_trip(entry_px, exit_px, qty, exit_ms=int(timestamps_ms[exit_i]))
        trade = BacktestTrade(
            entry_ms=int(timestamps_ms[entry_i]), exit_ms=int(timestamps_ms[exit_i]),
            direction="long-call" if is_long else "long-put",
            entry_premium=round(entry_px, 2), exit_premium=round(exit_px, 2), qty=qty,
            gross_pnl=round(gross, 2), costs=round(ch, 2), net_pnl=round(gross - ch, 2),
            bars_held=held, exit_reason=reason)
        if reason in {"model horizon mark", "series-end mark"}:
            unresolved_positions.append(_terminal_valuation(trade))
        else:
            trades.append(trade)
        if enforce_horizon:
            entries_by_day[day] = entries_by_day.get(day, 0) + 1
        # A model horizon mark has no observed liquidation. Do not reuse its
        # unresolved premium/cash to open further simulated positions.
        if unresolved_positions:
            break
        i = exit_i + 1

    run = BacktestRun(
        mode="synthetic",
        evidence_class="NATIVE_SIGNAL_SYNTHETIC_PREMIUM",
        caveat=("Premium is MODELED (Black-Scholes, fixed IV "
                f"{iv:.0%}, calendar-time theta decay) — not real fills. Next-open entry; "
                "close-derived exits fill at next open, trail breaches use a gap-aware underlying "
                "proxy. Horizon/series-end marks remain unresolved, not completed trades. Model horizon is not a listed expiry. "
                "Tests the SIGNAL over underlying history; not live-contract premium evidence."))
    run.trades = trades
    run.unresolved_positions = unresolved_positions
    run.policy_rejections = rejections
    run.stats, run.equity_curve = _stats_from_trades(trades, starting_capital)
    return run
