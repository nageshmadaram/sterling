"""Orchestration for the Kite options backtest (workstream H).

Resolves instrument tokens, fetches candles via the warm client, and dispatches to
the pure backtest engine (backtest.py) for each requested data mode. Returns plain
dicts the endpoint serializes into ``BacktestResponse``.
"""
from __future__ import annotations

import time
import math
from datetime import date
from app.core.quantities import exact_quantity
from typing import List, Optional

from app.core.logging import get_logger
from app.engines.sterling_kite_engine.config import SterlingKiteEngineConfig
from app.schemas.instruments import InstrumentMeta
from app.services.kite_engine import backtest as bt
from app.services.kite_engine.universe import build_universe

log = get_logger(__name__)

def _inst(token: int, name: str) -> InstrumentMeta:
    return InstrumentMeta(
        underlying=name, tick_size=0.05, strike_step=1.0, exchange_currency="INR",
        index_name=name, has_options=True, exchange="zerodha",
        zerodha_token=int(token))


async def _resolve_underlying_token(client, symbol: str) -> Optional[tuple]:
    """Resolve an underlying display name / tradingsymbol → (token, name)."""
    try:
        nfo, bfo, nse, bse = (
            await client.search_instruments("", "NFO", limit=1_000_000),
            await client.search_instruments("", "BFO", limit=1_000_000),
            await client.search_instruments("", "NSE", limit=1_000_000),
            await client.search_instruments("", "BSE", limit=1_000_000),
        )
        uni = build_universe(nfo_instruments=nfo, bfo_instruments=bfo, equities=nse + bse)
        s = symbol.strip().upper()
        for it in uni:
            if it.name.upper() == s or it.tradingsymbol.upper() == s:
                return it.token, it.name, it.option_exchange
    except Exception as exc:  # noqa: BLE001
        log.warning("backtest underlying resolve failed for %s: %s", symbol, exc)
    return None


async def _resolve_option_token(client, option_symbol: str) -> Optional[tuple]:
    """Require one exact listed option identity, not the first search match."""
    wanted = option_symbol.strip().upper()
    matches = set()
    for exch in ("NFO", "BFO"):
        try:
            rows = await client.search_instruments(option_symbol, exch, limit=50)
            for r in rows:
                if (str(r.get("tradingsymbol", "")).upper() == wanted
                        and r.get("exchange") == exch
                        and r.get("instrument_type") in {"CE", "PE"}):
                    token = exact_quantity(r.get("instrument_token") or r.get("token"))
                    lot = exact_quantity(r.get("lot_size"))
                    expiry = date.fromisoformat(str(r.get("expiry") or "")[:10])
                    tick = float(r.get("tick_size"))
                    if not token or not lot or isinstance(r.get("tick_size"),bool) or not math.isfinite(tick) or tick <= 0:
                        return None
                    matches.add((token, exch, expiry.isoformat(), lot, tick))
        except Exception as exc:
            log.warning("Backtest option identity unavailable: %s", type(exc).__name__)
            return None
    return next(iter(matches)) if len(matches) == 1 else None


def _costs(req, exchange: str) -> bt.OptionCosts:
    from app.services.snapback_costs_v2 import EXCHANGE_TXN
    # Exchange is resolved from the selected instrument, never guessed.
    c = bt.OptionCosts(exchange_txn_pct=EXCHANGE_TXN[(exchange, "OPTIONS")])
    if req.slippage_pct is not None:
        c.slippage_pct = float(req.slippage_pct)
    if req.brokerage_per_order is not None:
        c.brokerage_per_order = float(req.brokerage_per_order)
    return c


def _arrays(candles):
    return (
        [c.timestamp_ms for c in candles],
        [c.open for c in candles], [c.high for c in candles],
        [c.low for c in candles], [c.close for c in candles],
    )


