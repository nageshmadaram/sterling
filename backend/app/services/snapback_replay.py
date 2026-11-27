"""Daily replay positions settled by the same engine as Snapback history.

Only a completed session is handed to the exit engine. Positions retain their
last daily valuation intraday; partial bars cannot advance their horizon.
"""
from dataclasses import replace
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np

from app.engines.option_contracts import spec_for
from app.engines.snapback import features, to_bars
from app.engines.snapback.backtest import CostModel, _run_one, _value
from app.engines.snapback.hedge import FuturesCost, rolling_beta
from app.engines.snapback.models import IST
from app.engines.snapback.regime import gate_for


def cost_for(runner, symbol):
    from app.services.simulation import _apply_friction
    buy, _, _ = _apply_friction(100, 100, symbol, runner._config, strategy='snapback')
    if runner._config.friction_mode == 'ideal':
        return CostModel(brokerage_per_order=0, stt_sell_pct=0, exchange_pct=0,
                         gst_pct=0, misc_pct=0, slippage_pct=0)
    return CostModel(slippage_pct=buy - 100)


def entry_ready(runner, symbol, bar, cfg):
    if cfg.hedge_mode == 'none':
        return True
    from app.services.simulation import _asof_symbol_bars, _snapback_daily_tape
    asof = bar['time']
    market_rows = _asof_symbol_bars(getattr(runner, '_snapback_market_bars', None)
                                   or getattr(runner, '_candles', []), 'NIFTY', asof)
    session_nifty = getattr(runner, '_session_bars', {}).get('NIFTY') or []
    if session_nifty:
        m_times = {b['time'] for b in market_rows if isinstance(b, dict) and 'time' in b}
        market_rows = list(market_rows) + [b for b in session_nifty if isinstance(b, dict) and b.get('time', 0) <= asof and b.get('time') not in m_times]
    has_same_time = any(isinstance(b, dict) and b.get('time') == asof for b in market_rows)
    if not has_same_time:
        if isinstance(bar, dict) and bar.get('symbol') == 'NIFTY':
            market_rows = list(market_rows) + [bar]
        else:
            from app.services.ohlcv_store import get_candles_bulk
            res = getattr(getattr(runner, '_config', None), 'resolution', None) or '5m'
            nifty_bulk = get_candles_bulk(['NIFTY'], res, limit_per_symbol=1, since=asof, until=asof + 300)
            n_bars = nifty_bulk.get('NIFTY', [])
            if n_bars:
                nb = dict(n_bars[0])
                nb['symbol'] = 'NIFTY'
                market_rows = list(market_rows) + [nb]
    market = to_bars(_snapback_daily_tape('NIFTY', market_rows, asof, runner))
    stock = to_bars(_snapback_daily_tape(symbol, [bar], asof, runner))
    day = datetime.fromtimestamp(asof, IST).date().isoformat()
    if day not in rolling_beta(stock, market):
        runner._strategy_notes['snapback'] = f'{symbol}: required NIFTY history or opening observation missing; hedged entry blocked'
        return False
    return True




def attach(runner, trade, signal, cfg, leg, at):
    from app.services.simulation import _snapback_daily_tape
    rows = _snapback_daily_tape(trade.underlying, [], at.timestamp(), runner)
    signal_candle = signal.get('snapback_signal_candle')
    if signal_candle is not None:
        rows = [r for r in rows if datetime.fromtimestamp(r['time'], IST).date().isoformat() < signal['snapback_day']]
        rows.append(dict(signal_candle))
    indices = [i for i, b in enumerate(rows)
               if datetime.fromtimestamp(b['time'], IST).date().isoformat() == signal['snapback_day']]
    if not indices:
        raise ValueError('Snapback entry has no confirmed signal session')
    model_cfg = replace(cfg, sizing_mode='LOTS', lots=trade.lots,
                        max_lots=max(cfg.max_lots, trade.lots))
    positions = getattr(runner, '_snapback_positions', None)
    if positions is None:
        positions = runner._snapback_positions = {}
    positions[trade.trade_id] = {
        'rows': [dict(b) for b in rows], 'index': indices[-1],
        'cfg': model_cfg, 'iv': signal['snapback_iv'], 'side': signal['snapback_side'],
        'cost': cost_for(runner, trade.underlying),
    }
    trade.premium_model = {
        'iv': signal['snapback_iv'], 'dte': cfg.min_dte, 'sessions': 0,
        'short_strike': leg.get('short_strike', 0),
        'smile_slope': cfg.smile_slope, 'smile_itm_slope': cfg.smile_itm_slope,
    }
    # Keep entry, exits and their cost model in the same units and precision.
    trade.raw_entry = value(trade, trade.spot_entry)
    trade.entry_price = positions[trade.trade_id]['cost'].fill(trade.raw_entry, 'buy')
    trade.stop_loss = trade.entry_price * (1 - cfg.premium_stop_pct / 100)
    trade.target_price = value(trade, trade.spot_target)
    trade.slippage = round((trade.entry_price - trade.raw_entry) * trade.quantity, 2)
    trade.mark_price = trade.entry_price
    trade.raw_mark = trade.raw_entry
    if getattr(trade, 'leg_delta', None) is None:
        trade.leg_delta = leg.get('delta') or 0.71


def value(trade, spot):
    m = trade.premium_model
    return float(_value(spot, trade.strike, m['short_strike'],
                        max(m['dte'] - m['sessions'], 1) / 365,
                        m['iv'], trade.opt_type == 'CE', m['smile_slope'],
                        trade.spot_entry, m['smile_itm_slope']))


def settle(runner, trade, candle, at):
    """Update one position from a closed daily prefix, with no future rows."""
    from app.services.simulation import _asof_symbol_bars, _snapback_daily_tape
    p = runner._snapback_positions[trade.trade_id]
    day = at.date().isoformat()
    p['rows'] = [r for r in p['rows']
                 if datetime.fromtimestamp(r['time'], IST).date().isoformat() < day]
    p['rows'].append(dict(candle))
    bars = to_bars(p['rows'])
    cfg = p['cfg']
    market_rows = _asof_symbol_bars(getattr(runner, '_snapback_market_bars', None)
                                   or getattr(runner, '_candles', []), 'NIFTY', at.timestamp())
    market_daily = _snapback_daily_tape('NIFTY', market_rows, at.timestamp(), runner)
    if cfg.market_filter != 'off' or cfg.hedge_mode != 'none':
        # An intraday preview cannot stand in for a required market CLOSE.
        from app.services.simulation import _store_daily_sessions
        closed_market = [b['daily_candle'] for b in market_rows if b.get('daily_candle')]
        if not closed_market:
            closed_market = _store_daily_sessions('NIFTY', at.timestamp())
        current = next((b for b in reversed(closed_market)
                        if datetime.fromtimestamp(b['time'], IST).date().isoformat() == day), None)
        if current is None:
            runner._strategy_notes['snapback'] = f'NIFTY close missing for {day}; daily valuation blocked'
            return
        market_daily = [b for b in market_daily
                        if datetime.fromtimestamp(b['time'], IST).date().isoformat() < day] + [current]
    market = to_bars(market_daily)
    gate = gate_for({'NIFTY': market}, market_filter=cfg.market_filter, ema_period=cfg.market_ema)
    marks = {market.day(i): float(market.close[i]) for i in range(len(market))}
    notes = []
    result = _run_one(trade.underlying, bars, features(bars, cfg),
                      np.full(len(bars), p['iv']), cfg, p['cost'], p['index'],
                      p['side'], spec_for(trade.underlying), notes.append,
                      beta_by_day=rolling_beta(bars, market) if cfg.hedge_mode != 'none' else None,
                      market_at=marks, fut_cost=(FuturesCost(brokerage_per_order=0, stt_sell_pct=0, exchange_pct=0,
                                            gst_pct=0, misc_pct=0, slippage_pct=0, carry_pct=0)
                                if runner._config.friction_mode == 'ideal' else FuturesCost()), gate=gate)
    if result is None:
        runner._strategy_notes['snapback'] = '; '.join(notes) or 'Daily valuation unavailable'
        return
    if notes:
        runner._strategy_notes['snapback'] = '; '.join(notes)
    trade.premium_model['sessions'] = result.held_days
    trade.bars_held = result.held_days * runner._bars_per_session()
    trade.duration_mins = result.held_days * runner.SESSION_MINUTES
    trade.mark_price = round(result.fill_out, 2)
    trade.raw_mark = round(result.premium_out, 2)
    trade.pnl_usd = result.net
    trade.pnl_pct = round(result.ret * 100, 2)
    trade.fees = result.costs
    trade.hedge_pnl = -result.market_pnl - result.hedge_cost
    trade.slippage = round(((result.fill_in - result.premium_in)
                            + (result.premium_out - result.fill_out)) * result.qty, 2)
    if result.reason != 'tape_ended':
        trade.raw_exit = result.premium_out
        trade.exit_price = result.fill_out
        trade.mark_price = result.fill_out
        trade.raw_mark = result.premium_out
        trade.exit_reason = result.reason.upper()
        trade.exit_timestamp_ms = int(at.timestamp() * 1000)
        trade.exit_time_iso = at.strftime('%Y-%m-%dT%H:%M:%S') if getattr(runner, '_is_multi_day', False) else at.strftime('%H:%M:%S')
        trade.status = 'WIN' if result.net > 0 else 'LOSS'
        runner._active_until_bar.pop((trade.underlying, 'snapback'), None)
    runner._publish('trade', trade.model_dump())
    runner._recompute_totals()