async def run_backtest(client, req) -> dict:
    """Execute the requested data mode(s) and return a response dict."""
    from app.core.mode_execution import timeframe_minutes
    from app.services.kite_engine.scanner import drop_forming
    minutes = timeframe_minutes(req.horizon_mode, req.signal_timeframe_minutes)
    interval = "1H" if minutes == 60 else f"{minutes}m"
    cfg = SterlingKiteEngineConfig(horizon_mode=req.horizon_mode, signal_timeframe_minutes=minutes,
                                   trail_target=req.trail_target, exit_mode=req.exit_mode)
    runs: List[dict] = []
    notes: List[str] = [
        f"{req.horizon_mode} / {minutes}m policy-constrained research only. Frozen holding deadlines "
        "and per-instrument session entry caps are applied; scheduled exits use the available signal-grid "
        "open at or before the deadline. Account risk, portfolio caps, historical contract selection "
        "and execution-timeframe fills are not replayed.",
        "History is returned by the configured candle adapter; per-bar provider provenance is not attested.",
    ]

    sym_clean = str(req.symbol or "").strip().upper()
    is_stock = sym_clean not in {"NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX", "BANKEX", "MIDCPNIFTY", "NIFTY 50", "NIFTY BANK"} and not any(
        idx in sym_clean for idx in ("NIFTY", "SENSEX", "BANKEX")
    )

    want_syn = req.data_mode in ("synthetic", "both")
    want_real = req.data_mode in ("real", "both")

    # ── synthetic: ST on underlying history, BS-priced premium ────────────────
    if want_syn:
        resolved = await _resolve_underlying_token(client, req.symbol)
        if resolved is None:
            notes.append(f"Synthetic mode skipped — could not resolve underlying '{req.symbol}'. "
                         "For synthetic/both pass the UNDERLYING name (e.g. 'NIFTY 50').")
        else:
            token, name, exchange = resolved
            candles = drop_forming(await client.get_candles(_inst(token, name), interval, req.lookback_bars),
                                   timeframe_ms=minutes * 60000)
            if len(candles) <= cfg.warmup + 2:
                notes.append(f"Synthetic mode skipped — only {len(candles)} candles for {name}.")
            else:
                ts, o, h, l, c = _arrays(candles)
                costs = _costs(req, exchange)
                run = bt.run_synthetic(
                    timestamps_ms=ts, u_open=o, u_high=h, u_low=l, u_close=c,
                    cfg=cfg, trail_target=req.trail_target, exit_mode=req.exit_mode,
                    iv=req.iv, dte_days=req.dte_days,
                    bars_per_day=375 / minutes, moneyness_offset_pct=req.moneyness_offset_pct,
                    qty=req.qty, costs=costs, starting_capital=req.starting_capital,
                    is_stock=is_stock, enforce_horizon=True, policy_exchange=exchange)
                runs.append(_run_dict(run))

    # ── real: ST on an actual option-premium series ───────────────────────────
    real_candles = None
    if want_real:
        option_symbol = req.symbol if req.data_mode == "real" else (req.option_symbol or "").strip()
        resolved = await _resolve_option_token(client, option_symbol) if option_symbol else None
        if resolved is None or not resolved[0]:
            notes.append(f"Real mode skipped — '{option_symbol or '(missing option symbol)'}' is not a currently-listed option "
                         "tradingsymbol (expired strikes have no fetchable premium history).")
        else:
            token, exch, expiry, lot, tick = resolved
            if req.qty != lot:
                notes.append(f"Real mode skipped — one listed lot is {lot} units; requested {req.qty}. "
                             "Current listed lot metadata is not proof of historical lot size.")
                resolved = None
        if resolved is not None:
            token, exch, expiry, lot, tick = resolved
            real_candles = drop_forming(await client.get_candles(_inst(token, option_symbol), interval, req.lookback_bars),
                                        timeframe_ms=minutes * 60000)
            if len(real_candles) <= cfg.warmup + 2:
                notes.append(f"Real mode skipped — only {len(real_candles)} finalized premium candles; insufficient warmup.")
            else:
                ts, o, h, l, c = _arrays(real_candles)
                costs = _costs(req, exch)
                run = bt.replay_premium_series(
                    timestamps_ms=ts, premium_open=o, premium_high=h, premium_low=l,
                    premium_close=c, cfg=cfg, trail_target=req.trail_target,
                    exit_mode=req.exit_mode, qty=req.qty,
                    costs=costs, starting_capital=req.starting_capital, direction_label="long",
                    is_stock=is_stock, enforce_horizon=True, policy_exchange=exch,
                    contract_expiry=expiry)
                run.mode = "real"
                run.caveat = (f"Fetched premium history for {exch}:{option_symbol}; currently-listed contract only. "
                              f"Current listed lot {lot}, tick {tick}; historical lot/tick revisions not attested. "
                              "OHLC execution estimates, not broker fills; provider provenance not attested.")
                runs.append(_run_dict(run))

    if req.data_mode == "both":
        notes.append("Model calibration unavailable: matched underlying spot, exact strike, "
                     "expiry and timestamp alignment are required. The two runs are independent research samples.")

    return {
        "symbol": req.symbol,
        "data_mode": req.data_mode,
        "generated_ms": int(time.time() * 1000),
        "runs": runs,
        "bs_vs_real_drift_pct": None,
        "horizon_mode": req.horizon_mode,
        "signal_timeframe_minutes": minutes,
        "replay_scope": "policy_constrained_signal_research",
        "notes": notes,
    }


def _run_dict(run: bt.BacktestRun) -> dict:
    s = run.stats
    stats = dict(s.__dict__)
    # A sample with wins and no losses has no finite profit-factor denominator.
    # Preserve that fact as null instead of emitting infinity or a false zero.
    if not math.isfinite(stats["profit_factor"]):
        stats["profit_factor"] = None
    return {
        "mode": run.mode,
        "caveat": run.caveat,
        "trades": [t.__dict__ for t in run.trades],
        "equity_curve": run.equity_curve,
        "stats": stats,
        "policy_rejections": run.policy_rejections,
        "unresolved_positions": run.unresolved_positions,
        "evidence_class": run.evidence_class,
        "authoritative_profitability": False,
    }