def _replay_contract_key(quote: dict) -> tuple | None:
    """Require explicit identity and contract rules; never infer a CE/PE symbol."""
    import math
    from datetime import date

    try:
        exchange = quote["exchange"]
        token = quote["exchange_token"]
        underlying = quote["underlying_id"]
        trading_symbol = quote["tradingsymbol"]
        side = quote["option_type"]
        if isinstance(quote["strike"],bool) or isinstance(quote["tick_size"],bool):
            return None
        strike = float(quote["strike"])
        expiry = date.fromisoformat(quote["expiry_date"])
        lot = quote["lot_size"]
        tick = float(quote["tick_size"])
        if (
            exchange not in {"NFO", "BFO"}
            or type(token) is not int or token <= 0
            or not isinstance(underlying, str) or not underlying
            or not isinstance(trading_symbol, str) or not trading_symbol
            or side not in {"CE", "PE"}
            or not math.isfinite(strike) or strike <= 0
            or type(lot) is not int or lot <= 0
            or not math.isfinite(tick) or tick <= 0
        ):
            return None
        return (exchange, token, underlying, trading_symbol, side, strike,
                expiry.isoformat(), lot, tick)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def _replay_observed_quote(
    quotes: list[dict], decision_ms: int, symbol: str, side: str,
    contract_key: tuple | None = None,
) -> tuple[dict | None, str]:
    """Select one unambiguous, causal, two-sided contract observation.

    This is a research quote model, not proof of an executable broker fill.
    Do not fall back to an older valid observation when the latest is invalid.
    """
    import math

    session = datetime.fromtimestamp(decision_ms / 1000, tz=IST).date().isoformat()
    latest: dict[tuple, dict] = {}
    ambiguous: set[tuple] = set()
    for quote in quotes:
        key = _replay_contract_key(quote)
        if key is None or key[2] != symbol or key[4] != side or key[6] < session:
            continue
        if contract_key is not None and key != contract_key:
            continue
        stamp = quote.get("timestamp_ms")
        received = quote.get("received_at_ms")
        if (
            type(stamp) is not int or type(received) is not int
            or not 0 < stamp <= received <= decision_ms
            or decision_ms - stamp > 60000
            or datetime.fromtimestamp(stamp / 1000, tz=IST).date().isoformat() != session
        ):
            continue
        prior = latest.get(key)
        if prior is None or stamp > prior["timestamp_ms"]:
            latest[key] = quote
            ambiguous.discard(key)
        elif stamp == prior["timestamp_ms"] and quote != prior:
            ambiguous.add(key)

    if not latest:
        return None, "QUOTE_UNAVAILABLE_OR_UNIDENTIFIED"
    if len(latest) != 1 or ambiguous:
        return None, "QUOTE_CONTRACT_OR_OBSERVATION_AMBIGUOUS"
    quote = next(iter(latest.values()))
    try:
        if isinstance(quote["bid"],bool) or isinstance(quote["ask"],bool):
            return None, "QUOTE_INVALID_OR_CROSSED"
        bid, ask = float(quote["bid"]), float(quote["ask"])
        tick = next(iter(latest))[8]
        if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
            return None, "QUOTE_INVALID_OR_CROSSED"
        if any(not math.isclose(px/tick,round(px/tick),rel_tol=0,abs_tol=1e-7) for px in (bid,ask)):
            return None, "QUOTE_PRICE_OFF_CONTRACT_TICK"
    except (KeyError, TypeError, ValueError, OverflowError):
        return None, "QUOTE_INVALID_OR_CROSSED"
    return quote, ""


def _canonical_replay_setup(rows, cfg, symbol, decision_ms):
    """Adapt explicit completed-boundary OHLCV to the canonical open-time engine."""
    from app.engines.snapback.models import Bars
    from app.engines.snapback.intraday import evaluate_intraday
    try:
        columns = []
        for row in rows:
            raw = [row[k] for k in ("time","open","high","low","close","volume")]
            if any(isinstance(v,bool) for v in raw):
                return None
            stamp = float(raw[0])
            stamp = stamp / 1000 if stamp >= 1e11 else stamp
            columns.append([stamp-cfg.scalp_timeframe_minutes*60,*map(float,raw[1:])])
        data = np.asarray(columns,dtype=float)
        if data.ndim != 2 or data.shape[1] != 6 or not np.isfinite(data).all():
            return None
        signals = evaluate_intraday(Bars(*data.T),cfg,symbol,asof=decision_ms/1000)
        if len(signals)!=1 or signals[0].metrics.get("signal_close_timestamp_ms") != decision_ms:
            return None
        return signals[0]
    except (KeyError,TypeError,ValueError,OverflowError,OSError):
        return None


def run_intraday_causal_replay(
    spot_bars: list[dict],
    option_quotes: list[dict],
    cfg: Any,
    symbol: str = "NIFTY",
    lot_size: int = 50,
    available_cash: float = 100000.0,
    *,
    assumed_target_ceiling: float | None = None,
    warmup_exchange: str | None = None,
    cash_cas_eligible: bool = False,
) -> dict[str, Any]:
    """Diagnostic intraday replay; never authoritative profitability evidence.

    Quotes must supply exact contract identity, exchange and receipt timestamps,
    and displayed depth quantities. Observations are not broker fills. The
    shared order-charge schedule dates STT only; other fee rates and broker
    contract-note reconciliation remain unverified.
    Unresolved positions and quote gaps are retained rather than imputed.
    """
    from dataclasses import asdict
    import hashlib
    import json
    import math
    from app.core.mode_execution import freeze_policy, timeframe_minutes
    from app.core.horizon import canonical_mode, timeline_for
    from app.core.session_calendar import CalendarUnavailable, CALENDAR_VERSION
    from app.core.trade_horizon import HorizonUnavailable
    from app.services.kite_engine.market_hours import entry_block_reason, session_phase
    from app.engines.snapback.intraday_features import build_feature_snapshot
    from app.engines.snapback.intraday import unsupported_entry_filters
    from app.engines.snapback.intraday_models import SetupDecision
    from app.engines.snapback.intraday_economics import build_trade_plan, modeled_option_order_charges
    from app.engines.snapback.intraday_lifecycle import create_initial_position, advance_position_lifecycle
    from app.services.snapback_replay_risk import AccountRiskManager

    mode = canonical_mode(cfg.trading_mode).value
    if mode not in {"ultra_scalping", "scalping", "intraday"}:
        raise ValueError("INTRADAY_REPLAY_MODE_UNSUPPORTED")
    minutes = timeframe_minutes(mode, cfg.scalp_timeframe_minutes)
    if (warmup_exchange not in (None,"NSE","BSE") or type(cash_cas_eligible) is not bool
            or (cash_cas_eligible and warmup_exchange != "NSE")
            or (warmup_exchange is not None and not (mode=="intraday" and minutes>=15))):
        raise ValueError("REPLAY_WARMUP_SCOPE_INVALID")
    if type(lot_size) is not int or lot_size <= 0:
        raise ValueError("REPLAY_LOT_INVALID")
    if isinstance(available_cash,bool) or not math.isfinite(available_cash) or available_cash <= 0:
        raise ValueError("REPLAY_CAPITAL_INVALID")
    if assumed_target_ceiling is not None and (isinstance(assumed_target_ceiling,bool)
            or not math.isfinite(assumed_target_ceiling) or assumed_target_ceiling <= 0):
        raise ValueError("REPLAY_TARGET_CEILING_INVALID")
    # Input time denotes the completed-bar availability boundary, not open time.
    # Without empirical horizon evidence a supplied ceiling is only an assumption.
    ceiling = assumed_target_ceiling if assumed_target_ceiling is not None else 0.0
    cfg_snapshot = asdict(cfg)
    config_hash = hashlib.sha256(json.dumps(cfg_snapshot, sort_keys=True, allow_nan=False, default=str).encode()).hexdigest()
    risk_mgr = AccountRiskManager()
    trades: list[dict] = []
    opportunities = 0
    rejections: list[str] = []
    unsupported_filters = unsupported_entry_filters(cfg)
    if unsupported_filters:
        rejections.extend("UNSUPPORTED_ENTRY_FILTER:"+name for name in unsupported_filters)
    # The baseline requires 30 contiguous completed bars, plus a subsequent
    # bar for re-entry. Coarse intervals cannot meet that requirement before
    # the configured entry window closes. Never label the empty tape a
    # completed zero-opportunity economic experiment.
    warmup_window_possible = (warmup_exchange is not None or
                              555 + 31 * minutes < cfg.scalp_entry_end_minute)
    feature_kwargs = dict(min_warmup_bars=30,warmup_exchange=warmup_exchange,
                          cash_cas_eligible=cash_cas_eligible)
    warmup_policy = "VERIFIED_ADJACENT_CASH_SESSIONS_RESEARCH" if warmup_exchange else "SAME_SESSION_BASELINE"
    if not warmup_window_possible:
        rejections.append("SAME_SESSION_WARMUP_EXCEEDS_ENTRY_WINDOW")
    active_position = None
    active_plan = None
    active_key = None
    active_session = None
    active_policy = None
    lock_cost_points = None
    last_quote_ms = None
    last_decision_ms = None
    unresolved_reason = None
    quote_gaps = 0
    session_losses: dict[str, float] = {}
    session_start_cash: dict[str, float] = {}
    session_entries: dict[str, int] = {}
    last_exit_index: dict[str, int] = {}
    cash = available_cash

    for i in range(29, len(spot_bars) if warmup_window_possible and not unsupported_filters else 29):
        feat = build_feature_snapshot(spot_bars[: i + 1], cfg, **feature_kwargs)
        if feat is None:
            if active_position is not None:
                unresolved_reason = "ACTIVE_POSITION_FEATURE_HISTORY_GAP"
                break
            continue
        bar = spot_bars[i]
        ts_ms = feat.timestamp_ms
        now = datetime.fromtimestamp(ts_ms / 1000, tz=IST)
        session = now.date().isoformat()
        minute_of_day = now.hour * 60 + now.minute
        session_start_cash.setdefault(session, cash)

        if active_position is not None:
            if session != active_session:
                unresolved_reason = "INTRADAY_SESSION_ENDED_WITH_OPEN_EXPOSURE"
                break
            if ts_ms != last_decision_ms + minutes*60_000:
                unresolved_reason = "ACTIVE_POSITION_DECISION_GRID_GAP"
                break
            last_decision_ms = ts_ms
            deadline = active_policy["replay_exit_boundary_ms"]
            if ts_ms > deadline or session_phase(now, exchange=active_key[0]) != "continuous":
                unresolved_reason = "MISSED_EXECUTABLE_POLICY_EXIT_BOUNDARY"
                break
            quote, reason = _replay_observed_quote(
                option_quotes, ts_ms, symbol, active_position.side, active_key
            )
            if quote is not None and ts_ms == deadline and quote["timestamp_ms"] != ts_ms:
                quote, reason = None, "DEADLINE_QUOTE_NOT_OBSERVED_AT_BOUNDARY"
            if quote is not None and quote["timestamp_ms"] <= last_quote_ms:
                quote, reason = None, "QUOTE_NOT_NEW_SINCE_PREVIOUS_OBSERVATION"
            if quote is None:
                quote_gaps += 1
                unresolved_reason = reason
                rejections.append("EXIT_" + reason)
                # A gap can hide a stop/target crossing. Do not continue a
                # falsely precise trajectory from a later quote.
                break
            last_quote_ms = quote["timestamp_ms"]
            current_bid = float(quote["bid"])
            active_position, exit_reason = advance_position_lifecycle(
                active_position, current_bid, bar, cfg, now_ms=ts_ms,
                tick_size=active_key[8],
                is_session_end=ts_ms == deadline,
                allow_continuation=False,  # spot OHLC cannot certify option continuation
                lock_cost_points=lock_cost_points,
            )
            if exit_reason is not None or active_position.active_phase == "EXIT_REQUIRED":
                quantity = active_position.confirmed_quantity
                depth = quote.get("bid_quantity")
                if type(depth) is not int or depth < quantity:
                    unresolved_reason = "EXIT_VISIBLE_DEPTH_INSUFFICIENT"
                    rejections.append(unresolved_reason)
                    break
                # Explicitly modeled, not a broker-confirmed fill. The quoted
                # bid, not the desired stop, is the liquidation price model.
                gross = (current_bid - active_position.entry_vwap) * quantity
                trade_day = datetime.fromtimestamp(ts_ms / 1000, tz=IST).date()
                buy = modeled_option_order_charges(
                    active_key[0], "BUY", quantity, active_position.entry_vwap, trade_day
                )
                sell = modeled_option_order_charges(
                    active_key[0], "SELL", quantity, current_bid, trade_day
                )
                fees = round(buy.total + sell.total, 2)
                modeled_net = gross - fees
                trades.append({
                    "position_id": active_position.position_id,
                    "symbol": symbol,
                    "contract_symbol": active_position.contract_symbol,
                    "contract_identity": list(active_key),
                    "side": active_position.side,
                    "entry_price": active_position.entry_vwap,
                    "exit_price": current_bid,
                    "quantity": quantity,
                    "gross_pnl": gross,
                    "modeled_fees": fees,
                    "modeled_fee_breakdown": {"buy": buy.as_dict(), "sell": sell.as_dict()},
                    "modeled_net_pnl": modeled_net,
                    "net_pnl": None,
                    "exit_reason": exit_reason or "exit_required",
                    "bars_held": active_position.bars_held,
                    "fill_provenance": "QUOTE_MODEL_NOT_BROKER_FILL",
                    "trade_plan": asdict(active_plan),
                    "frozen_execution_policy": active_policy,
                    "config_hash": config_hash,
                    "entry_observation_ms": active_policy["entry_quote_ms"],
                    "exit_observation_ms": quote["timestamp_ms"],
                    "exit_decision_ms": ts_ms,
                })
                cash += modeled_net
                if modeled_net < 0:
                    session_losses[session] = session_losses.get(session, 0.0) - modeled_net
                last_exit_index[session] = i
                active_position = active_plan = active_key = active_session = active_policy = None
                lock_cost_points = None
            continue

        if not cfg.scalp_entry_start_minute <= minute_of_day < cfg.scalp_entry_end_minute:
            if "ENTRY_OUTSIDE_CONFIGURED_WINDOW" not in rejections:
                rejections.append("ENTRY_OUTSIDE_CONFIGURED_WINDOW")
            continue
        # No independent Bollinger approximation: use the actual live/research
        # setup evaluator (prior-window sample SD, candle direction, EMA, ADX,
        # relative volume and supported experimental filters).
        signal = _canonical_replay_setup(spot_bars[i+1-feat.warmup_bars:i+1],cfg,symbol,ts_ms)
        if signal is None:
            continue
        opportunities += 1
        side = signal.option_type
        if session_entries.get(session, 0) >= min(cfg.scalp_max_trades_per_day, timeline_for(mode).max_new_entries_per_session):
            rejections.append("ENTRY_SESSION_TRADE_CAP")
            continue
        if i - last_exit_index.get(session, -1000000) <= cfg.scalp_cooldown_bars:
            rejections.append("ENTRY_COOLDOWN")
            continue
        quote, reason = _replay_observed_quote(option_quotes, ts_ms, symbol, side)
        if quote is None:
            rejections.append("ENTRY_" + reason)
            continue
        key = _replay_contract_key(quote)
        if key is None or key[7] != lot_size:
            rejections.append("ENTRY_LOT_METADATA_MISMATCH")
            continue
        # The session calendar is authoritative; refuse unknown or special sessions.
        reason = entry_block_reason(now, exchange=key[0], cash_signal=True)
        if reason or session_phase(now, exchange=key[0]) != "continuous":
            rejections.append("ENTRY_" + (reason or "NON_REGULAR_SESSION"))
            continue
        # All warmup bars must belong to a regular continuous session. The
        # input boundary is a completed close, so its opening instant is checked.
        from datetime import timedelta
        first_open = now - timedelta(minutes=minutes * feat.warmup_bars)
        if warmup_exchange is not None and key[0] != {"NSE":"NFO","BSE":"BFO"}[warmup_exchange]:
            rejections.append("ENTRY_SPOT_OPTION_VENUE_MISMATCH")
            continue
        if warmup_exchange is None and session_phase(first_open, exchange=key[0]) != "continuous":
            rejections.append("ENTRY_WARMUP_OUTSIDE_SESSION")
            continue
        try:
            policy = freeze_policy("snapback", mode, now, exchange=key[0])
        except (CalendarUnavailable, HorizonUnavailable, ValueError):
            rejections.append("ENTRY_POLICY_UNAVAILABLE")
            continue
        square_off = now.replace(hour=cfg.scalp_square_off_minute // 60,
                                 minute=cfg.scalp_square_off_minute % 60, second=0, microsecond=0)
        hard_ms = min(policy["hard_exit_ms"], int(square_off.timestamp() * 1000))
        # No later-bar lookahead: use the last reachable decision boundary at
        # or before the frozen deadline.
        boundary = ts_ms + ((hard_ms - ts_ms) // (minutes * 60_000)) * minutes * 60_000
        if boundary <= ts_ms:
            rejections.append("ENTRY_NO_EXECUTABLE_HOLD_WINDOW")
            continue
        policy = {**policy, "replay_exit_boundary_ms": boundary, "config_hash": config_hash,
                  "calendar_version": CALENDAR_VERSION, "entry_quote_ms": quote["timestamp_ms"],
                  "target_ceiling_assumed": assumed_target_ceiling,
                  "warmup_policy":warmup_policy,"warmup_exchange":warmup_exchange,
                  "cash_cas_eligible":cash_cas_eligible}
        setup = SetupDecision(
            setup_id=f"setup_{ts_ms}", timestamp_ms=ts_ms, symbol=symbol,
            side=side, trigger_price=signal.entry, mean_target=signal.mean_target,
            invalidation_reference=signal.level,
            band_reentry_confirmed=True, is_eligible=True,
        )
        ask_entry, bid_exit = float(quote["ask"]), float(quote["bid"])
        settled_loss = session_losses.get(session, 0.0)
        remaining_day_loss = max(0.0, session_start_cash[session] * cfg.scalp_daily_loss_pct / 100.0 - settled_loss)
        plan = build_trade_plan(
            setup=setup, contract_symbol=key[3], ask_entry=ask_entry,
            bid_exit=bid_exit, lot_size=key[7], cfg=cfg, available_cash=cash,
            remaining_day_loss=remaining_day_loss, tick_size=key[8], now_ms=ts_ms,
            exchange=key[0], trade_date=now.date(), feasible_ceiling=ceiling,
        )
        policy_hash = hashlib.sha256(json.dumps(policy,sort_keys=True,allow_nan=False).encode()).hexdigest()
        plan = replace(plan,policy_hash=policy_hash,
                       envelope=replace(plan.envelope,config_hash=config_hash,trading_mode=mode,
                                        created_at_ms=ts_ms,available_at_ms=ts_ms,
                                        source_kind="simulated",quality_status="DEGRADED",
                                        quality_reason_codes=["QUOTE_MODEL_NOT_BROKER_FILL"]))
        if plan.quantity <= 0 or plan.feasibility_status != "FEASIBLE":
            rejections.append(f"PLAN_REJECTED:{plan.feasibility_status}")
            continue
        depth = quote.get("ask_quantity")
        if type(depth) is not int or depth < plan.quantity:
            rejections.append("ENTRY_VISIBLE_DEPTH_INSUFFICIENT")
            continue
        res = risk_mgr.reserve_risk(
            plan=plan, account_id="sim_acc", session_id=session,
            cfg=cfg, available_cash=cash, settled_session_loss=settled_loss,
            open_positions_risk=0.0, now_ms=ts_ms,
            session_start_cash=session_start_cash[session],
        )
        if res is None:
            rejections.append("RISK_RESERVATION_FAILED")
            continue
        active_position = create_initial_position(
            position_id=f"pos_{ts_ms}", account_id="sim_acc",
            contract_symbol=plan.selected_contract_symbol, side=side,
            confirmed_quantity=plan.quantity, entry_vwap=ask_entry, cfg=cfg,
            now_ms=ts_ms, tick_size=key[8],
        )
        # No broker acknowledgement exists; desired stop is a model, not an
        # installed protection order. Use the accepted plan for both distances.
        from decimal import Decimal, ROUND_CEILING
        tick = Decimal(str(key[8]))
        stop = max(tick, Decimal(str(ask_entry)) - Decimal(str(plan.initial_stop_points)))
        desired_stop = float((stop / tick).to_integral_value(rounding=ROUND_CEILING) * tick)
        active_position = replace(
            active_position, target_price=ask_entry + plan.effective_target_points,
            desired_stop=desired_stop, active_stop=0.0,
        )
        lock_buy = modeled_option_order_charges(key[0], "BUY", plan.quantity, ask_entry, now.date())
        lock_sell = modeled_option_order_charges(key[0], "SELL", plan.quantity, ask_entry + ceiling, now.date())
        lock_cost_points = (lock_buy.total + lock_sell.total) / plan.quantity
        active_policy = policy
        session_entries[session] = session_entries.get(session, 0) + 1
        active_plan, active_key, active_session = plan, key, session
        last_quote_ms = quote["timestamp_ms"]
        last_decision_ms = ts_ms
        # The single-position replay now owns the exposure; the pending
        # reservation is no longer needed. No additional entries while open.
        risk_mgr.release_reservation(res.reservation_id)

    unresolved = []
    if active_position is not None:
        unresolved.append({
            "position": asdict(active_position), "trade_plan": asdict(active_plan),
            "contract_identity": list(active_key),
            "frozen_execution_policy": active_policy,
            "reason": unresolved_reason or "END_OF_TAPE_WITH_OPEN_EXPOSURE",
            "unrealized_pnl": None,
        })
    total = sum(t["modeled_net_pnl"] for t in trades)
    return {
        "symbol": symbol,
        "opportunities": opportunities,
        "completed_trades": len(trades),
        "trades": trades,
        "total_net_pnl": None,
        "win_rate": None,
        "modeled_total_net_pnl": round(total, 2),
        "modeled_win_rate": (
            round(sum(t["modeled_net_pnl"] > 0 for t in trades) / len(trades), 4)
            if trades else None
        ),
        "unresolved_positions": unresolved,
        "quote_gap_count": quote_gaps,
        "rejections": rejections,
        "evidence_status": "RESEARCH_PROXY_ONLY",
        "authoritative_profitability": False,
        "cost_status": "SHARED_ORDER_CHARGES_DATED_STT_OTHER_RATES_CURRENT_UNRECONCILED",
        "session_status": "REGULAR_SESSION_CALENDAR_AND_FROZEN_POLICY_MODEL",
        "config_hash": config_hash,
        "target_ceiling_status": "ASSUMPTION_ONLY" if assumed_target_ceiling is not None else "UNMEASURED",
        "premium_continuation_status": "NOT_OBSERVED_RUNNER_DISABLED",
        "signal_basis":"CANONICAL_INTRADAY_EVALUATOR",
        "unsupported_entry_filters":unsupported_filters,
        "session_entries": session_entries,
        "warmup_status": "POSSIBLE_NOT_DATA_CERTIFIED" if warmup_window_possible else "UNSUPPORTED_SESSION_WARMUP",
        "warmup_policy":warmup_policy,"warmup_exchange":warmup_exchange,
        "cash_cas_eligible":cash_cas_eligible,
    }
