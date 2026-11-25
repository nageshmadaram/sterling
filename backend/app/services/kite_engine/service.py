"""Shared scan orchestration for the Kite engine.

One ``scan_user`` entrypoint used by BOTH the manual ``/scan`` endpoint and the
background auto-scan loop: builds the universe from the live instrument dumps,
runs the scanner, logs activity, updates status, and (when auto-execute is on)
places gated option BUYs through the Kite order path. No other-engine imports.
"""
from __future__ import annotations

import asyncio
import dataclasses
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.core.logging import get_logger
from app.engines.sterling_kite_engine.config import SterlingKiteEngineConfig
from app.engines.sterling_kite_engine.schemas import EngineConfigModel
from app.services import live_safety
from app.services import trade_journal_adapters as _journal
from app.services import sim_scan_lane
from app.services.simulation.seam import is_live_like as _live_like
from app.services.simulation.identity import is_sim_uid
from app.services.kite_engine import fill_ledger
from app.services.kite_engine import canonical_entry, monitor, order_journal, positions, protection, protective_stop, sizing, state
from app.services.kite_engine import entry_decisions
from app.services.kite_engine import futures as futures_mod
from app.services.kite_engine import lifecycle_alerts as _lifecycle_alerts
from app.services.kite_engine.greeks import (
    black_scholes_greeks, implied_vol, premium_stop_from_move,
)
from app.services.kite_engine import market_hours
from app.services.kite_engine.market_hours import is_management_session, is_market_open
from app.services.kite_engine.ticks import floor_to_tick
from app.services.kite_engine.scanner import _passes_liquidity, option_order_args, scanner  # noqa: F401
from app.services.kite_engine.strikes import (chain_rows_for, expiry_window_of,
                                              pick_by_delta, pick_strikes)
from app.services.kite_engine.universe import build_universe, select_scan_universe

_IST = timezone(timedelta(hours=5, minutes=30))

log = get_logger(__name__)

SCAN_INTERVAL_S = 300  # background auto-scan cadence (5 min; 1H bars move slowly)

_auto_running = False
_first_scan_done = False
# Monotonic-independent wall clock of the last scan that reached scan_user.
# A suspended host sleeps through market hours, so the closed-market gate
# alone would leave the board frozen until the next session.
_last_scan_wall_s = 0.0
_CATCHUP_STALE_S = 4 * 3600
_entry_locks: dict[str, asyncio.Lock] = {}


def is_auto_running() -> bool:
    return _auto_running


def has_scanned() -> bool:
    return _first_scan_done


def _ts_cfg(c: EngineConfigModel) -> SterlingKiteEngineConfig:
    return SterlingKiteEngineConfig(
        horizon_mode=getattr(c, 'horizon_mode', 'swing'),
        signal_timeframe_minutes=getattr(c, 'signal_timeframe_minutes', None),
        trail_target=c.trail_target,
        exit_mode=c.exit_mode,
        allow_short=getattr(c, 'allow_short', False),
        exit_aligned_trail=getattr(c, 'exit_aligned_trail', False),
        price_stop_exit=getattr(c, 'price_stop_exit', True),
        max_contract_staleness_bars=getattr(c, 'max_contract_staleness_bars', 0),
        time_stop_bars=getattr(c, 'time_stop_bars', 0),
        adx_min=getattr(c, 'adx_min', None),
        atr_pct_min=getattr(c, 'atr_pct_min', None),
    )


async def place_manual_order(uid: str, option_symbol: str, side: str,
                             quantity: int, exchange: str = "NFO", *,
                             order_type: str = "MARKET", limit_price: float = 0,
                             variety: str = "regular") -> dict:
    """Shared manual BUY/SELL path used by BOTH the detail-panel REST endpoint and
    the Telegram bot, so they apply the identical live-safety gate + idempotency and
    place through the same warm client. Returns a status dict (never raises):
      {status: ok|duplicate|blocked|error, order_id?, message?, reason?, code?,
       protected?, protection?}
    Callers map this to HTTP / chat replies.

    A BUY here is a real position, so — when ``protect_manual_orders`` is on — it is
    registered and armed through the same `protection.arm_position` the auto-exec
    path uses, with the stop read off the board's own plan for that contract. Before
    this, a hand-placed order got no registry entry, no broker stop and no monitor,
    while the board kept showing it an SL, a TSL and a Target. `protected` says which
    of those two worlds the caller is in, so the UI can stop implying a stop that
    does not exist.

    A SELL is an exit, not an entry: if it matches a position we hold, it goes
    through the monitor's exit path so the manual sell and an automatic one cannot
    both fire.
    """
    from app.services.exchanges.kite import accounts as kite_accounts
    from app.services.exchanges.kite.errors import KiteError

    if side.upper() not in {"BUY", "SELL"} or quantity <= 0:
        return {"status": "blocked", "reason": "invalid_side_or_quantity"}
    norm = "buy" if side.upper() == "BUY" else "sell"

    # Resolve the execution account BEFORE safety/idempotency. The same click on a
    # paper account and a live account is not the same order, and an exit must be
    # evaluated against the account that actually owns the tracked position.
    acct = kite_accounts.get_active(uid)
    if not acct:
        return {"status": "error", "message": "No active Kite account."}
    client = await kite_accounts.acquire_client(acct)
    account_id = str(getattr(acct, "id", "") or "").strip()
    client_account_id = str(getattr(client, "_account_id", "") or "").strip()
    if not account_id or client_account_id != account_id:
        return {"status": "blocked", "reason": "execution_account_identity_missing_or_mismatch"}
    mode = getattr(client, "_is_paper", None)
    if mode is not True and mode is not False:
        return {"status": "blocked", "reason": "execution_mode_unverified"}
    is_live = _live_like(client)       # a simulated client runs the live lifecycle on virtual money

    # A live manual SELL is a full exit through the monitor, which always sells at
    # market (with the broker's market protection). Accepting a LIMIT here and then
    # sending a market exit would silently ignore the user's price — refuse instead.
    if is_live and norm == "sell" and str(order_type or "").strip().upper() != "MARKET":
        return {"status": "blocked", "reason": "live_exit_market_only",
                "message": ("Live exits go out at market with protection; choose MARKET, "
                            "or place a limit exit directly in Kite.")}

    idem = live_safety.make_idempotency_key(
        uid,
        account_id,
        "live" if is_live else "paper",
        str(exchange or "").strip().upper(),
        str(option_symbol or "").strip().upper(),
        side.upper(),
        int(quantity),
        "NRML",
        str(order_type or "").strip().upper(),
        float(limit_price or 0.0),
    )
    # BUY is exposure-increasing; SELL here is only allowed as an exact tracked
    # exit and must remain available while entries are halted. Idempotency applies
    # to both, while kill-switch/daily-loss/recovery admission applies to BUY only.
    decision = live_safety.assert_safe_to_trade(
        positions=[],
        idempotency_key=idem,
        check_daily_loss=(norm == "buy"),
        uid=uid,
        account_id=account_id,
        exposure_effect=("INCREASE_EXPOSURE" if norm == "buy" else "REDUCE_EXPOSURE"),
    )
    if not decision.allowed and decision.code != "duplicate_order":
        state.log(uid, "order_blocked", f"{side} {option_symbol} blocked: {decision.reason}")
        return {"status": "blocked", "reason": decision.reason, "code": decision.code}
    # Reserve the key BEFORE anything reaches the broker: recording it only after the
    # call left a window in which a second identical click placed a second order.
    # Every exit below either records the broker order id (success / uncertain
    # outcome) or the reservation is released in `finally`, so a refused or failed
    # order can be retried immediately.
    prior = live_safety.reserve_idempotency(idem)
    if prior:
        return {"status": "duplicate",
                "order_id": "" if live_safety.is_in_flight(prior) else prior,
                "message": live_safety.duplicate_message(idem, prior)}
    try:
        return await _place_manual_order_reserved(
            client, uid, option_symbol, side, norm, quantity, exchange, order_type,
            limit_price, variety, idem, is_live, account_id, client_account_id)
    finally:
        live_safety.release_idempotency(idem)


async def _place_manual_order_reserved(client, uid, option_symbol, side, norm, quantity,
                                       exchange, order_type, limit_price, variety, idem,
                                       is_live, account_id, client_account_id) -> dict:
    """Body of `place_manual_order` once the idempotency key is reserved."""
    from app.services.exchanges.kite.errors import KiteError

    if is_live and norm == "buy":
        async with _entry_locks.setdefault(uid, asyncio.Lock()):
            result = await _place_live_manual_buy(client, uid, option_symbol, quantity,
                                                  exchange, order_type, limit_price,
                                                  variety=variety)
        if result.get("status") == "ok" and result.get("order_id"):
            live_safety.record_idempotency(idem, result["order_id"])
        elif result.get("status") == "error" and "uncertain" in str(result.get("message", "")).lower():
            # Outcome unknown: the broker may hold the order, so a blind retry could
            # double it. Keep the key held for the completed-order window.
            live_safety.record_idempotency(idem, "UNKNOWN")
        return result

    # ── a manual SELL of something we hold is an EXIT ──────────────────────────
    # Routing it through the monitor takes the same `_exiting` claim an automatic
    # exit takes, so the user's sell and a trail/GTT exit cannot both place a SELL
    # for one position — and the registry, realized PnL and guard release all happen
    # exactly once, instead of the position lingering "open" after a manual close.
    if norm == "sell":
        held = positions.get(uid, option_symbol)
        if is_live and (
            held is None
            or held.status not in (positions.OPEN, positions.PENDING)
            or str(held.exchange or "").strip().upper() != str(exchange or "").strip().upper()
            or str(getattr(held, "account_id", "") or "").strip() != account_id
            or str(getattr(held, "product", "") or "").strip().upper() != "NRML"
            or int(quantity) != int(held.qty)
        ):
            return {"status": "blocked", "reason": "manual_exit_requires_exact_tracked_holding",
                    "message": ("Live exits must sell the exact quantity of a position Sterling "
                                "tracks (NRML, same exchange). Partial or untracked exits: use Kite.")}
        if held is not None and held.status in (positions.OPEN, positions.PENDING):
            # The exit price is only used for the activity line and the realized-PnL
            # figure that feeds the INR daily-loss breaker. Passing the STOP there books
            # every discretionary exit as if it had been stopped out, which is a
            # fabricated number in both directions — so ask for the real one, and fall
            # back to the stop only if the quote fails.
            exit_px = held.stop_premium
            try:
                key = f"{held.exchange}:{held.symbol}"
                q = await client.get_ltp([key])
                exit_px = float((q or {}).get(key, {}).get("last_price") or held.stop_premium)
            except Exception:  # noqa: BLE001
                pass
            exited = await monitor._exit_position(
                client, uid, held, exit_px, reason="manual exit from the board",
                price_stop_exit=False)
            if not exited:
                # `_exit_position` bails without selling when another exit path already
                # holds this position, or when a broker stop it could not cancel may
                # already be selling it. Reporting "closed" here would be a lie the user
                # acts on — and the idempotency key must stay unrecorded, or the retry
                # would come back "Already submitted" for the next 60 seconds.
                state.log(uid, "order_failed",
                          f"⚠ {option_symbol}: manual exit did NOT go through — the position "
                          f"is STILL OPEN. Check Zerodha for a resting or triggered stop.")
                return {"status": "error", "order_id": held.order_id or "",
                        "message": ("Could not close the position — it is still open. A broker "
                                    "stop may already be selling it, or another exit is in "
                                    "flight. Check Zerodha, then retry."),
                        "protected": False, "protection": "position still open"}
            live_safety.record_idempotency(idem, held.exit_order_id or "manual-exit")
            # `_exit_position` always exits the WHOLE tracked position — a GTT-protected
            # holding cannot be part-sold without re-arming the trigger for the remainder,
            # which it does not do. Say so rather than let a smaller requested quantity
            # imply a partial close happened.
            return {"status": "ok", "order_id": held.exit_order_id or "",
                    "message": "Exit submitted; awaiting broker fill confirmation",
                    "protected": False, "protection": "exit pending broker confirmation"}

    cfg = state.get_effective_config(uid)
    plan = None
    if norm == "buy" and getattr(cfg, "protect_manual_orders", True):
        plan = protection.plan_for_symbol(uid, option_symbol)

    # Only a simulated account reaches here: a live BUY went to
    # `_place_live_manual_buy` above, and a live SELL either matched a tracked
    # holding and exited through the monitor, or was refused. A simulated order
    # is still an exposure increase, so it takes the same canonical door — which
    # means it is also subject to the same admission authority and the same
    # capital evidence rather than being allowed on the grounds of being fake.
    from math import isfinite
    acct = client_account_id
    try:
        available = await available_fo_capital(client)
    except Exception as exc:  # noqa: BLE001
        state.log(uid, "order_failed", f"{side} {option_symbol}: capital unreadable: {exc}")
        return {"status": "error", "message": "Capital evidence unavailable"}
    if not isfinite(available) or available <= 0:
        return {"status": "blocked", "reason": "broker_capital_unavailable_or_insufficient"}

    from app.core.mode_execution import timeframe_minutes
    try:
        result = await canonical_entry.submit_entry(
            client=client, uid=uid, account_id=acct, symbol=option_symbol,
            exchange=exchange, side=side.upper(), quantity=quantity,
            evidence=canonical_entry.EntryEvidence(
                available_capital=available, capital_required=0.0,
                generation_id="manual-v1", signal_id=idem),
            order_type="market_order", tag=idem,
            payload={"horizon_mode": cfg.horizon_mode,
                     "signal_timeframe_minutes": timeframe_minutes(
                         cfg.horizon_mode, cfg.signal_timeframe_minutes)})
    except KiteError as exc:
        state.log(uid, "order_failed", f"{side} {option_symbol}: {exc}")
        return {"status": "error", "message": str(exc)}
    except Exception as exc:  # noqa: BLE001
        state.log(uid, "order_failed", f"{side} {option_symbol}: {exc}")
        return {"status": "error", "message": str(exc)}

    if not result.success:
        if result.status == "UNKNOWN":
            state.log(uid, "order_failed", f"{side} {option_symbol}: {result.error}")
            live_safety.record_idempotency(idem, "UNKNOWN")
            return {"status": "error", "message": "Order outcome uncertain; reconcile with the broker"}
        state.log(uid, "order_blocked", f"{side} {option_symbol} blocked: {result.error}")
        return {"status": "blocked", "reason": result.error or "canonical_execution_refused"}

    oid = result.order_id
    if oid:
        live_safety.record_idempotency(idem, oid)
    state.log(uid, "order_placed", f"{side} {quantity} {option_symbol} (#{oid})")

    if norm != "buy":
        return {"status": "ok", "order_id": oid, "message": "Order submitted"}

    armed = await arm_manual_option_buy(
        client, uid, option_symbol=option_symbol, exchange=exchange,
        quantity=quantity, order_id=oid, plan=plan)
    return {"status": "ok", "order_id": oid, "message": "Order submitted", **armed}


async def _place_live_manual_buy(client, uid, symbol, quantity, exchange, order_type, limit_price,
                                 variety: str = "regular"):
    """Manual live entries share durable submission and require a fresh server plan."""
    from math import isfinite
    from app.services.kite_engine.execution_lifecycle import account_id, register_pending

    intent = None
    try:
        cfg = state.get_effective_config(uid)
        reasons = autoexec_preflight(uid)
        if reasons:
            raise ValueError("; ".join(reasons))
        if not cfg.protect_manual_orders:
            raise ValueError("live_manual_protection_required")
        if cfg.stop_mode not in {"broker", "both"}:
            raise ValueError("live_manual_broker_stop_required")
        # Manual requests use the same completed-bar freshness/session gate as auto entries.
        rows = []
        for candidate in protection._rows_for(uid):
            leg = next((l for l in (candidate.legs or [])
                        if getattr(l, "option_symbol", "") == symbol), None)
            if leg is None:
                continue
            # Merged parent rows carry the newest timestamp across all legs.
            # Entry authority belongs to this contract's own signal generation.
            leg_stamp = getattr(leg, "signal_timestamp_ms", None)
            from copy import copy
            candidate = copy(candidate)
            candidate.scan_refresh_state = getattr(leg, "scan_refresh_state", None) or getattr(candidate, "scan_refresh_state", None)
            if leg_stamp and candidate.source == "derivatives":
                candidate.timestamp_ms = leg_stamp
            rows.append(candidate)
        row = next((r for r in rows if not entry_data_block_reason(
            r, exchange=exchange, buffer_minutes=cfg.block_entry_minutes_before_close)), None)
        if row is None:
            raise ValueError("stale_or_closed_manual_signal")
        # Resolve the stop from the exact admitted row, never a duplicate symbol
        # in another mode, source, interval or historical generation.
        plan = protection.plan_for_symbol(uid, symbol, rows=[row])
        if not plan or not plan.live or not plan.protectable or plan.exchange != exchange:
            raise ValueError("fresh_protectable_plan_required")
        from app.core.mode_execution import freeze_policy, carry_entry_refusal, timeframe_minutes
        mode = getattr(cfg, "horizon_mode", "swing")
        timeframe = timeframe_minutes(mode, getattr(cfg, "signal_timeframe_minutes", None))
        if getattr(row, "horizon_mode", "swing") != mode or getattr(row, "signal_timeframe_minutes", 60) != timeframe:
            raise ValueError("manual_signal_mode_or_timeframe_mismatch")
        now = datetime.now(_IST)
        mode_policy = freeze_policy("supertrend", mode, now, exchange=exchange)
        refusal = carry_entry_refusal(mode_policy, expiry=plan.expiry, now=now, stop_mode=cfg.stop_mode)
        if refusal:
            raise ValueError(refusal)
        mode_policy.update(signal_timeframe_minutes=timeframe, time_stop_bars=cfg.time_stop_bars)
        prior = positions.get(uid, symbol)
        if prior and prior.status in (positions.OPEN, positions.PENDING):
            raise ValueError("live_scale_in_blocked")
        if plan.lot_size <= 0 or quantity % plan.lot_size or quantity > cfg.max_lots * plan.lot_size:
            raise ValueError("invalid_live_lot_quantity")
        if order_type not in {"MARKET", "LIMIT"}:
            raise ValueError("unsupported_engine_order_type")
        from app.services.kite_engine.execution_evidence import entry_evidence
        evidence = await entry_evidence(client, symbol, exchange, quantity)
        if evidence.lot_size != plan.lot_size:
            raise ValueError("board_contract_metadata_changed")
        premium = evidence.last_price
        if not isfinite(premium) or not 0 < plan.stop_premium < premium:
            raise ValueError("live_quote_or_stop_invalid")
        ceiling = float(limit_price) if order_type == "LIMIT" else evidence.buy_limit
        if not isfinite(ceiling) or ceiling <= plan.stop_premium:
            raise ValueError("invalid_entry_price")
        from decimal import Decimal
        if Decimal(str(ceiling)) % Decimal(str(evidence.tick_size)):
            raise ValueError("limit_price_not_on_exchange_tick")
        available = await available_fo_capital(client)
        required = ceiling * quantity
        if not isfinite(available) or available <= 0 or required > available:
            raise ValueError("broker_capital_unavailable_or_insufficient")
        from app.services.shared_risk import sizing_inputs, daily_loss_limit
        risk_capital, effective_risk_pct = sizing_inputs(uid, available, cfg.risk_pct)
        if sizing.fill_envelope_refusal(ceiling, plan.stop_premium, quantity,
                                        risk_capital, effective_risk_pct, direction="long"):
            raise ValueError("manual_entry_exceeds_risk_budget")
        if cfg.max_daily_loss_pct is not None:
            # Do not treat an absent/stale MTM snapshot as zero for a live BUY.
            try:
                mtm = await live_safety.refresh_open_mtm(uid, client)
                day_pnl = float(state.daily_realized_pnl(uid)) + float(mtm)
                loss_limit = float(daily_loss_limit(uid, available, cfg.max_daily_loss_pct))
            except Exception as exc:
                raise ValueError("manual_daily_loss_evidence_unavailable") from exc
            if not isfinite(day_pnl) or not isfinite(loss_limit) or loss_limit <= 0:
                raise ValueError("manual_daily_loss_evidence_unavailable")
            if day_pnl <= -loss_limit:
                raise ValueError("daily_loss_limit")
        # A strategy signal authorizes this session only. Queuing next-session
        # exposure requires a separately reviewed, persisted AMO policy.
        if variety == "amo":
            raise ValueError("strategy_amo_policy_unavailable")
        reason = entry_data_block_reason(row, exchange=exchange,
                                         buffer_minutes=cfg.block_entry_minutes_before_close)
        if reason:
            raise ValueError(reason)
        from app.services.exchanges.kite import accounts
        if not accounts.client_is_current(client, user_id=uid):
            raise ValueError("account_changed_before_submission")
        payload = dict(symbol=symbol, exchange=exchange, lot_size=plan.lot_size,
                       entry_premium=premium, stop_premium=plan.stop_premium,
                       direction=plan.direction, signal_direction=plan.signal_direction,
                       underlying=plan.underlying, token=plan.token, entry_spot=plan.entry_spot,
                       entry_delta=plan.entry_delta, strike=plan.strike, expiry=plan.expiry,
                       target_premium=plan.target_premium, stop_mode=cfg.stop_mode,
                       exit_mode=cfg.exit_mode, variety=variety, allow_amo=(variety == "amo"),
                       horizon_mode=mode, mode_policy=mode_policy)
        acct = account_id(client)
        entry_evidence_proof = canonical_entry.EntryEvidence(
            available_capital=available, capital_required=required,
            generation_id="manual-v1",
            signal_id=f"{row.source}:{row.timestamp_ms}:{row.direction}")
    except Exception as exc:
        return {"status": "blocked", "reason": str(exc)}

    # The canonical service owns the journal for this order: it reserves, claims,
    # rechecks safety with nothing between that check and the send, acknowledges,
    # and records an uncertain submission. Reserving here as well would put two
    # intents behind one trade.
    #
    # Bounded LIMIT price makes the reserved premium an actual upper bound.
    result = await canonical_entry.submit_entry(
        client=client, uid=uid, account_id=acct, symbol=symbol, exchange=exchange,
        side="BUY", quantity=quantity, evidence=entry_evidence_proof,
        order_type="limit_order", limit_price=round(ceiling, 2), payload=payload)

    if result.status == "UNKNOWN":
        return {"status": "error", "message": "Entry outcome uncertain; broker reconciliation required"}
    if not result.success or not result.order_id:
        return {"status": "blocked", "reason": result.error or "canonical_execution_refused"}

    intent = order_journal.find(uid=uid, account_id=acct, order_id=result.order_id)
    if intent is not None:
        register_pending(intent, result.order_id)
    return {"status": "ok", "order_id": result.order_id, "protected": False,
            "execution_state": "ACKNOWLEDGED", "variety": variety, "amo": variety == "amo",
            "protection_owner": "engine", "intent_key": getattr(intent, "intent_key", None),
            "protection_state": "AWAITING_FILL",
            "protection": "Engine protection will be verified after confirmed fill",
            "plan": {"stop_premium": plan.stop_premium, "target_premium": plan.target_premium,
                     "quantity": quantity, "mode_policy": mode_policy},
            "message": "Entry submitted; fill pending"}


async def arm_manual_option_buy(client, uid: str, *, option_symbol: str, exchange: str,
                                quantity: int, order_id: str, plan=None) -> dict:
    """Turn a just-placed hand-made option BUY into a protected position.

    Returns ``{"protected": bool, "protection": str}`` — never raises and never unwinds:
    the order is already live at the exchange, so a failure here is reported, not
    thrown at a caller who can no longer undo the trade. An entry we could not protect
    still succeeded as an ORDER; what must not happen is the board rendering an SL, a
    TSL and a Target beside a position that has none.

    Shared by BOTH order paths on purpose. ``/kite/engine/order`` (detail panel,
    Telegram) is not the one the signal board's Buy button reaches — that goes Buy →
    OrderWindow → ``POST /kite/orders`` — so arming only the first left every entry
    clicked from the board unguarded.
    """
    cfg = state.get_effective_config(uid)
    if plan is None and getattr(cfg, "protect_manual_orders", True):
        plan = protection.plan_for_symbol(uid, option_symbol)
    if plan is None:
        reason = ("this contract is not on the current board, so there is no stop to arm"
                  if getattr(cfg, "protect_manual_orders", True)
                  else "automatic protection for manual orders is switched off")
        state.log(uid, "info", f"⚠ {option_symbol} is UNPROTECTED — {reason}")
        return {"protected": False, "protection": reason}
    if not plan.protectable:
        reason = "the signal has no premium stop for this contract, so nothing was armed"
        state.log(uid, "info", f"⚠ {option_symbol} is UNPROTECTED — {reason}")
        return {"protected": False, "protection": reason}

    # A stop that is not below the live premium is not a stop. Arm ZERO rather than
    # skip arming altogether: the registry row, the tick subscription and — the
    # expensive one — the expiry square-off all still apply, so a physically-settled
    # stock option cannot go to delivery just because its stop was unusable.
    stale = await protection.stale_stop_reason(client, plan)
    stop_to_arm = 0.0 if stale else plan.stop_premium

    try:
        armed = await protection.arm_position(
            client, uid, symbol=plan.symbol, exchange=plan.exchange or exchange,
            token=plan.token, qty=quantity, lot_size=plan.lot_size,
            entry_premium=plan.entry_premium, stop_premium=stop_to_arm,
            order_id=order_id, stop_mode=cfg.stop_mode, direction=plan.direction,
            # Hand-placed is the path essentially every real position takes, so leaving
            # this off meant the C5 fix reached almost nothing.
            signal_direction=plan.signal_direction,
            vehicle="otm_options", underlying=plan.underlying, exit_mode=cfg.exit_mode,
            entry_spot=plan.entry_spot, entry_delta=plan.entry_delta,
            strike=plan.strike, expiry=plan.expiry, target_premium=plan.target_premium)
    except Exception as exc:  # noqa: BLE001
        log.warning("manual order arming failed for %s/%s: %s", uid, option_symbol, exc)
        state.log(uid, "order_failed",
                  f"⚠ {option_symbol} filled but could NOT be protected: {exc}")
        return {"protected": False, "protection": f"arming failed: {exc}"}

    if stale:
        state.log(uid, "order_failed",
                  f"⚠ {option_symbol} has NO STOP — {stale}. It is tracked (tick monitor + "
                  f"expiry square-off) but you must set a stop yourself.")
        return {"protected": False, "protection": f"no stop armed — {stale}"}
    state.log(uid, "order_placed", f"{option_symbol} protected — {armed.describe()}")
    return {"protected": armed.protected, "protection": armed.describe()}


async def disarm_for_manual_exit(client, uid: str, option_symbol: str) -> str:
    """Take the broker stop off a position the user is selling by hand. Returns a note
    for the caller, or "".

    A resting GTT plus a hand-placed SELL is the orphan case: once the user's sell
    fills, the trigger has nothing behind it, and if it later fires the account goes
    NAKED SHORT an option. Cancelling first is strictly safer than cancelling after —
    the worst case is a few seconds with only the tick monitor guarding.
    """
    held = positions.get(uid, option_symbol)
    if held is None or held.status not in (positions.OPEN, positions.PENDING) or not held.gtt_id:
        return ""
    from app.services.snapback_family_mode import (
        INTENT_REDUCE,
        canonical_broker_capability,
    )
    old_gtt = int(held.gtt_id)
    with canonical_broker_capability(
        f"manual-exit-disarm:{getattr(held, 'account_id', '') or 'paper'}:{option_symbol}:{old_gtt}",
        intent=INTENT_REDUCE,
    ):
        outcome = await protective_stop.cancel_stop_result(client, old_gtt)

    safe = outcome == protective_stop.CANCELLED
    status = protective_stop.STOP_ABSENT
    if not safe:
        status = await protective_stop.stop_status(
            client,
            old_gtt,
            tradingsymbol=option_symbol,
            direction=held.direction,
            exchange=held.exchange,
            product=str(getattr(held, "product", "") or "NRML").upper(),
            qty=int(held.qty),
        )
        safe = status == protective_stop.STOP_ABSENT

    if safe:
        positions.update_stop(uid, option_symbol, held.stop_premium, gtt_id=0)
        state.log(
            uid,
            "info",
            f"{option_symbol}: broker GTT #{old_gtt} is out of the way for a "
            "hand-placed SELL",
        )
        return ""

    state.log(
        uid,
        "order_failed",
        f"⚠ {option_symbol}: broker GTT #{old_gtt} is not proven absent "
        f"({outcome}/{status}); refusing to forget broker protection",
    )
    return (
        f"broker stop #{old_gtt} is not proven absent "
        f"({outcome}/{status}) — check Zerodha"
    )


#: Below this the readiness check warns (and at zero it blocks); doctor fails on it.
MIN_LIVE_CAPITAL_INR = 25000.0  # 1-lot index options


async def available_fo_capital(client) -> float:
    """Available F&O-segment capital (INR) for risk sizing. Falls back to 0 on
    error — sizing then floors to 1 lot."""
    try:
        margins = await client.get_margins("equity")
        # Kite nests available cash under available.live_balance / available.cash.
        avail = (margins or {}).get("available", {}) if isinstance(margins, dict) else {}
        return float(avail.get("live_balance") or avail.get("cash") or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0


def _num(v) -> float:
    try:
        f = float(v or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) else 0.0


async def account_equity_inr(client, uid: str, *, strict: bool = True) -> tuple:
    """``(equity_inr, source)`` — the figure the drawdown breaker is fed.

    Equity, not F&O margin: ``available_fo_capital`` (``live_balance``) falls as
    margin and premium are blocked, so a breaker fed it reads every new position
    as a drawdown and every exit as a recovery. Equity is instead
    ``opening_balance + intraday_payin - payout`` (the account's start-of-day cash,
    unaffected by margin blocking) ``+ today's realized P&L + unrealized MTM of open
    positions`` (broker net book, ``live_safety.refresh_open_book``) ``+ the carried
    adjustment`` (``live_safety.carried_equity_adjustment_inr``): the opening balance
    no longer holds the premium of an option bought on an earlier day, so without it
    an overnight carry reads as a drawdown of its whole premium the next morning.
    When the broker reports no opening balance it falls back to
    ``live_balance/cash + unrealized`` (cash already nets every premium paid).
    Raises when the margins cannot be read, and (``strict``, i.e. live) when the
    position book cannot; a paper account without a book counts its MTM as 0.
    """
    margins = await client.get_margins("equity")
    if not isinstance(margins, dict):
        raise RuntimeError("margins unreadable")
    avail = margins.get("available") or {}
    util = margins.get("utilised") or {}
    try:
        mtm, net = await live_safety.refresh_open_book(uid, client)
    except Exception:  # noqa: BLE001
        if strict:
            raise
        mtm, net = 0.0, []
    opening = _num(avail.get("opening_balance"))
    if opening > 0:
        base = opening + _num(avail.get("intraday_payin")) - _num(util.get("payout"))
        carried = live_safety.carried_equity_adjustment_inr(net)
        src = "opening_balance+payin-payout+realized+unrealized"
        return (base + float(state.daily_realized_pnl(uid)) + mtm + carried,
                src + "+carried" if carried else src)
    cash = _num(avail.get("live_balance") or avail.get("cash"))
    return cash + mtm, "cash+unrealized"


async def _flatten_on_daily_loss(client, uid: str, why: str) -> int:
    """Opt-in (``DailyLossConfig.flatten_on_breach``): request exits for every open
    SuperTrend position through the monitor's normal exit path. Exits are never
    blocked by any breaker. Returns how many exit requests were acknowledged."""
    sent = 0
    for p in positions.open_positions(uid):
        if p.status != positions.OPEN or p.exit_order_id:
            continue
        key = f"{p.exchange}:{p.symbol}"
        ltp = float(p.stop_premium or p.fill_price or 0.0)
        try:
            q = await client.get_ltp([key])
            ltp = float((q or {}).get(key, {}).get("last_price") or ltp)
        except Exception as exc:  # noqa: BLE001
            log.debug("ltp fallback for %s: %s", key, exc)
        try:
            if await monitor._exit_position(client, uid, p, ltp, price_stop_exit=False,
                                            reason=f"daily-loss flatten: {why}"):
                sent += 1
        except Exception as exc:  # noqa: BLE001
            state.log(uid, "order_failed", f"{p.symbol}: daily-loss flatten exit failed: {exc}")
    return sent


_IV_ASSUMPTION = 0.18  # fixed BS IV for delta translation (matches the study harness)


def _dte_from_expiry(expiry: str, today: Optional[datetime] = None) -> float:
    """Calendar days to an option ``expiry`` ("YYYY-MM-DD…"). Floored at 1 so a
    same-/next-day weekly still prices with non-degenerate greeks. Returns a safe
    default (7) if the string can't be parsed."""
    try:
        d = datetime.strptime(str(expiry)[:10], "%Y-%m-%d").date()
        ref = (today or datetime.now(_IST)).date()
        return float(max(1, (d - ref).days))
    except Exception:  # noqa: BLE001
        return 7.0


#: Widest solved IV still treated as a real market quote (1% … 300%). ``implied_vol``
#: clamps into [1e-3, 5.0], and a solve pinned near either bound means the price it was
#: given is not a tradable one — a stale print, a crossed book, or a premium below
#: intrinsic. Those fall back to the assumption rather than poisoning the delta.
_IV_SOLVE_BOUNDS = (0.01, 3.0)


def _effective_iv(*, price: float, spot: float, strike: float, dte_days: float,
                  option_type: str, fallback: float = _IV_ASSUMPTION) -> float:
    """The volatility to translate an underlying move into a premium move with.

    Prefers the IV backed out of the option's OWN last price. The delta that carries
    the underlying's SuperTrend level into a premium stop is sensitive to vol, and a
    flat 18% assumption is wrong by a wide margin on most real chains — an index
    weekly frequently prints north of 25%, a single stock far more around results. The
    consequence is not academic: the broker's GTT trigger ends up at a different
    premium from the stop the board is showing for the same position, so the two
    disagree about where the trade is protected.

    Solving from the same quote the entry premium came from makes them agree. When the
    quote is missing or the solve is degenerate, the caller's assumption stands.
    """
    if price <= 0 or spot <= 0 or strike <= 0 or dte_days <= 0:
        return fallback
    try:
        solved = implied_vol(price=float(price), spot=float(spot), strike=float(strike),
                             dte_days=float(dte_days), option_type=option_type)
    except Exception as _exc:  # noqa: BLE001
        log.debug("suppressed: %s", _exc)
        return fallback
    lo, hi = _IV_SOLVE_BOUNDS
    return solved if lo <= solved <= hi else fallback


async def _resolve_premium_stop(
    client, *, exch: str, symbol: str, strike: float, expiry: str,
    option_type: str, spot: float, trail_level: float, iv: float = _IV_ASSUMPTION,
) -> tuple:
    """Fetch an option's LTP and derive a delta-implied premium stop from the
    underlying ST ``trail_level``. Returns ``(entry_premium, stop_premium, delta)``.

    Shared by the OTM (spot-signal) and deep-ITM auto-exec paths so the spot→premium
    stop translation lives in exactly one place. ``entry_premium`` is 0 when the quote
    is unavailable (caller then degrades to single-lot sizing + the tick monitor).

    ``iv`` is only the FALLBACK. When the quote answers, the vol is solved out of that
    same premium instead — see ``_effective_iv``.
    """
    entry_premium = 0.0
    qkey = f"{exch}:{symbol}"
    try:
        q = await client.get_ltp([qkey])
        if q and qkey in q:
            entry_premium = float(q[qkey].get("last_price") or 0.0)
    except Exception as _exc:  # noqa: BLE001
        log.debug("suppressed: %s", _exc)
    dte = _dte_from_expiry(expiry)
    eff_iv = _effective_iv(price=entry_premium, spot=float(spot), strike=float(strike),
                           dte_days=dte, option_type=option_type, fallback=iv)
    g = black_scholes_greeks(spot=float(spot), strike=float(strike), dte_days=dte,
                             iv=eff_iv, option_type=option_type)
    # SIGNED delta: + for a CE, − for a PE. Falls back to a signed ±0.5 if BS returns
    # a degenerate 0 so the translation still produces a stop on either side.
    delta = g.delta if g.delta != 0.0 else (0.5 if str(option_type).upper().startswith("C") else -0.5)
    # Down to the 0.05 tick: this becomes the broker's trigger price.
    stop_premium = floor_to_tick(premium_stop_from_move(
        entry_premium=entry_premium, delta=delta, spot=float(spot), trail_level=float(trail_level))) or 0.0
    return entry_premium, stop_premium, delta


@dataclass
class _ResolvedTrade:
    """The instrument the auto-exec should actually trade for the chosen vehicle."""
    symbol: str
    exchange: str
    token: int
    lot_size: int
    entry_px: float            # premium (options) or index price (futures)
    stop_px: float             # premium stop (options) or index-point stop (futures)
    delta: float = 0.0         # |BS delta| for option vehicles (0 for futures)
    strike: float = 0.0
    expiry: str = ""


async def _resolve_future(client, item, expiry_pref: str) -> Optional[futures_mod.FuturesPick]:
    """Resolve the near/next-month index future for an underlying from the warm
    instrument dump (no extra network round-trip on a warm cache)."""
    exch = item.option_exchange  # NFO / BFO
    try:
        dump = await client.search_instruments("", exch, limit=1_000_000)
    except Exception:  # noqa: BLE001
        return None
    return futures_mod.pick_futures_contract(
        dump, name=item.tradingsymbol, exchange=exch,
        expiry_preference="next" if expiry_pref == "next" else "near",
        today=datetime.now(_IST).date())


async def _futures_entry_and_stop(
    client, *, exchange: str, symbol: str, spot: float, trail_level: float,
) -> tuple:
    """Translate an UNDERLYING-domain entry and trail into the futures contract's own
    price domain. Returns ``(entry, stop)``, or ``(0.0, 0.0)`` when it cannot.

    A future trades at spot plus basis (cost of carry less dividends). On an index
    that is tens of points; on a single-stock future it is larger, and it can be
    NEGATIVE (a discount). Using the index level as the futures entry mis-states the
    entry that every realized-PnL figure is derived from, and using the underlying's
    SuperTrend level as the GTT trigger puts the broker's stop a whole basis from
    where it was meant to sit — in a discount, on the wrong side of the last traded
    price, where the exchange either rejects the trigger or fires it at once.

    Futures track spot ~1:1, so the stop DISTANCE is already correct and only the
    level needs shifting: ``stop = trail + (futures_ltp − spot)``. That holds for both
    directions — a long's stop sits below the entry and a short's above it, by the
    same number of points as on the underlying chart.

    Returning zeros on an unavailable quote lets the caller's existing "no stop, no
    trade" guard refuse the entry, rather than opening a position whose protective
    trigger is in the wrong units.
    """
    if spot <= 0 or trail_level <= 0:
        return 0.0, 0.0
    key = f"{exchange}:{symbol}"
    try:
        quote = await client.get_ltp([key])
        last = float((quote or {}).get(key, {}).get("last_price") or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0, 0.0
    if last <= 0:
        return 0.0, 0.0
    return last, max(0.0, trail_level + (last - spot))


async def _resolve_deep_itm(client, item, row, cfg) -> Optional[_ResolvedTrade]:
    """Resolve a deep-ITM (≈delta-0.9) CE/PE for the signal direction, with an
    LTP-based entry premium and a delta-implied premium stop derived from the
    underlying ST trail. Returns None if the strike can't be resolved."""
    exch = item.option_exchange
    try:
        dump = await client.search_instruments("", exch, limit=1_000_000)
    except Exception:  # noqa: BLE001
        return None
    today = datetime.now(_IST).date()
    chain = chain_rows_for(dump, item.tradingsymbol, today)
    if not chain:
        return None
    direction = "long" if getattr(row, "direction", "long") in ("long", "bull", 1) else "short"
    # Strike SELECTION keeps the flat assumption: picking a ~0.9-delta strike compares
    # candidates across a whole chain, and solving a real IV for each would need a
    # quote per strike. The chosen leg's protective stop does not — it is derived from
    # that one contract's own price, and `_resolve_premium_stop` solves the vol there.
    iv = _IV_ASSUMPTION
    expiry_types = tuple(cfg.scan_expiries or ())
    if cfg.target_delta:
        pick = pick_by_delta(chain, spot=row.spot, direction=direction,
                             target_delta=float(cfg.target_delta), iv=iv,
                             expiry_types=expiry_types, today=today)
    else:
        picks = pick_strikes(chain, spot=row.spot, direction=direction,
                             moneynesses=[cfg.itm_depth or "ITM10"],
                             expiry_types=expiry_types, today=today,
                             **expiry_window_of(cfg))
        pick = picks[0][1] if picks else None
    if pick is None or not pick.option_symbol:
        return None

    # entry premium (single LTP quote) + delta-implied premium stop from the
    # underlying ST trail — the SAME translation used for spot-mode OTM legs.
    entry_premium, stop_premium, delta = await _resolve_premium_stop(
        client, exch=exch, symbol=pick.option_symbol, strike=float(pick.strike),
        expiry=pick.expiry, option_type=pick.option_type,
        spot=float(row.spot), trail_level=float(row.stop_loss or row.spot), iv=iv)
    return _ResolvedTrade(
        symbol=pick.option_symbol, exchange=exch, token=int(pick.token or 0),
        lot_size=int(pick.lot_size or 0), entry_px=entry_premium, stop_px=stop_premium,
        delta=delta, strike=float(pick.strike), expiry=str(pick.expiry))


#: A signal stays executable for this long after its bar CLOSES. The floor covers the
#: bar-close scan grace (~3s) plus one scan of the lane: at 1m, a TTL of one bar (60s)
#: left no room for the scan that produced the row, so 1m signals expired before they
#: could be placed. The cap keeps hourly at its historical 10 minutes.
ENTRY_TTL_MIN_S = 90
ENTRY_TTL_MAX_S = 600
#: Extra time a scan pass that STARTED inside the TTL has to reach the placement:
#: accounts are scanned one after another and each candidate's option history is
#: fetched before ``place_cb``, so a pass that saw the signal in time can still get
#: to it after the TTL. Capped at the TTL itself (1m: 90s + 90s).
SCAN_PASS_BUDGET_MAX_S = 180


def entry_ttl_seconds(timeframe_minutes: int) -> int:
    """Seconds after bar close during which a closed-bar signal may still enter."""
    return min(max(int(timeframe_minutes) * 60, ENTRY_TTL_MIN_S), ENTRY_TTL_MAX_S)


def scan_pass_budget_seconds(timeframe_minutes: int) -> int:
    """Placement grace past the TTL for a scan pass that started inside the TTL."""
    return min(entry_ttl_seconds(timeframe_minutes), SCAN_PASS_BUDGET_MAX_S)


def _intraday_entry_cut(mode: str, now: datetime) -> bool:
    """A session-bound lane (``allow_overnight`` False: ultra-scalp, scalp, intraday)
    takes no new entry at or after ``INTRADAY_ENTRY_CUTOFF`` (15:00 IST): it is
    flattened at ``INTRADAY_FLAT_BY`` (15:15), so a later entry pays the spread
    twice for minutes of exposure. The same clock Gamma Unwind uses; carry lanes
    (overnight, swing) keep only ``block_entry_minutes_before_close``."""
    from app.core.horizon import timeline_for
    from app.core.intraday_session import INTRADAY_ENTRY_CUTOFF
    return (not timeline_for(mode).allow_overnight
            and now.astimezone(_IST).time() >= INTRADAY_ENTRY_CUTOFF)


def entry_data_block_reason(row, *, exchange: str, buffer_minutes: int,
                            scan_started_at: Optional[datetime] = None) -> str:
    """Why ``row`` may not enter now ("" when it may).

    Freshness is measured from the signal bar's close. Without ``scan_started_at``
    (manual entries) the signal must be within ``entry_ttl_seconds`` now. With it
    (the auto path: when this scan pass began), the pass must have STARTED within
    the TTL, and the placement must land within the TTL plus
    ``scan_pass_budget_seconds`` — a late-running pass that saw the signal in time
    still trades it, while a pass that began after the TTL never does.
    """
    if getattr(row, "scan_refresh_state", None):
        return "signal_refresh_" + row.scan_refresh_state
    if getattr(row, "developing", False) is True:
        # Forming-bar preview: it can repaint before the bar closes.
        return "developing_bar_signal"
    reason = market_hours.entry_block_reason(
        exchange=exchange, cash_signal=row.source != "derivatives", buffer_minutes=buffer_minutes)
    if reason:
        return reason
    from app.core.mode_execution import timeframe_minutes
    try:
        minutes = timeframe_minutes(getattr(row, "horizon_mode", "swing"),
                                    getattr(row, "signal_timeframe_minutes", None))
        signal_at = datetime.fromtimestamp(row.timestamp_ms / 1000, _IST)
        now = datetime.now(_IST)
        age_after_close = (now - signal_at).total_seconds() - minutes * 60
        # Measured from bar close: one bar, floored for the scan budget (1m → 90s),
        # capped so hourly retains its 10m TTL.
        ttl = entry_ttl_seconds(minutes)
        deadline = ttl
        if scan_started_at is not None:
            started_age = (scan_started_at - signal_at).total_seconds() - minutes * 60
            if started_age > ttl:
                return "stale_or_unclosed_signal"
            deadline = ttl + scan_pass_budget_seconds(minutes)
        if signal_at.date() != now.date() or not (0 <= age_after_close <= deadline):
            return "stale_or_unclosed_signal"
        if exchange in {"NFO", "BFO", "NSE", "BSE"} and _intraday_entry_cut(
                getattr(row, "horizon_mode", "swing"), now):
            return "intraday_entry_cutoff"
        # Signal timestamps are bar opens, never after the continuous session.
        if exchange in {"NFO", "BFO", "NSE", "BSE"}:
            from datetime import time
            if (not time(9, 15) <= signal_at.time() < time(15, 30)
                    or (signal_at + timedelta(minutes=minutes)).time() > time(15, 30)):
                return "signal_outside_continuous_session"
    except (ValueError, TypeError, OverflowError, AttributeError):
        return "invalid_signal_timeframe_or_timestamp"
    return ""


def supertrend_auto_entry_armed(cfg: EngineConfigModel) -> bool:
    """Whether SuperTrend may request automatic entry.

    `auto_execute` is the shared master switch used by every strategy.
    `supertrend_auto_execute` is this engine's own arming bit. Keeping this as
    a pure helper makes the authority contract testable without broker fixtures.
    """
    return bool(cfg.auto_execute and cfg.supertrend_auto_execute)


def _make_place_cb(client, uid: str):
    """Gated auto-exec: risk-sized option BUY (nearest-spot leg) under the same
    live-safety + idempotency checks as manual Kite orders, with a broker-side
    protective stop and tick-monitor registration. Logs every outcome.

    When directional_mode is ON and vehicle is 'futures', dispatches to the
    futures order path instead.  All existing behavior is preserved when
    directional_mode is OFF (default).

    A callback belongs to one scan pass (built per pass); its creation time is the
    pass start that ``entry_data_block_reason`` measures signal freshness from."""
    pass_started_at = datetime.now(_IST)

    async def _cb(row, item) -> None:
        cfg = state.get_effective_config(uid)
        from app.core.mode_execution import timeframe_minutes
        if (getattr(row, 'horizon_mode', 'swing') != cfg.horizon_mode
                or getattr(row, 'signal_timeframe_minutes', 60) != timeframe_minutes(cfg.horizon_mode, cfg.signal_timeframe_minutes)):
            state.log(uid, 'order_blocked', 'Signal mode/timeframe changed; rescan before entry')
            return
        # The leg nearest the money among those the expiry square-off would not sell at its
        # very next pass (see ``_without_expiring_legs``).
        tradable = _without_expiring_legs(row, cfg)
        args = option_order_args(tradable)  # primary (first) leg — existing options behavior
        if row.legs and not tradable.legs:
            state.log(uid, "order_blocked",
                      f"{row.underlying}: every candidate contract is inside the "
                      f"T-{int(cfg.expiry_square_off_days)} expiry square-off window — "
                      f"entry skipped (it would be sold again at once)")
            return
        if not args or not args["option_symbol"] or args["size"] <= 0:
            return
        client_mode = getattr(client, "_is_paper", None)
        if client_mode is not True and client_mode is not False:
            state.log(uid, "order_blocked",
                      f"{row.underlying}: broker mode is unknown — auto-entry skipped")
            return
        if (any(p.exit_order_id for p in positions._load(uid).values()
                if p.status in (positions.OPEN, positions.PENDING))
                or pnl_reconciliation_blockers(uid)):
            state.log(uid, "order_blocked", "unreconciled_exit_or_pnl")
            return
        health_reasons = autoexec_preflight(uid)
        if health_reasons:
            state.log(uid, "order_blocked", "; ".join(health_reasons))
            return

        # Live auto-entry must not depend on optional sizing/readiness UI paths
        # for two account-level invariants: capital must be readable and the
        # protective stop must rest at the broker. Keep the verified capital so
        # downstream sizing/loss checks do not turn a transient read into
        # inconsistent decisions.
        live_capital = None
        if _live_like(client):
            if cfg.stop_mode not in {"broker", "both"}:
                state.log(
                    uid,
                    "order_blocked",
                    f"{row.underlying}: live auto-entry requires broker-backed stop mode",
                )
                return
            live_capital = await available_fo_capital(client)
            if not isinstance(live_capital, (int, float)) or not math.isfinite(float(live_capital)) or float(live_capital) <= 0:
                state.log(
                    uid,
                    "order_blocked",
                    f"{row.underlying}: live F&O capital is unavailable — auto-entry skipped",
                )
                return
            live_capital = float(live_capital)
            if getattr(cfg, "max_daily_loss_pct", None) is None:
                state.log(
                    uid,
                    "order_blocked",
                    f"{row.underlying}: live auto-entry requires a daily-loss circuit breaker",
                )
                return

        # ── portfolio drawdown breaker: FIRST risk gate, on account equity ─────
        # Updated before every other risk gate (daily loss, filters, sizing,
        # liquidity) so its peak/state track every evaluation, and a tripped breaker
        # refuses the entry before anything else is asked. Only the structural
        # preconditions above (signal mode, broker mode, live capital/stop policy)
        # precede it. Fed equity (``account_equity_inr``), never the F&O margin
        # figure. An unreadable equity read refuses a live entry.
        dd_mult = 1.0
        if _live_like(client) and not cfg.wire_risk_infra:
            state.log(uid, "order_blocked",
                      f"{row.underlying}: live portfolio risk guards disabled — auto-entry refused")
            return
        if cfg.wire_risk_infra:
            try:
                equity, eq_src = await account_equity_inr(
                    client, uid, strict=client_mode is False)
            except Exception as exc:  # noqa: BLE001
                equity, eq_src = None, f"unreadable: {exc}"
            if equity is None or not math.isfinite(equity) or equity <= 0:
                if client_mode is False:
                    state.log(uid, "order_blocked",
                              f"{row.underlying}: account equity unavailable ({eq_src}) — "
                              f"drawdown breaker cannot run, auto-entry skipped")
                    return
            else:
                dd_mult, brk = state.drawdown_multiplier(uid, float(equity))
                if dd_mult <= 0.0:
                    state.log(uid, "order_blocked",
                              f"{row.underlying}: circuit breaker [{brk}] on equity "
                              f"₹{equity:.0f} — new entries halted")
                    return

        # Release scope is SuperTrend + Gamma-Unwind + Snapback.
        # Retired Navigator state is neither an execution gate nor a dependency
        # of SuperTrend origination in this release.

        # One open auto-position per "slot": per underlying for spot signals, per
        # contract for derivatives (so each fired CE/PE strike is independent).
        guard_key = args["option_symbol"] if row.source == "derivatives" else row.underlying
        if state.is_auto_open(uid, guard_key):
            return

        # ── "both"-mode cross guard ────────────────────────────────────────────
        # In scan_source="both", a spot signal and a derivatives signal on the SAME
        # underlying can both fire in one scan (their guard keys differ: underlying
        # vs option symbol). Block the second so one move isn't traded twice.
        if getattr(cfg, "scan_source", "spot") == "both" and any(
                op.underlying == row.underlying for op in positions.open_positions(uid)):
            state.log(uid, "info",
                      f"{row.underlying}: entry skipped — already holding a position on this "
                      f"underlying (both-mode cross guard)")
            return

        # Rechecked immediately before submission: scans cross session boundaries.
        blk = int(getattr(cfg, "block_entry_minutes_before_close", 0) or 0)
        session_reason = entry_data_block_reason(row, exchange=row.exchange, buffer_minutes=blk,
                                                 scan_started_at=pass_started_at)
        if session_reason:
            state.log(uid, "order_blocked", f"{row.underlying}: {session_reason}")
            return

        # ── INR daily-loss breaker (opt-in): halt new entries after a bad day ───
        if getattr(cfg, "max_daily_loss_pct", None) is not None:
            cap0 = live_capital if live_capital is not None else await available_fo_capital(client)
            # Realized + unrealized: an open book deep in MTM loss is a loss. The
            # MTM snapshot is the one the breaker above just refreshed; without a
            # fresh one, a live entry re-reads it and refuses if it cannot.
            mtm = live_safety.open_mtm_inr(uid)
            if mtm is None:
                try:
                    mtm = await live_safety.refresh_open_mtm(uid, client)
                except Exception as exc:  # noqa: BLE001
                    if getattr(client, "_is_paper", None) is not True:
                        state.log(uid, "order_blocked",
                                  f"{row.underlying}: open-position MTM unreadable ({exc}) — auto-entry skipped")
                        return
                    mtm = 0.0
            day_pnl = state.daily_realized_pnl(uid) + float(mtm or 0.0)
            from app.services.shared_risk import daily_loss_limit
            daily_limit = daily_loss_limit(uid, cap0, cfg.max_daily_loss_pct)
            if cap0 > 0 and day_pnl < 0 and (-day_pnl) >= daily_limit:
                state.log(uid, "order_blocked",
                          f"{row.underlying}: daily loss ₹{-day_pnl:.0f} (realized+unrealized) ≥ "
                          f"₹{daily_limit:.0f} — new entries halted for today")
                if live_safety.daily_loss_config(uid).flatten_on_breach:
                    await _flatten_on_daily_loss(
                        client, uid, f"₹{-day_pnl:.0f} ≥ ₹{daily_limit:.0f}")
                return

        # ── vehicle selection (directional mode; OFF ⇒ existing behavior) ──────
        use_futures = (cfg.directional_mode and cfg.vehicle == "futures"
                       and "futures" in cfg.enabled_vehicles)
        use_deep_itm = (cfg.directional_mode and cfg.vehicle == "deep_itm_options"
                        and "deep_itm_options" in cfg.enabled_vehicles)
        # Label reflects what is ACTUALLY traded — selecting a disabled vehicle
        # falls back to options, so it must not be labelled as that vehicle.
        vehicle_label = "futures" if use_futures else ("deep_itm_options" if use_deep_itm else "otm_options")
        # Signal direction (bull→long / bear→short). OPTIONS are ALWAYS long-premium
        # (we BUY a call for bull, a put for bear), so their stop stays a downside
        # premium stop regardless of bull/bear — only FUTURES carry the signal's
        # direction into a two-sided stop. (This is the P0 fix: previously a bear
        # PE-buy was mislabelled "short", inverting its GTT side + monitor exit.)
        signal_dir = "long" if getattr(row, "direction", "long") in ("long", "bull", 1) else "short"
        pos_direction = signal_dir if use_futures else "long"

        # ── optional entry-quality filters (None ⇒ off; never gate by default) ─
        if cfg.adx_min is not None and row.adx is not None and row.adx < float(cfg.adx_min):
            state.log(uid, "info", f"{row.underlying} entry skipped — ADX {row.adx:.1f} < {cfg.adx_min}")
            return
        if cfg.atr_pct_min is not None and row.atr_pct is not None and row.atr_pct < float(cfg.atr_pct_min):
            state.log(uid, "info", f"{row.underlying} entry skipped — ATR %ile {row.atr_pct:.0f} < {cfg.atr_pct_min}")
            return

        # ── resolve the tradable instrument for the chosen vehicle ─────────────
        # Defaults = the existing options leg (unchanged when directional_mode OFF).
        trade_symbol = args["option_symbol"]
        trade_exchange = args["exchange"]
        trade_token = int(args.get("token") or row.token or 0)
        trade_lot = int(args["lot_size"] or 0)
        entry_px = float(args.get("entry_premium") or 0.0)
        stop_px = float(args.get("stop_premium") or 0.0)
        # Only Navigator originations carry a target (from the AVWAP proposal). A
        # SuperTrend row has none by design — it exits on the trail or the red
        # counter — so this stays 0 and the GTT is a plain stop.
        target_px = 0.0
        # Delta-translation context stored on the position so every trailing update can
        # re-price the underlying ST level into a premium stop. Futures leave delta 0
        # (they trail in index points directly).
        pos_entry_spot = float(row.spot or 0.0)
        pos_delta = 0.0
        pos_strike = 0.0
        pos_expiry = ""

        if use_futures:
            fp = await _resolve_future(client, item, cfg.futures_expiry)
            if fp is None or not fp.tradingsymbol:
                state.log(uid, "order_blocked", f"{row.underlying}: futures contract unresolved — skipped")
                return
            trade_symbol, trade_exchange = fp.tradingsymbol, fp.exchange
            trade_token, trade_lot = int(fp.token or 0), int(fp.lot_size or 0)
            # The contract's OWN expiry. Left blank, `_square_off_expiring` skipped the
            # position entirely — and a single-stock future settles physically, so
            # riding one into expiry means taking delivery.
            pos_expiry = str(fp.expiry or "")
            # Futures risk is in INDEX POINTS, but the LEVELS belong to the futures
            # contract, not the underlying: it trades at spot plus basis.
            entry_px, stop_px = await _futures_entry_and_stop(
                client, exchange=trade_exchange, symbol=trade_symbol,
                spot=float(row.spot or 0.0), trail_level=float(row.stop_loss or 0.0))
            if entry_px <= 0:
                state.log(uid, "order_blocked",
                          f"{row.underlying} {trade_symbol}: no futures quote — cannot "
                          f"place the stop in the contract's own price domain, "
                          f"auto-entry skipped")
                return
        elif use_deep_itm:
            rt = await _resolve_deep_itm(client, item, row, cfg)
            if rt is None or not rt.symbol:
                state.log(uid, "order_blocked", f"{row.underlying}: deep-ITM strike unresolved — skipped")
                return
            trade_symbol, trade_exchange = rt.symbol, rt.exchange
            trade_token, trade_lot = rt.token, rt.lot_size
            entry_px, stop_px = rt.entry_px, rt.stop_px
            pos_delta, pos_strike, pos_expiry = rt.delta, rt.strike, rt.expiry
        else:
            # ── default OTM path ──────────────────────────────────────────────
            # Derivatives rows carry premium_spot/premium_sl → entry_px/stop_px are
            # already set from option_order_args. SPOT-source rows carry NO premium,
            # so their stop_px was 0 → the position was UNPROTECTED (no GTT, monitor
            # exit inert, sizing floored to 1 lot). D1 fix: fetch the leg LTP and derive
            # a delta-implied premium stop from the underlying ST trail (row.stop_loss).
            # Reuse the exact leg selected by option_order_args. Independently
            # resolving against grouped row.spot (zero) could select another strike.
            leg = next((l for l in row.legs if l.option_symbol == trade_symbol), None)
            if leg is None and row.legs:
                reference_spot = float(row.underlying_spot or row.spot or 0.0)
                leg = min(row.legs, key=lambda l: abs(l.strike - reference_spot))
            if leg is not None:
                pos_strike = float(leg.strike or 0.0)
                pos_expiry = str(leg.expiry or "")
                target_px = float(getattr(leg, "premium_target", 0.0) or 0.0)
                if entry_px <= 0 or stop_px <= 0:
                    # The translation is UNDERLYING → premium: it carries a SuperTrend
                    # level on the underlying's chart into a premium via delta. Two
                    # inputs therefore have to be in the underlying's domain, and on a
                    # derivatives-source row neither one is. There, `spot` holds the
                    # CONTRACT's premium (the ST ran on its own premium series, and
                    # place_cb sees the raw row before grouping zeroes it) and
                    # `stop_loss` is a premium level too. Feeding those in prices a
                    # ₹90 premium against a ₹3000 strike: the vol solve fails, delta
                    # collapses to the ±0.5 fallback, and the "stop" is an invented
                    # number that then becomes the broker's trigger.
                    #
                    # A derivatives row needs no translation — its leg already carries
                    # the premium stop. If that is missing (a legacy cached leg), there
                    # is nothing here to derive it from, and leaving stop_px at 0 lets
                    # the no-stop-no-trade guard refuse the entry rather than arm a
                    # fabricated one. `underlying_spot` matches what the board feeds
                    # `_stamp_leg_premium_stops`, so the two stay in step.
                    under_spot = float(getattr(row, "underlying_spot", 0.0) or 0.0)
                    if row.source == "derivatives":
                        state.log(uid, "order_blocked",
                                  f"{trade_symbol}: derivatives signal carries no premium "
                                  f"stop on its leg, and its levels are not in the "
                                  f"underlying's domain to derive one — auto-entry skipped")
                        return
                    if under_spot <= 0:
                        under_spot = float(row.spot or 0.0)
                    entry_px, stop_px, pos_delta = await _resolve_premium_stop(
                        client, exch=trade_exchange, symbol=trade_symbol,
                        strike=pos_strike, expiry=pos_expiry, option_type=row.option_type,
                        spot=under_spot, trail_level=float(row.stop_loss or under_spot))

        # A contract the expiry square-off would sell at its next pass is not an entry:
        # the options path already chose outside the window; this covers the futures and
        # deep-ITM vehicles, whose contract is resolved just above.
        window_days = int(getattr(cfg, "expiry_square_off_days", 1) or 0)
        if _inside_square_off_window(pos_expiry, datetime.now(_IST).date(), window_days):
            state.log(uid, "order_blocked",
                      f"{trade_symbol}: expires {str(pos_expiry)[:10]}, inside the T-{window_days} "
                      f"expiry square-off window — entry skipped (it would be sold again at once)")
            return

        # ── risk sizing ───────────────────────────────────────────────────────
        # No longer byte-identical to the pre-risk-cap behaviour, in one direction:
        # a size that breaks the budget is now refused rather than floored to one lot.
        qty = int(args["size"])
        lots = 1
        capital = None
        # A blocked result means no tradable size honours ``risk_pct``. It must abort
        # the entry rather than fall through: ``qty`` still holds the un-risk-sized
        # default from ``args``, so treating "no size" as "keep the default" would
        # place the very order the cap just refused.
        allow_min_lot = bool(getattr(cfg, "allow_min_lot_over_risk", False))

        def _blocked(sized) -> bool:
            if not getattr(sized, "blocked", False):
                return False
            state.log(uid, "order_blocked",
                      f"{trade_symbol} entry skipped — {sized.reason}. Check broker inputs and risk budget.")
            return True

        if use_futures:
            if cfg.risk_sizing and entry_px > 0 and stop_px > 0 and trade_lot > 0:
                capital = live_capital if live_capital is not None else await available_fo_capital(client)
                from app.services.shared_risk import sizing_inputs
                capital, effective_risk_pct = sizing_inputs(uid, capital, cfg.risk_pct)
                sized = sizing.size_future_position(
                    entry_price=entry_px, stop_price=stop_px, lot_size=trade_lot,
                    available_capital=capital, risk_pct=effective_risk_pct, max_lots=cfg.max_lots,
                    allow_min_lot_over_risk=allow_min_lot, underlying=row.underlying)
                if _blocked(sized):
                    return
                if sized.qty > 0:
                    qty, lots = sized.qty, sized.lots
                    state.log(uid, "info", f"futures sizing → {sized.reason}")
            else:
                qty = trade_lot or qty
        elif use_deep_itm:
            qty = trade_lot or qty
            if cfg.risk_sizing and entry_px > 0 and stop_px > 0 and trade_lot > 0:
                capital = live_capital if live_capital is not None else await available_fo_capital(client)
                from app.services.shared_risk import sizing_inputs
                capital, effective_risk_pct = sizing_inputs(uid, capital, cfg.risk_pct)
                sized = sizing.size_position(
                    entry_premium=entry_px, stop_premium=stop_px, lot_size=trade_lot,
                    available_capital=capital, risk_pct=effective_risk_pct, max_lots=cfg.max_lots,
                    allow_min_lot_over_risk=allow_min_lot, underlying=row.underlying)
                if _blocked(sized):
                    return
                if sized.qty > 0:
                    qty, lots = sized.qty, sized.lots
                    state.log(uid, "info", f"{trade_symbol} sizing → {sized.reason}")
        elif cfg.risk_sizing and entry_px > 0 and stop_px > 0 and trade_lot > 0:
            # Default OTM sizing. Now keyed off the RESOLVED premium (entry_px/stop_px)
            # rather than args, so spot-source signals (whose args carry no premium) are
            # risk-sized too instead of always defaulting to a single lot.
            capital = live_capital if live_capital is not None else await available_fo_capital(client)
            from app.services.shared_risk import sizing_inputs
            capital, effective_risk_pct = sizing_inputs(uid, capital, cfg.risk_pct)
            sized = sizing.size_position(
                entry_premium=entry_px,
                stop_premium=stop_px,
                lot_size=trade_lot,
                available_capital=capital,
                risk_pct=effective_risk_pct,
                max_lots=cfg.max_lots,
                allow_min_lot_over_risk=allow_min_lot,
                underlying=row.underlying,
            )
            if _blocked(sized):
                return
            if sized.qty > 0:
                qty, lots = sized.qty, sized.lots
                state.log(uid, "info", f"{trade_symbol} sizing → {sized.reason}")

        from app.services.shared_risk import bounded_quantity
        if not use_futures and (stop_px <= 0 or (entry_px > 0 and stop_px >= entry_px)):
            # A bought option needs a stop below its entry; otherwise it is unprotected or
            # stopped out on fill (live 22 Oct: HDFCBANK 680 PE entry 2.10, stop 2.18).
            state.log(uid, "order_blocked",
                      f"{row.underlying}: stop {stop_px:.2f} is missing or not below entry {entry_px:.2f}; not entering")
            return
        qty = bounded_quantity(uid, "supertrend", qty, entry_px, trade_lot)
        if qty <= 0:
            state.log(uid, "order_blocked", f"{trade_symbol}: no whole lot fits shared risk limits")
            return
        lots = qty // trade_lot if trade_lot > 0 else lots

        # ── option-leg liquidity gate: skip thin / wide-spread strikes ──────────
        # ON by default (max_spread_pct / min_oi; 0 = off). The same floors filter the
        # derivatives board, so the board and auto-entry agree on what is tradable.
        from app.engines.sterling_kite_engine.schemas import liquidity_thresholds
        liq_spread, liq_oi = liquidity_thresholds(cfg.max_spread_pct, cfg.min_oi)
        quote_fn = getattr(client, "get_quote", None)
        if (not use_futures) and (liq_spread is not None or liq_oi is not None) and not (
                quote_fn is None and client_mode is True):
            # (A no-money client with no quote API at all — the simulated exchange,
            # which has no order book — cannot evidence depth; every real broker
            # session can, and must.)
            try:
                qkey = f"{trade_exchange}:{trade_symbol}"
                q = await quote_fn([qkey])
                ok, why = _passes_liquidity((q or {}).get(qkey), liq_spread, liq_oi)
            except Exception as _exc:  # noqa: BLE001
                log.debug("suppressed: %s", _exc)
                ok, why = False, "liquidity_quote_unavailable"
            if not ok:
                state.log(uid, "info", f"{row.underlying} {trade_symbol} entry skipped — {why}")
                return

        # ── portfolio drawdown breaker: apply the WARNING downsize ─────────────
        # The breaker itself was updated (and a HALT refused) first in this path.
        if cfg.wire_risk_infra:
            if dd_mult < 1.0:
                lots = max(1, int(lots * dd_mult))
                qty = lots * trade_lot if trade_lot > 0 else qty
                state.log(uid, "info", f"{row.underlying}: drawdown breaker → size ×{dd_mult:.1f} ({lots} lot)")

            # correlation penalty: downsize an entry correlated with an open position
            open_assets = [op.underlying for op in positions.open_positions(uid)
                           if op.underlying and op.underlying != row.underlying]
            cmult = state.correlation_penalty(uid, row.underlying, open_assets)
            if cmult < 1.0:
                lots = max(1, int(lots * cmult))
                qty = lots * trade_lot if trade_lot > 0 else qty
                state.log(uid, "info",
                          f"{row.underlying}: correlation ×{cmult:.1f} vs open {open_assets} ({lots} lot)")

        # Apply the same initial lot ceiling used by canonical admission before
        # presenting an executable size. This only reduces an automatic order;
        # the canonical service independently validates broker lot metadata.
        if getattr(client, "_is_paper", None) is False:
            from app.core.live_minimum import configured_envelope
            envelope = configured_envelope()
            if envelope.max_lots is not None and trade_lot > 0:
                ceiling = envelope.max_lots * trade_lot
                if qty > ceiling:
                    qty, lots = ceiling, envelope.max_lots
                    state.log(uid, "info", f"{trade_symbol}: initial live cap → {lots} lot(s)")

        # ── live safety (Kite INR controls) ───────────────────────────────────
        trade_side = "BUY" if (not use_futures or signal_dir == "long") else "SELL"
        # ── no stop, no trade ─────────────────────────────────────────────────
        # An unresolved premium (strike has not traded yet today, quote rate-limited,
        # `_resolve_premium_stop` swallowed an error) leaves stop_px at 0. Everything
        # downstream then degrades silently: place_stop refuses a trigger of 0 so no GTT
        # is armed, positions.should_exit(0, ltp) is False on every tick so the monitor
        # is inert, and _retranslated_stop cannot re-derive a level from an entry premium
        # of 0 — so the stop stays 0 for the life of the position. The result is a real,
        # automatic, unattended BUY with no exit of any kind until the expiry square-off.
        # AUTO-EXEC IS UNATTENDED: a position we cannot protect must not be opened at all.
        # (The manual path deliberately does the opposite — the user asked for the fill,
        # and gets an explicit "UNPROTECTED" warning instead of a refusal.)
        from math import isfinite
        inputs_valid = all(isfinite(float(v)) and float(v) > 0
                           for v in (entry_px, stop_px, trade_lot, qty))
        stop_valid = stop_px < entry_px if trade_side == "BUY" else stop_px > entry_px
        if not inputs_valid or not stop_valid or qty % trade_lot != 0:
            state.log(uid, "order_blocked",
                      f"{row.underlying} {trade_symbol}: invalid execution inputs "
                      f"(price, protective stop or lot quantity) — auto-entry skipped")
            return

        idem = live_safety.make_idempotency_key(uid, trade_symbol, trade_side, qty, row.timestamp_ms)
        decision = live_safety.assert_safe_to_trade(
            positions=[], idempotency_key=idem, check_daily_loss=False)
        if not decision.allowed and decision.code != "duplicate_order":
            state.log(uid, "order_blocked", f"{row.underlying} {trade_symbol} blocked: {decision.reason}")
            return
        if live_safety.check_idempotency(idem):
            return  # this signal already executed

        # ── place order ───────────────────────────────────────────────────────
        live_evidence = None
        if _live_like(client):
            try:
                from app.services.kite_engine.execution_evidence import entry_evidence
                live_evidence = await entry_evidence(client, trade_symbol, trade_exchange, qty)
                if live_evidence.lot_size != trade_lot:
                    raise ValueError("contract_lot_changed")
                entry_px = live_evidence.last_price
                stop_valid = (stop_px > entry_px if pos_direction == "short" else 0 < stop_px < entry_px)
                if not stop_valid:
                    raise ValueError("live_stop_invalid")
            except Exception as exc:
                state.log(uid, "order_blocked", f"{trade_symbol}: live execution evidence unavailable: {exc}")
                return
        if use_futures:
            try:
                from math import isfinite
                margin_rows = await client.order_margins([{
                    "exchange": trade_exchange, "tradingsymbol": trade_symbol,
                    "transaction_type": "BUY" if pos_direction == "long" else "SELL",
                    "variety": "regular", "product": "NRML",
                    "order_type": "LIMIT" if live_evidence else "MARKET",
                    "quantity": qty, "price": (live_evidence.sell_limit if pos_direction == "short"
                        else live_evidence.buy_limit) if live_evidence else 0, "trigger_price": 0,
                }])
                required_margin = float(margin_rows[0]["total"])
                available = await available_fo_capital(client)
                margin_ok = isfinite(required_margin) and required_margin > 0 and required_margin <= available
            except Exception:
                margin_ok = False
            if not margin_ok:
                state.log(uid, "order_blocked", f"{trade_symbol}: broker_margin_unavailable_or_insufficient")
                return
        else:
            # Fixed-lot sizing still requires actual funding. Unknown capital must
            # never become an implicit permission to buy one lot.
            available = await available_fo_capital(client)
            limit_buffer = 1.003  # highest price used by the stock-option order below
            if not isfinite(available) or available <= 0 or entry_px * qty * limit_buffer > available:
                state.log(uid, "order_blocked", f"{trade_symbol}: broker_capital_unavailable_or_insufficient")
                return
        if live_evidence:
            risk_price = live_evidence.sell_limit if pos_direction == "short" else live_evidence.buy_limit
            # Reapply the effective shared allocation and INR risk cap to the
            # executable limit, not raw broker buying power or the signal LTP.
            try:
                from app.services.shared_risk import sizing_inputs
                risk_capital, risk_pct = sizing_inputs(uid, available, cfg.risk_pct)
                refusal = sizing.fill_envelope_refusal(
                    risk_price, stop_px, qty, risk_capital, risk_pct, direction=pos_direction)
            except Exception:
                refusal = "risk_budget_unavailable"
            if refusal:
                state.log(uid, "order_blocked", f"{trade_symbol}: live fill envelope {refusal}")
                return
        session_reason = entry_data_block_reason(row, exchange=trade_exchange, buffer_minutes=blk,
                                                 scan_started_at=pass_started_at)
        if session_reason:
            state.log(uid, "order_blocked", f"{trade_symbol}: {session_reason}")
            return
        # Before anything is sent: record what this entry looked like against
        # the observed book (spread, depth, reference price). The record sits
        # beside the real fill so the intended and the achieved price can be
        # compared. Recording cannot place an order and cannot cancel this
        # decision: the recorder refuses any client exposing an order method,
        # and a failure to record is logged rather than raised.
        from app.core.execution_vehicle import ExecutionVehicle
        from app.services.kite_engine import shadow_origination

        await shadow_origination.record_entry_intent(
            client=client,
            lane_key=f"supertrend:{'directional' if cfg.directional_mode else 'swing'}",
            symbol=trade_symbol, exchange=trade_exchange, quantity=qty,
            vehicle=(ExecutionVehicle.FUTURES if use_futures else
                     ExecutionVehicle.DEEP_ITM_OPTIONS if use_deep_itm else
                     ExecutionVehicle.OPTIONS_LONG),
            reference_price=entry_px,
            broker_margin=(required_margin if use_futures else None),
            margin_available=available,
            protection_feasible=(stop_px > 0),
            notes=f"{row.underlying} {signal_dir} via {vehicle_label}",
        )

        # The canonical execution service is the only path to an exposure
        # increase. It reserves the durable intent, claims it, re-asks the safety
        # authority with nothing between that answer and the send, acknowledges
        # the broker order id and records an uncertain submission — so nothing
        # here reserves or journals, and nothing here calls the broker.
        try:
            import hashlib, json
            from app.services.exchanges.kite import accounts
            acct = str(getattr(client, "_account_id", "") or "")
            if not acct:
                raise ValueError("execution_account_identity_missing")
            if _live_like(client):
                if not accounts.client_is_current(client, user_id=uid):
                    raise ValueError("account_changed_before_submission")
            held = positions.get(uid, trade_symbol)
            if held and held.status in (positions.PENDING, positions.OPEN):
                raise ValueError("scale_in_blocked")
            generation = hashlib.sha256(
                json.dumps(cfg.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()[:16]
            entry_proof = canonical_entry.EntryEvidence(
                available_capital=available,
                capital_required=(required_margin if use_futures else entry_px * qty * limit_buffer),
                generation_id=generation,
                signal_id=f"{row.source}:{row.timestamp_ms}:{row.direction}")
            from app.core.mode_execution import freeze_policy, carry_entry_refusal
            mode_policy = freeze_policy('supertrend', cfg.horizon_mode, datetime.now(_IST), exchange=trade_exchange)
            mode_policy.update(signal_timeframe_minutes=timeframe_minutes(cfg.horizon_mode, cfg.signal_timeframe_minutes),
                               time_stop_bars=int(getattr(cfg, 'time_stop_bars', 0) or 0))
            refusal = carry_entry_refusal(mode_policy, expiry=pos_expiry, now=datetime.now(_IST), stop_mode=cfg.stop_mode)
            if refusal:
                raise ValueError(refusal)
            entry_payload = dict(symbol=trade_symbol, exchange=trade_exchange, quantity=qty,
                lot_size=trade_lot, entry_premium=entry_px, stop_premium=stop_px,
                direction=pos_direction, signal_direction=signal_dir, vehicle=vehicle_label,
                underlying=row.underlying, token=trade_token, guard_key=guard_key,
                entry_spot=pos_entry_spot, entry_delta=pos_delta, strike=pos_strike,
                expiry=pos_expiry, target_premium=target_px, exit_mode=cfg.exit_mode,
                stop_mode=cfg.stop_mode,
                # The stop the entry was risk-sized against. A LIVE position is built
                # from this payload by register_pending, and without it nothing could
                # tell a stop that was never moved (SL) from one that has trailed (TSL).
                initial_stop_premium=stop_px, horizon_mode=cfg.horizon_mode, mode_policy=mode_policy)
        except Exception as exc:
            state.log(uid, "order_blocked", f"{trade_symbol}: canonical entry preparation failed: {exc}")
            return
        try:
            if use_futures:
                side = "buy" if signal_dir == "long" else "sell"
                fut_limit = (live_evidence.sell_limit if pos_direction == "short"
                             else live_evidence.buy_limit) if live_evidence else None
                result = await canonical_entry.submit_entry(
                    client=client, uid=uid, account_id=acct, symbol=trade_symbol,
                    exchange=trade_exchange, side=side, quantity=qty, evidence=entry_proof,
                    order_type="limit_order" if fut_limit else "market_order",
                    limit_price=fut_limit, payload=entry_payload, tag=idem)
            else:
                # `stop_px` — not args["stop_loss"] — is the authoritative premium stop:
                # it is what the protective GTT and the tick monitor below use, and for
                # a spot/navigator row it is the only one resolved into the premium
                # domain at all.
                is_stock = str(row.underlying).upper() not in {"NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX", "BANKEX", "MIDCPNIFTY"}
                if is_stock and entry_px > 0:
                    # Same 30bp envelope as the live limit (execution_evidence), on
                    # the 0.05 tick: an off-tick limit is rejected by the exchange.
                    limit_px = floor_to_tick(entry_px * 1.003)
                    order_type = "limit_order"
                else:
                    limit_px = None
                    order_type = "market_order"
                if live_evidence:
                    limit_px, order_type = live_evidence.buy_limit, "limit_order"
                result = await canonical_entry.submit_entry(
                    client=client, uid=uid, account_id=acct, symbol=trade_symbol,
                    exchange=trade_exchange, side="BUY", quantity=qty, evidence=entry_proof,
                    order_type=order_type, limit_price=limit_px,
                    stop_loss=(stop_px if stop_px > 0 else None),
                    payload=entry_payload, tag=idem)
        except Exception as exc:  # noqa: BLE001
            # The canonical service converts a broker failure into a journalled
            # status; an exception escaping it is the service itself failing.
            state.log(uid, "order_failed", f"{row.underlying} {trade_symbol}: {exc}")
            return
        if not result.success:
            if result.status == "UNKNOWN":
                # An entry whose outcome we cannot read may be a live position with no
                # stop. Say so on the phone, not only in the activity log.
                _lifecycle_alerts.emit(
                    uid, dedupe_key=f"supertrend:entry-unknown:{idem}",
                    event_type="ENTRY OUTCOME UNKNOWN", title=trade_symbol, severity="CRITICAL",
                    detail=_lifecycle_alerts.build_detail(
                        qty=qty, reason="Entry order sent but the broker's answer was lost; "
                                        "check Zerodha before any retry"))
            state.log(uid, "order_blocked" if result.status != "UNKNOWN" else "order_failed",
                      f"{trade_symbol}: canonical execution {result.status}: {result.error}")
            return
        oid = result.order_id
        if not oid:
            return
        live_safety.record_idempotency(idem, oid)
        _journal.st_submitted(uid, row, oid, entry_payload, acct, lots, entry_proof.signal_id)

        if _live_like(client):
            # An HTTP order id proves submission, not fill. Project a zero-qty
            # pending position from the canonical journal and let broker
            # postbacks/recovery advance cumulative fills and arm protection for
            # the quantity actually held. Arming `qty` here creates a stop
            # against inventory that may be unfilled or only partially filled.
            from app.services.kite_engine.execution_lifecycle import register_pending
            intent = order_journal.find(
                uid=uid,
                account_id=acct,
                order_id=oid,
            )
            if intent is None:
                state.log(
                    uid,
                    "order_failed",
                    f"{trade_symbol}: canonical ACK #{oid} has no attributable durable intent; "
                    "reconciliation required",
                )
                return
            try:
                register_pending(intent, oid)
            except Exception as exc:                               # noqa: BLE001
                state.log(
                    uid,
                    "order_failed",
                    f"{trade_symbol}: pending-fill projection failed ({exc}); "
                    "broker reconciliation required",
                )
                return
            state.log(
                uid,
                "order_placed",
                f"{trade_side} {qty} ({lots} lot) {trade_symbol} submitted (#{oid}); "
                "awaiting broker-confirmed fill before protection",
            )
            return

        from app.services.canonical_fill_reconciliation import (
            mark_projected as mark_fill_projected,
            resolve_entry_fill,
        )
        paper_resolution = await resolve_entry_fill(
            uid=uid,
            client=client,
            order_id=oid,
            expected_quantity=qty,
            reference_price=entry_px,
        )
        if (
            not paper_resolution.has_fill
            or paper_resolution.filled_quantity != qty
            or paper_resolution.reconciliation_required
        ):
            state.log(
                uid,
                "order_failed",
                f"{trade_symbol}: paper fill reconciliation failed; "
                "position was not armed",
            )
            return

        state.mark_auto_open(uid, guard_key)  # paper: synchronous simulated fill

        # Paper execution fills synchronously, so it may be armed immediately.
        armed = await protection.arm_position(
            client, uid, symbol=trade_symbol, exchange=trade_exchange,
            token=trade_token, qty=qty, lot_size=trade_lot,
            entry_premium=entry_px, stop_premium=stop_px, order_id=oid,
            stop_mode=cfg.stop_mode, direction=pos_direction,
            signal_direction=signal_dir, vehicle=vehicle_label,
            underlying=row.underlying, exit_mode=cfg.exit_mode, guard_key=guard_key,
            entry_spot=pos_entry_spot, entry_delta=pos_delta,
            strike=pos_strike, expiry=pos_expiry,
            target_premium=target_px, horizon_mode=cfg.horizon_mode, mode_policy=mode_policy)

        veh_note = f"{vehicle_label} " if cfg.directional_mode else ""
        dir_note = f" [{pos_direction}]" if cfg.directional_mode else ""
        state.log(uid, "order_placed",
                  f"{trade_side} {qty} ({lots} lot) {trade_symbol} @ market (#{oid}) "
                  f"[{veh_note}{armed.describe()}]{dir_note}")
        if paper_resolution.projection_version:
            mark_fill_projected(paper_resolution)
        if not armed.protected:
            state.log(uid, "order_failed",
                      f"⚠ {trade_symbol} is OPEN and UNPROTECTED — {armed.describe()}. "
                      f"Set a stop in Zerodha now.")
    async def _serialized(row, item):
        async with _entry_locks.setdefault(uid, asyncio.Lock()):
            with _journal.st_scope(uid, row):   # trade journal: refusals logged while deciding this row are its skips
                with entry_decisions.scope(uid, row):   # board: one "why (not) traded" per signal
                    await _cb(row, item)
    return _serialized


def _without_expiring_legs(row, cfg):
    """``row`` restricted to the legs ``_square_off_expiring`` would not sell at once.

    ``expiry_square_off_days`` market-exits an option position as soon as its contract is
    within that many days of expiry. Entering a contract that is already inside the window
    buys what the next maintenance pass sells, a round trip that costs the spread and the
    charges and holds nothing. On the eve of a weekly expiry the scanner lists the weekly
    leg first, so the entry took it; the nearest leg among the others is traded instead.
    A row left with no leg is refused by the caller. Disabled (``0``) leaves the row alone.
    """
    days = int(getattr(cfg, "expiry_square_off_days", 1) or 0)
    if days <= 0 or not getattr(row, "legs", None):
        return row
    today = datetime.now(_IST).date()
    keep = [leg for leg in row.legs
            if not _inside_square_off_window(str(getattr(leg, "expiry", "") or ""), today, days)]
    return row if len(keep) == len(row.legs) else row.model_copy(update={"legs": keep})


def annotate_algo_picks(rows, cfg) -> list:
    """Copies of ``rows`` with each leg's ``algo_pick`` set, mirroring ``_make_place_cb``.

    The board lists candidate contracts; automatic entry buys at most one per
    underlying signal (or each firing contract on the premium-chart scan), and a
    directional vehicle may buy something not on the board at all. Without this the
    entry, stop and trail a trader reads can belong to a contract the algo would
    never send (go-live QA 1 Nov 2026, H2). This only DESCRIBES the selection: it
    calls the same helpers ``_cb`` uses (``_without_expiring_legs`` +
    ``option_order_args``) and changes nothing about it.

    View-only rows (another mode's preview) and replay rows are left unannotated.
    Never mutates the scanner's rows.
    """
    use_futures = bool(cfg.directional_mode and cfg.vehicle == "futures"
                       and "futures" in cfg.enabled_vehicles)
    use_deep_itm = bool(cfg.directional_mode and cfg.vehicle == "deep_itm_options"
                        and "deep_itm_options" in cfg.enabled_vehicles)
    window = int(getattr(cfg, "expiry_square_off_days", 1) or 0)
    out = []
    for row in rows:
        if (getattr(row, "view_only", False) or getattr(row, "is_replay", False)
                or not getattr(row, "legs", None)):
            out.append(row)
            continue
        row = row.model_copy(deep=True)
        note = None
        if use_futures or use_deep_itm:
            for leg in row.legs:
                leg.algo_pick = False
            if use_futures:
                note = "Automatic entry trades the index future for this signal, not these options."
            else:
                target = (f"the strike nearest delta {float(cfg.target_delta):.2f}" if cfg.target_delta
                          else f"the {cfg.itm_depth or 'ITM10'} strike")
                note = (f"Automatic entry buys a deep-ITM contract ({target}), "
                        f"not these strikes.")
        elif row.source == "derivatives":
            # Each contract is its own premium-chart signal: auto-entry may buy any of
            # them, except one the expiry square-off would sell straight back.
            today = datetime.now(_IST).date()
            skipped = 0
            for leg in row.legs:
                inside = _inside_square_off_window(str(leg.expiry or ""), today, window)
                leg.algo_pick = not inside
                skipped += int(inside)
            if skipped:
                note = (f"Contracts inside the T-{window} expiry square-off window are "
                        f"not bought automatically.")
        else:
            tradable = _without_expiring_legs(row, cfg)
            args = option_order_args(tradable) if tradable.legs else None
            pick = args["option_symbol"] if args else None
            for leg in row.legs:
                leg.algo_pick = bool(pick) and leg.option_symbol == pick
            if pick is None:
                note = (f"Every contract is inside the T-{window} expiry square-off window; "
                        f"automatic entry skips this signal.")
            elif len(row.legs) > 1:
                note = (f"Automatic entry buys {pick} (the listed strike nearest spot). "
                        f"The other strikes are shown for a manual choice only.")
        row.algo_pick_note = note
        out.append(row)
    return out


def _inside_square_off_window(expiry: str, today, within_days: int) -> bool:
    """A contract that is still listed but within ``within_days`` of expiring.

    Unlike :func:`_is_expiring`, an expiry already in the past is NOT inside the window:
    no such contract is tradable, so the broker (and the live contract-evidence check)
    refuses it on its own and this gate has nothing to add.
    """
    if within_days <= 0 or not expiry:
        return False
    try:
        d = datetime.strptime(str(expiry)[:10], "%Y-%m-%d").date()
    except Exception:  # noqa: BLE001 - an unreadable expiry is not "inside the window"
        return False
    return 0 <= (d - today).days <= within_days


def _is_expiring(expiry: str, today, within_days: int = 1) -> bool:
    """True if an option ``expiry`` ("YYYY-MM-DD…") is within ``within_days`` calendar
    days of ``today`` (or already past). ``within_days <= 0`` disables (always False);
    an empty/unparseable expiry is treated as not-expiring (futures carry none)."""
    if within_days <= 0 or not expiry:
        return False
    try:
        d = datetime.strptime(str(expiry)[:10], "%Y-%m-%d").date()
    except Exception:  # noqa: BLE001
        return False
    return (d - today).days <= within_days


def _persist_reconciliation_or_halt(uid: str, *, detail: str, symbol: str = "") -> bool:
    """Persist broker-derived live state or halt every new entry.

    Reconciliation runs *after* the broker may already have changed quantity,
    order identity or position status. If that projection cannot be written
    durably, continuing to open fresh exposure would make a process restart lose
    ownership/protection truth. The current process must still be allowed to
    reduce risk and repair protection, so this helper never raises.
    """
    try:
        positions.persist_strict(uid)
        return True
    except Exception as exc:  # noqa: BLE001
        reason = (
            f"SuperTrend durable reconciliation failed"
            + (f" for {symbol}" if symbol else "")
            + f": {detail}: {type(exc).__name__}: {exc}"
        )
        state.log(uid, "order_failed", reason)
        try:
            live_safety.set_kill_switch(True, reason)
        except Exception as halt_exc:  # noqa: BLE001
            log.error("failed to persist reconciliation halt for %s: %s", uid, halt_exc)
        try:
            _lifecycle_alerts.emit(
                uid,
                dedupe_key=f"supertrend:durability:{symbol or 'account'}:{detail}",
                event_type="RECOVERY REQUIRED",
                title=symbol or "SuperTrend",
                detail=_lifecycle_alerts.build_detail(reason=reason),
                severity="CRITICAL",
            )
        except Exception:  # noqa: BLE001 - alerting cannot alter risk handling
            pass
        return False


#: A live market order fills in seconds. Past this, a position still PENDING means the
#: postback was lost, not that the order is slow.
_PENDING_GRACE_MS = 90_000

#: A live LIMIT entry still resting this long after it was placed is cancelled. The
#: entry limit is LTP + 0.3% floored to the tick, which on a cheap option equals LTP,
#: so it can rest all day; a fill hours later is not the signal that was taken.
_ENTRY_UNFILLED_CANCEL_MS = 5 * 60_000
_ORDER_RESTING = {"OPEN", "TRIGGER PENDING", "OPEN PENDING", "MODIFY PENDING",
                  "MODIFY VALIDATION PENDING", "VALIDATION PENDING", "PUT ORDER REQ RECEIVED"}


async def _cancel_unfilled_entry(client, uid: str, p, order_id: str) -> Optional[dict]:
    """Cancel a resting entry and return its broker-final state, or None if unresolved.

    Cancellation ACK alone is not the outcome: the order may fill (fully or partly)
    before the cancel lands, so the final cumulative fill is read back from history
    and fed through ``on_order_update`` by the caller, exactly as the exit path does.
    """
    from app.services.snapback_family_mode import INTENT_CANCEL, canonical_broker_capability

    try:
        with canonical_broker_capability(
            f"cancel-unfilled-entry:{p.account_id}:{p.symbol}:{order_id}", intent=INTENT_CANCEL,
        ):
            await client.cancel_order(order_id)
    except Exception as exc:  # noqa: BLE001 - it may have filled first; history decides
        log.info("unfilled entry cancel for %s/%s not acknowledged: %s", uid, p.symbol, exc)
    try:
        hist = await client.get_order_history(order_id)
    except Exception:  # noqa: BLE001
        return None
    last = (hist or [])[-1] if hist else None
    if (not isinstance(last, dict)
            or str(last.get("order_id") or order_id) != str(order_id)
            or str(last.get("status") or "").upper() not in {"COMPLETE", "CANCELLED", "REJECTED"}):
        return None
    return {**last, "tradingsymbol": last.get("tradingsymbol") or p.symbol, "order_id": order_id}


async def _reconcile_pending_positions(client, uid: str) -> None:
    """Resolve positions still PENDING long after their entry order went in.

    Fill confirmation arrives on the WS order postback. When that message is missed — a
    dropped socket, a server restart, a postback that landed while we were down — the
    position stays PENDING forever, and PENDING is invisible to everything that guards
    it: ``on_tick`` returns early, the trail updater skips it, and so do the time stop
    and the expiry square-off. The broker GTT is then the only protection, and under
    ``stop_mode="monitor"`` there is none at all.

    So stop waiting for the message and ask the order book. The reply is fed through the
    same ``on_order_update`` the postback would have hit, so fill / rejection / partial
    all take their normal path, including cancelling a GTT armed against an entry that
    never filled.
    """
    if _live_like(client):
        from app.services.kite_engine.execution_lifecycle import recover
        try:
            await recover(client, uid)
        except Exception as exc:
            state.log(uid, "order_failed", f"Durable entry recovery failed: {type(exc).__name__}")
    now_ms = int(datetime.now(_IST).timestamp() * 1000)
    for p in positions.open_positions(uid):
        exit_id = p.exit_order_id
        order_id = exit_id if exit_id and exit_id not in {"submitting", "unknown"} else p.order_id
        if exit_id in {"submitting", "unknown"}:
            # A tag is necessary but not sufficient proof. The exact broker order
            # must reproduce the immutable exit request we persisted before send.
            # Legacy rows without requested quantity remain operator-reconciled:
            # current p.qty may have changed after a partial/manual exit.
            requested_qty = int(getattr(p, "exit_requested_qty", 0) or 0)
            wanted_product = str(getattr(p, "product", "") or "").strip().upper()
            if not p.exit_tag or requested_qty <= 0 or not wanted_product:
                continue
            try:
                book = await client.get_orders()
                matches = []
                for order in book or []:
                    if not isinstance(order, dict):
                        continue
                    try:
                        order_qty = int(float(order.get("quantity") or 0))
                    except (TypeError, ValueError):
                        continue
                    if (
                        str(order.get("tag") or "") == p.exit_tag
                        and str(order.get("tradingsymbol") or "").strip().upper()
                            == str(p.symbol or "").strip().upper()
                        and str(order.get("exchange") or "").strip().upper()
                            == str(p.exchange or "").strip().upper()
                        and str(order.get("product") or "").strip().upper() == wanted_product
                        and str(order.get("transaction_type") or "").strip().upper()
                            == ("SELL" if p.direction == "long" else "BUY")
                        and order_qty == requested_qty
                        and order.get("order_id")
                    ):
                        matches.append(order)
            except Exception:
                continue
            if len(matches) != 1:
                continue  # absence/ambiguity does not authorize a retry
            p.exit_order_id = str(matches[0]["order_id"])
            _persist_reconciliation_or_halt(
                uid,
                detail="recovered_exit_order_identity",
                symbol=p.symbol,
            )
            await monitor.on_order_update(uid, matches[0], client=client)
            continue
        if not exit_id and (p.status != positions.PENDING and not p.entry_pending or not order_id):
            continue
        if not exit_id and now_ms - int(p.opened_ms or 0) < _PENDING_GRACE_MS:
            continue
        try:
            hist = await client.get_order_history(order_id)
        except Exception as exc:  # noqa: BLE001
            log.debug("kite pending reconcile failed for %s/%s: %s", uid, p.symbol, exc)
            continue
        last = (hist or [])[-1] if hist else None
        if not isinstance(last, dict) or not str(last.get("status") or "").strip():
            continue
        # The order book omits the symbol on some venues; on_order_update matches on it.
        last = {**last, "tradingsymbol": last.get("tradingsymbol") or p.symbol,
                "order_id": last.get("order_id") or order_id}
        if exit_id and exit_id not in {"submitting", "unknown"}:
            # An exit that is still resting unfilled (Kite turns an option MARKET
            # order into a protected limit) leaves the position naked: cancel it,
            # read the final fill and re-arm the stop.
            if await monitor.resolve_resting_exit(client, uid, p, order=last):
                continue
        elif (_live_like(client)
              and str(last.get("status") or "").upper() in _ORDER_RESTING
              and now_ms - int(p.opened_ms or 0) >= _ENTRY_UNFILLED_CANCEL_MS):
            age_s = (now_ms - int(p.opened_ms or 0)) // 1000
            final = await _cancel_unfilled_entry(client, uid, p, order_id)
            if final is None:
                state.log(uid, "order_failed",
                          f"⚠ {p.symbol}: entry #{order_id} rested unfilled {age_s}s; cancel sent "
                          "but the final state is not confirmed yet — will re-check")
                continue
            state.log(uid, "info",
                      f"{p.symbol}: entry #{order_id} rested unfilled {age_s}s and was cancelled "
                      f"({str(final.get('status')).lower()}, filled {final.get('filled_quantity') or 0})")
            await monitor.on_order_update(uid, final, client=client)
            continue
        state.log(uid, "info",
                  f"{p.symbol}: fill postback never arrived — reconciling from the order "
                  f"book ({str(last.get('status')).lower()})")
        await monitor.on_order_update(uid, last, client=client)


def _broker_net_row(raw: dict, symbol: str) -> Optional[dict]:
    """The broker's net-positions row for ``symbol``, or None if absent.

    Kite keeps a squared-off position in ``net`` with ``quantity: 0`` for the rest of
    the day, so "row present, quantity 0" is the signal that it CLOSED — distinct
    from "row absent", which means it was never opened today (a carry-over, or a
    symbol we are simply wrong about).
    """
    for row in ((raw or {}).get("net") or []):
        if not isinstance(row, dict):
            continue
        if str(row.get("tradingsymbol", "")).strip().upper() == symbol.strip().upper():
            return row
    return None


async def _reconcile_closed_positions(client, uid: str) -> None:
    """Close registry positions the broker no longer holds.

    The mirror of ``_reconcile_pending_positions``, at the other end of the trade. An
    exit that fills at Zerodha — a GTT firing, a square-off in the Kite app, or the
    exit the monitor deliberately stood down for when it could not confirm a GTT
    cancel — reaches us only as an order postback. Miss that message and the registry
    believes we still hold a position that is gone, which is worse than cosmetic:

      * the board shows an open trade that does not exist;
      * the auto-open guard stays held, so that slot can never re-enter;
      * and every exit path still sees a live position — the expiry square-off, the
        time stop and the tick monitor will each place a SELL for something the
        account no longer owns, which is a NAKED SHORT.

    So ask the broker instead of waiting. This function only ever repairs bookkeeping;
    it never places an order. A quantity that shrank (a partial exit outside the
    engine) is corrected in place rather than closed, so what protection remains is
    sized to what is actually held.
    """
    open_now = [p for p in positions.open_positions(uid) if p.status == positions.OPEN]
    if not open_now:
        return
    try:
        raw = await client.get_positions_raw()
    except Exception as exc:  # noqa: BLE001
        log.debug("kite closed-position reconcile skipped for %s: %s", uid, exc)
        return
    if not isinstance(raw, dict) or not isinstance(raw.get("net"), list):
        return  # a malformed reply is not evidence that anything closed

    for p in open_now:
        if _live_like(client):
            if not p.account_id or p.account_id != str(getattr(client, "_account_id", "")):
                continue
            matches = [r for r in raw["net"] if isinstance(r, dict)
                       and r.get("tradingsymbol") == p.symbol and r.get("exchange") == p.exchange
                       and r.get("product") == p.product]
            row = matches[0] if len(matches) == 1 else None
        else:
            row = _broker_net_row(raw, p.symbol)
        if row is None:
            continue  # never opened today at the broker — not evidence of a close
        try:
            from math import isfinite
            raw_quantity = float(row["quantity"])
            if not isfinite(raw_quantity) or not raw_quantity.is_integer():
                continue
            held_qty = int(raw_quantity)
        except (KeyError, TypeError, ValueError):
            continue

        if getattr(client, "_is_paper", True) is False and p.vehicle != "futures":
            from app.services import snapback_reconciliation as recon

            attributed = recon.attributable_long_quantity(
                uid,
                p.account_id,
                exchange=p.exchange,
                product=str(p.product or "").upper(),
                symbol=p.symbol,
                current_quantity=int(p.qty),
                broker_quantity=held_qty,
            )
            if attributed is None:
                state.log(
                    uid,
                    "order_failed",
                    f"{p.symbol}: broker quantity is shared/ambiguous across Sterling "
                    "strategies; registry left unchanged for reconciliation",
                )
                continue
            held_qty = int(attributed)

        if held_qty == 0:
            # The broker's average sell price for the day is the honest exit price.
            # Without it we still close the position — the bookkeeping error is the
            # dangerous part — but we do NOT invent a realized PnL, because a wrong
            # number here feeds the daily-loss breaker.
            exit_px = 0.0
            try:
                exit_px = float(row.get("sell_price") or 0.0) if p.direction == "long" \
                    else float(row.get("buy_price") or 0.0)
            except (TypeError, ValueError):
                exit_px = 0.0
            if p.gtt_id:
                # Whatever did the selling, our trigger is now resting over nothing.
                from app.services.snapback_family_mode import (
                    INTENT_CANCEL,
                    canonical_broker_capability,
                )
                with canonical_broker_capability(
                    f"reconcile-flat-protection:{getattr(p, 'account_id', '') or 'paper'}:{p.symbol}:{p.gtt_id}",
                    intent=INTENT_CANCEL,
                ):
                    outcome = await protective_stop.cancel_stop_result(client, p.gtt_id)
                state.log(uid, "info",
                          f"{p.symbol}: protective GTT #{p.gtt_id} {outcome} (position "
                          f"already closed at the broker)")
                positions.update_stop(uid, p.symbol, p.stop_premium, gtt_id=0)
            positions.close(
                uid, p.symbol,
                reason=(f"reconciled closed at broker @ ₹{exit_px:.2f}" if exit_px
                        else "reconciled closed at broker (exit price unknown)"),
                exit_price=exit_px)
            p.pnl_reconciliation_required = True
            persisted = _persist_reconciliation_or_halt(
                uid,
                detail="broker_flat_close_projection",
                symbol=p.symbol,
            )
            if persisted and p.guard_key:
                state.clear_auto_open(uid, p.guard_key)
            if p.token:
                try:
                    from app.services.exchanges.kite import ticker_manager
                    await ticker_manager.release(
                        uid, [p.token],
                        owner=ticker_manager.protection_owner(p.symbol),
                    )
                except Exception as exc:  # noqa: BLE001
                    log.debug("suppressed: %s", exc)
            state.log(uid, "order_placed",
                      f"{p.symbol}: exit postback never arrived — the broker holds none, "
                      f"so the position is reconciled CLOSED"
                      + (f" @ ₹{exit_px:.2f}" if exit_px else
                         " (no exit price available, realized PnL not recorded)"))
        elif held_qty < p.qty:
            # Partially exited elsewhere. Shrink to what is held so the trail, the GTT
            # and any later exit are sized to the real position instead of overselling.
            # The broker net row does NOT prove the prices/fills that realized the
            # missing quantity, so daily realized PnL is unknown and new entries must
            # remain blocked until that cash outcome is reconciled.
            was = p.qty
            positions.mark_filled(uid, p.symbol, p.fill_price, filled_qty=held_qty)
            p.pnl_reconciliation_required = True
            _persist_reconciliation_or_halt(
                uid,
                detail="broker_partial_quantity_projection",
                symbol=p.symbol,
            )
            # Risk reduction continues even when durability is unavailable: the
            # broker stop must still be shrunk to the quantity actually held.
            await monitor._resize_broker_stop(client, uid, p, was)
            state.log(uid, "order_failed",
                      f"{p.symbol}: broker holds {held_qty} of {was} — position resized "
                      "to match; realized PnL reconciliation required")


async def _square_off_expiring(client, uid: str) -> None:
    """Market-exit auto-exec option positions inside the configured expiry window.

    Without this, a held weekly can settle at/after expiry with no managed exit (the
    ST signal exit + premium stop both assume a live, tradable contract). Runs only
    during market hours (an exit order off-hours is pointless) and reuses the tick
    monitor's exit path (correct side, GTT cancel, guard release, unsubscribe)."""
    cfg = state.get_effective_config(uid)
    days = int(getattr(cfg, "expiry_square_off_days", 1) or 0)
    if days <= 0 or not is_management_session():
        return
    today = datetime.now(_IST).date()
    for p in positions.open_positions(uid):
        if p.status != positions.OPEN or not _is_expiring(p.expiry, today, days):
            continue
        try:
            key = f"{p.exchange}:{p.symbol}"
            q = await client.get_ltp([key])
            ltp = float((q or {}).get(key, {}).get("last_price") or p.stop_premium)
        except Exception:  # noqa: BLE001
            ltp = p.stop_premium
        # NOT a price-stop exit: no broker GTT will ever square off a position for
        # expiry, so this must place its own SELL even when the GTT cancel could not be
        # confirmed. On a physically-settled stock option, skipping it means taking
        # delivery — lakhs per lot.
        await monitor._exit_position(
            client, uid, p, ltp, price_stop_exit=False, forced=True,
            reason=f"expiry square-off (T-{days}, exp {str(p.expiry)[:10]})")


#: Closes of the 1H bars in one NSE session, as (hour, minute) IST: the 09:15 bar closes
#: at 10:15 ... the 14:15 bar at 15:15, and the short last bar (15:15) at 15:30.
_SESSION_BAR_CLOSES = ((10, 15), (11, 15), (12, 15), (13, 15), (14, 15), (15, 15), (15, 30))


def session_bars_held(opened_ms: int, now_ms: int) -> int:
    """How many 1H SESSION bars have closed since ``opened_ms``.

    ``time_stop_bars`` is a count of the strategy's own bars (its documented 48 is
    "about eight trading days"). Dividing wall-clock time by an hour instead counted
    the 17 closed hours of every night and weekend, so 48 "bars" squared a position
    off after two calendar days -- a quarter of the hold the setting names.
    """
    if now_ms <= opened_ms:
        return 0
    start = datetime.fromtimestamp(opened_ms / 1000, _IST)
    end = datetime.fromtimestamp(now_ms / 1000, _IST)
    count = 0
    day = start.date()
    while day <= end.date():
        trading = day.weekday() < 5
        if trading:
            try:
                trading = market_hours.is_trading_day(day)
            except LookupError:
                pass  # outside the verified calendar: a weekday is the best answer there is
        if trading:
            for hour, minute in _SESSION_BAR_CLOSES:
                close = datetime(day.year, day.month, day.day, hour, minute, tzinfo=_IST)
                if start < close <= end:
                    count += 1
        day += timedelta(days=1)
    return count


async def _time_stop_positions(client, uid: str) -> None:
    """Square off auto-exec positions held beyond ``time_stop_bars`` 1H bars (opt-in).

    The exit-mechanics sweep's one robust, cross-lens finding: a hold cap curbs theta
    bleed on long-option positions. Off unless configured; market-hours gated; reuses
    the tick-monitor exit path (correct side, GTT cancel, guard release, unsubscribe)."""
    cfg = state.get_effective_config(uid)
    bars = int(getattr(cfg, "time_stop_bars", 0) or 0)
    if not is_management_session():
        return
    now_ms = int(datetime.now(_IST).timestamp() * 1000)
    for p in positions.open_positions(uid):
        if p.status != positions.OPEN or not p.opened_ms:
            continue
        from app.core.mode_execution import policy_exit_reason
        mode_reason = policy_exit_reason(getattr(p, 'mode_policy', {}), datetime.now(_IST))
        if mode_reason:
            try:
                quote = await client.get_ltp([f'{p.exchange}:{p.symbol}'])
                ltp = float((quote or {}).get(f'{p.exchange}:{p.symbol}', {}).get('last_price') or 0)
            except Exception:
                ltp = 0.0
            await monitor._exit_position(client, uid, p, ltp, price_stop_exit=False, reason=mode_reason)
            continue
        policy = getattr(p, 'mode_policy', {})
        position_bar_limit = int(policy.get('time_stop_bars', bars))
        if position_bar_limit <= 0:
            continue
        if getattr(p, 'horizon_mode', 'swing') != 'swing':
            from app.core.mode_execution import trading_minutes_held
            held = trading_minutes_held(int(p.opened_ms), now_ms) // int(policy.get('signal_timeframe_minutes', 60))
        else:
            held = session_bars_held(int(p.opened_ms), now_ms)
        if held < position_bar_limit:
            continue
        try:
            key = f"{p.exchange}:{p.symbol}"
            q = await client.get_ltp([key])
            ltp = float((q or {}).get(key, {}).get("last_price") or p.stop_premium)
        except Exception:  # noqa: BLE001
            ltp = p.stop_premium
        await monitor._exit_position(
            client, uid, p, ltp, price_stop_exit=False,
            reason=f"time stop ({held}≥{position_bar_limit} bars held)")


def _new_trail_for_open(p, rows) -> Optional[float]:
    """Given an open position ``p``, find the matching fresh signal row and return
    the updated trail stop price.  Returns None if no match or no improvement.

    - Futures: trail is the underlying ST index level (``row.stop_loss``), and it
      tightens monotonically only for the correct direction:
        long  → trail moves UP   → take max(p.stop_premium, new)
        short → trail moves DOWN → take min(p.stop_premium, new)
    - OTM options (long premium): if the matching leg carries ``premium_sl`` (a
      derivatives-mode row), trail to it. Otherwise (a spot-mode leg — whose
      option_symbol drifts as the ATM re-picks) re-derive the premium stop from the
      fresh underlying ST level via the stored entry delta.
    - Deep-ITM: always re-translate the fresh underlying ST level via the stored
      delta (D3 — previously deep-ITM never trailed after entry).

    Re-translation trails INTO profit as the ST ratchets past the entry spot, and
    ratchets monotonically (only returns a value that tightens the current stop).
    """
    same_underlying = [r for r in rows if getattr(r, "underlying", None) == p.underlying]
    for row in same_underlying:
        if len(same_underlying) > 1:
            row_dir = str(getattr(row, "direction", "") or "").lower()
            if row_dir in ("bull", "bullish", "long", "buy"):
                row_dir = "long"
            elif row_dir in ("bear", "bearish", "short", "sell"):
                row_dir = "short"
            p_dir = getattr(p, "signal_direction", None) or (p.direction if p.vehicle == "futures" else None)
            if p_dir and row_dir and p_dir != row_dir:
                has_sym = any(getattr(leg, "option_symbol", "") == p.symbol for leg in getattr(row, "legs", []))
                if not has_sym:
                    continue
        row_dir = str(getattr(row, "direction", "") or "").lower()
        if row_dir in ("bull", "bullish", "long", "buy"):
            row_dir = "long"
        elif row_dir in ("bear", "bearish", "short", "sell"):
            row_dir = "short"

        # Determine position's underlying directional intent
        sig_dir = str(getattr(p, "signal_direction", "") or "").strip().lower()
        p_dir = sig_dir or (p.direction if (p.vehicle == "futures" and len(same_underlying) > 1) else None)
        if sig_dir in ("bull", "bullish", "long", "buy"):
            p_dir = "long"
        elif sig_dir in ("bear", "bearish", "short", "sell"):
            p_dir = "short"
        elif getattr(p, "vehicle", "") == "futures":
            p_dir = "long" if str(getattr(p, "direction", "")).lower() in ("buy", "long") else "short"
        else:
            # The option type is the symbol's SUFFIX (NIFTY26NOV23000PE). A substring
            # test read PERSISTENT26NOV5000CE as a put and froze its trail backwards.
            sym_upper = str(getattr(p, "symbol", "")).strip().upper()
            if sym_upper.endswith("PE"):
                p_dir = "short"
            elif sym_upper.endswith("CE"):
                p_dir = "long"
            elif getattr(p, "entry_delta", None) is not None:
                p_dir = "long" if float(p.entry_delta) > 0 else "short"
            else:
                p_dir = None

        if p_dir and row_dir and p_dir != row_dir:
            has_sym = any(getattr(leg, "option_symbol", "") == p.symbol for leg in getattr(row, "legs", []))
            if not has_sym:
                continue

        if p.vehicle == "futures":
            new_sl = float(row.stop_loss or 0.0)
            if new_sl <= 0:
                return None
            # ``row.stop_loss`` is an UNDERLYING level; ``p.stop_premium`` lives in the
            # futures contract's price domain. Comparing them directly would compare
            # index points with futures points and, on a premium basis, freeze the
            # trail — the underlying level would never clear the futures stop.
            # The basis recorded at entry carries it across. It narrows toward expiry,
            # so holding the entry basis leaves a long's stop slightly tighter over
            # time, which is the safe direction to be wrong in.
            #
            # BOTH ends must be present. A row written before the futures entry was
            # priced in its own domain has ``entry_spot`` unset, and subtracting a zero
            # spot from a real entry price would add the WHOLE contract price as
            # "basis" — a stop tens of thousands of points away, i.e. no stop at all.
            # Missing either end means the position's stop is already in the same
            # domain as the row, so leave it alone.
            entry_px_rec = float(getattr(p, "entry_premium", 0.0) or 0.0)
            entry_spot_rec = float(getattr(p, "entry_spot", 0.0) or 0.0)
            if entry_px_rec > 0 and entry_spot_rec > 0:
                new_sl += entry_px_rec - entry_spot_rec
            if new_sl <= 0:
                return None
            if p.direction == "long":
                return new_sl if new_sl > p.stop_premium else None
            else:
                return new_sl if new_sl < p.stop_premium else None
        elif p.vehicle == "otm_options":
            for leg in row.legs:
                if leg.option_symbol == p.symbol and (leg.premium_sl or 0) > 0:
                    new_sl = float(leg.premium_sl)
                    # OTM option long: stop is a floor price — tighter = higher floor
                    return new_sl if new_sl > p.stop_premium else None
            # spot-mode leg (no premium_sl / symbol drifted): delta re-translation
            new_sl = _retranslated_stop(p, row)
            if new_sl is not None:
                return new_sl
        elif p.vehicle == "deep_itm_options":
            new_sl = _retranslated_stop(p, row)
            if new_sl is not None:
                return new_sl
    return None


def _retranslated_stop(p, row) -> Optional[float]:
    """Re-derive a long-option premium stop from the fresh underlying ST level using
    the stored entry delta, returning it only if it TIGHTENS the current stop (higher
    for a long premium). Needs the delta-translation context captured at entry."""
    if not (p.entry_delta and p.entry_spot and (row.stop_loss or 0) > 0):
        return None
    new_sl = premium_stop_from_move(
        entry_premium=p.entry_premium, delta=p.entry_delta,
        spot=p.entry_spot, trail_level=float(row.stop_loss))
    return new_sl if (new_sl > p.stop_premium and new_sl > 0) else None


def autoexec_enable_blockers(uid: str, *, was_on: bool, now_on: bool) -> List[str]:
    """Reasons a switch of master AUTO from off to on must be refused; empty = allowed.

    The one gate shared by every surface that can turn unattended entries on (the
    REST config routes and the Telegram confirmation). Leaving AUTO as it was, or
    turning it off, is never gated.
    """
    if not now_on or was_on:
        return []
    return autoexec_preflight(uid) + arming_readiness_blockers(uid)


def arming_readiness_blockers(uid: str) -> List[str]:
    """Account-level health that arming REAL-MONEY automatic entry needs; empty = ready.

    ``autoexec_preflight`` asks whether the positions already held are accounted
    for. This asks whether the account itself can be trusted to run unattended:
    a logged-in broker session, a sane risk config and breakers that are not
    tripped. Every reason is a plain sentence the UI shows as-is.

    The virtual Simulation tenant has no broker session or real money, so it is
    never refused here. Stored state only: no broker call, so it can run inline
    on a config write.
    """
    if is_sim_uid(uid):
        return []
    reasons: List[str] = []

    # 1. Broker session: an active Zerodha account with an unexpired token.
    try:
        from app.services.exchanges.kite import accounts as kite_accounts, session as kite_session
        acct = kite_accounts.get_active(uid)
        if acct is None:
            reasons.append("No Zerodha account is connected. Add one in Connect, then log in.")
        elif not kite_accounts.is_sim_account(acct):
            if not acct.api_key:
                reasons.append("The Zerodha account has no API key. Set it in Connect.")
            elif not acct.access_token_enc or kite_session.is_expired(acct.token_expires_at):
                reasons.append("The Zerodha session is logged out or expired. Log in again in Connect.")
    except Exception as exc:  # noqa: BLE001 - an unreadable session is not a healthy one
        reasons.append(f"The Zerodha session could not be checked ({type(exc).__name__}).")

    # 2. Risk config: per-trade risk within the cap, a daily-loss cap, risk guards on.
    try:
        from app.engines.sterling_kite_engine.schemas import MAX_RISK_PCT
        cfg = state.get_effective_config(uid)
        if float(cfg.risk_pct or 0.0) > MAX_RISK_PCT:
            reasons.append(f"Risk per trade is {cfg.risk_pct}%, above the {MAX_RISK_PCT}% cap. Lower it first.")
        if getattr(cfg, "max_daily_loss_pct", None) is None:
            reasons.append("No daily loss limit is set. Set one in Trading Config first.")
        if not bool(getattr(cfg, "wire_risk_infra", True)):
            reasons.append("Portfolio risk guards (drawdown breaker, correlation sizing) are off. Turn them on first.")
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"The risk settings could not be read ({type(exc).__name__}).")

    # 3. Breakers: kill switch, drawdown breaker, today's daily loss.
    try:
        ks = live_safety.effective_kill_switch_state()
        if ks.get("enabled"):
            reasons.append(f"The kill switch is on ({ks.get('reason') or 'manual halt'}). New entries are stopped.")
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"The kill switch state could not be read ({type(exc).__name__}).")
    dd = state.drawdown_status(uid)
    dd_state = str(dd.get("state") or "")
    if dd_state in {"halt", "reset"}:
        reasons.append(f"The drawdown breaker is {dd_state.upper()}: new entries are blocked until it is reset.")
    elif dd_state == "unknown":
        reasons.append("The drawdown breaker state could not be read. New entries are blocked until it is.")
    try:
        loss = live_safety.daily_loss_state(uid=uid)
        if loss.get("level") == "halt":
            reasons.append(f"Today's loss (₹{-float(loss.get('pnl_inr') or 0):,.0f} incl. open positions) "
                           f"has reached the daily loss limit. New entries are blocked for today.")
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"Today's loss could not be read ({type(exc).__name__}).")
    return reasons


def pnl_reconciliation_blockers(uid: str) -> List[str]:
    """Symbols whose unresolved realized P&L can still be wrong for today's loss figure.

    The flag is set on a CLOSED row by ordinary paths (a broker-flat reconcile after
    a manual Kite exit, a missed GTT postback) and nothing else clears it, so reading
    it from every closed row blocked auto-entry for good. It only matters while the
    daily-loss breaker could still be missing that loss:

    * an OPEN or PENDING position always blocks;
    * a CLOSED row stops blocking once the IST day has rolled past its close, because
      the breaker reads one day at a time;
    * a CLOSED row stops blocking once the ledger shows the holding flat and
      unflagged, because the exit has then been booked.

    Otherwise an administrator acknowledges it (``acknowledge_pnl_reconciliation``).
    """
    flagged = [p for p in positions._load(uid).values() if p.pnl_reconciliation_required]
    if not flagged:
        return []
    today = fill_ledger.ist_today()
    try:
        still_held = {h.symbol for h in fill_ledger.holdings(uid)}
    except Exception:  # noqa: BLE001 - an unreadable ledger cannot prove flat
        still_held = None
    blocking: List[str] = []
    for p in flagged:
        if p.status != positions.CLOSED:
            blocking.append(p.symbol)
            continue
        closed_ms = int(p.closed_ms or p.opened_ms or 0)
        if closed_ms and fill_ledger.ist_day(closed_ms) != today:
            continue
        if still_held is not None and p.symbol not in still_held:
            try:
                booked = bool(fill_ledger.increments(uid, symbol=p.symbol))
            except Exception:  # noqa: BLE001
                booked = False
            if booked:
                continue
        blocking.append(p.symbol)
    return blocking


def acknowledge_pnl_reconciliation(uid: str, symbol: str, *, actor: str, note: str) -> dict:
    """Operator statement that a flagged position's P&L has been checked.

    Clears the flag, so auto-entry may resume, and writes an audit record with who
    did it and why. Raises ``KeyError`` for a symbol the registry does not hold.
    """
    p = positions.get(uid, symbol)
    if p is None:
        raise KeyError(symbol)
    if not p.pnl_reconciliation_required:
        return {"symbol": symbol, "cleared": False, "detail": "no reconciliation flag on this position"}
    p.pnl_reconciliation_required = False
    positions.persist_strict(uid)
    try:
        from app.core.http_hardening import _write_audit

        _write_audit({
            "ts": datetime.now(_IST).isoformat(), "event": "PNL_RECONCILIATION_ACKNOWLEDGED",
            "uid": uid, "actor": actor, "symbol": symbol, "status": p.status, "note": note,
        })
    except Exception as exc:  # noqa: BLE001 - the audit write must not undo the acknowledgement
        log.warning("pnl acknowledgement audit failed: %s", exc)
    state.log(uid, "info", f"{symbol}: realized-PnL reconciliation acknowledged by {actor}: {note}")
    log.warning("PnL reconciliation for %s/%s acknowledged by %s: %s", uid, symbol, actor, note)
    return {"symbol": symbol, "cleared": True, "detail": "acknowledged"}


def autoexec_preflight(uid: str) -> List[str]:
    """Reasons it is not safe to start opening positions automatically right now.

    Empty means clear. This is deliberately about the positions ALREADY held rather
    than about the strategy: turning auto-exec on tells an unattended process to add
    new real-money positions, and doing that while the engine cannot account for the
    ones it is already carrying is how a small problem becomes several.

    Registry-only — no broker calls — so it can run inline on the config write.
    """
    reasons: List[str] = []
    # Read the registry FIRST. An account whose stored positions could not be
    # parsed must not look flat to a process about to open more, and every check
    # below reads it — so establish that it is readable before trusting any of them.
    try:
        positions.verify_current(uid)
    except positions.RegistryUnreadable:
        return [f"Position registry unreadable ({positions.unreadable_reason(uid)}); "
                f"reconcile at Zerodha before trading"]
    try:
        pending_intents = list({i.intent_key: i for i in
            order_journal.unresolved(uid) + order_journal.pending_projection(uid)}.values())
    except Exception:
        pending_intents = []
        reasons.append("Durable order journal unavailable; reconciliation cannot be verified")
    if pending_intents:
        reasons.append("Unresolved durable order intents: " +
                       ", ".join(i.symbol for i in pending_intents[:5]))
    now = int(time.time() * 1000)
    live = [p for p in positions.open_positions(uid)
            if p.status in (positions.PENDING, positions.OPEN)]

    unresolved_pnl = pnl_reconciliation_blockers(uid)
    if unresolved_pnl:
        reasons.append("Fill-level PnL reconciliation required: " + ", ".join(unresolved_pnl))
    # The signed ledger quarantines evidence it will not apply — a restated fill
    # value, an order id that changed contract. Until an operator resolves it the
    # cost basis behind an open holding is in doubt, which is the same reason the
    # flag above blocks: do not let an unattended process add to it.
    try:
        flagged = [h.symbol for h in fill_ledger.holdings(uid) if h.reconciliation_required]
    except Exception:
        flagged = []
        reasons.append("Execution ledger unavailable; fill accounting cannot be verified")
    if flagged:
        reasons.append("Execution ledger reconciliation required: " + ", ".join(flagged))
    uncertain_exits = [p.symbol for p in live if p.exit_order_id]
    if uncertain_exits:
        reasons.append("Exit confirmation pending: " + ", ".join(uncertain_exits))
    unknown_protection = [p.symbol for p in positions._load(uid).values()
                          if p.protection_pending or
                          (p.status in (positions.CLOSED, positions.REJECTED) and p.gtt_id)]
    if unknown_protection:
        reasons.append("Broker protection reconciliation required: " + ", ".join(unknown_protection))
    missing_broker_protection = [p.symbol for p in live if p.account_id and p.status == positions.OPEN
                                and p.stop_mode in {"broker", "both"} and not p.gtt_id]
    if missing_broker_protection:
        reasons.append("Confirmed broker protection missing: " + ", ".join(missing_broker_protection))

    unprotected = [p.symbol for p in live
                   if p.status == positions.OPEN and float(p.stop_premium or 0.0) <= 0]
    if unprotected:
        reasons.append(
            f"{len(unprotected)} open position(s) have NO stop: "
            f"{', '.join(sorted(unprotected)[:5])}. Nothing will exit them on price.")

    stuck = [p.symbol for p in live
             if p.status == positions.PENDING
             and (now - int(p.opened_ms or 0)) > _PENDING_GRACE_MS]
    if stuck:
        reasons.append(
            f"{len(stuck)} position(s) stuck PENDING past the fill grace window: "
            f"{', '.join(sorted(stuck)[:5])}. We do not know whether they filled.")

    stale = [p.symbol for p in live
             if p.status == positions.OPEN
             and (now - int(getattr(p, "red_count_ms", 0) or p.opened_ms or 0)) > _RED_STALE_MS]
    if stale:
        reasons.append(
            f"{len(stale)} position(s) have a red counter that stopped updating: "
            f"{', '.join(sorted(stale)[:5])}. Their red-count exit is not being maintained.")

    return reasons


#: How long a red count may go unrefreshed before the user is told it has stopped
#: counting. Three scan intervals — one missed scan is noise, three is a pattern.
_RED_STALE_MS = int(SCAN_INTERVAL_S * 3 * 1000)

#: (uid, symbol) already warned about a frozen counter, cleared when it refreshes.
_red_stale_warned: set = set()


def _warn_if_red_count_stale(uid: str, p) -> None:
    """Say so when a position's red counter has stopped being refreshed.

    This is now the narrow case: the scan did not EVALUATE this position's instrument
    at all, so there is no reading to take — its underlying dropped out of the scan
    universe, or its candles came back empty. The signal merely ending no longer gets
    here; `_live_red_count` falls back to the scan's own regime reading for that.

    Holding the last value is still the safe choice (inventing a 0 would disarm the
    exit outright), but a counter that has silently stopped counting looks exactly like
    a working one on the board, and the user would go on believing the red-count exit
    is watching this position. It is not; only the price trail and the expiry
    square-off are.
    """
    key = (uid, p.symbol)
    stamped = int(getattr(p, "red_count_ms", 0) or 0)
    age = int(time.time() * 1000) - (stamped or int(getattr(p, "opened_ms", 0) or 0))
    if age < _RED_STALE_MS:
        _red_stale_warned.discard(key)
        return
    if key in _red_stale_warned:
        return
    _red_stale_warned.add(key)
    state.log(uid, "order_failed",
              f"⚠ {p.symbol}: no signal row for its direction in "
              f"{int(age / 60000)} min — the red-count exit is NOT being maintained "
              f"(showing a stale {int(getattr(p, 'current_red_count', 0) or 0)}). "
              f"The price trail and the expiry square-off still apply.")


def _live_red_count(p, rows, snap=None) -> Optional[int]:
    """This position's live red count from the fresh scan, or None when the scan cannot
    say — in which case the caller must leave the last known count alone.

    Two match steps, and the order matters:

    1. **The exact contract.** A derivatives-source row runs the SuperTrend on ONE
       contract's own premium series, and ``_compile_rows`` then groups every strike of
       an underlying under a single parent whose count belongs to whichever leg arrived
       first. Only the leg's own count describes this position.
    2. **The underlying**, matched on the SIGNAL direction — and never against a
       derivatives row. Every derivatives row carries ``direction="long"`` (long premium,
       whatever the strike) on the same underlying string as the spot rows, so matching
       one by underlying would hand a PE the bull row's count and market-sell a position
       whose own trend is intact. That is C5 again through a different door.

    None is returned for "no matching row" and for a row whose ``current_reds`` is None —
    a row hydrated from a cache written before the field existed. Reading that as 0 would
    say "nothing against us" and overwrite a real count of 2 or 3, disarming the red exit
    one tick before it fired.

    3. **The scan's own reading**, when no row matches at all. A row exists only where
       there was an entry TRANSITION, so the moment the signal that opened a position
       ends there is nothing left to match — and the count froze at its last value for
       the life of the position, which is exactly when the exit stopped working. The
       scan evaluates the regime for every instrument regardless, so ``snap`` carries
       that reading; steps 1 and 2 still come first because a row is the more specific
       answer (it is scoped to the exact signal, not just the instrument).
    """
    sym = str(getattr(p, "symbol", "") or "").upper()
    for r in rows:
        if getattr(r, "source", "") != "derivatives":
            continue
        for leg in (getattr(r, "legs", None) or []):
            if str(getattr(leg, "option_symbol", "") or "").upper() != sym:
                continue
            reds = getattr(leg, "current_reds", None)
            return None if reds is None else int(reds)
    want_dir = positions.signal_direction_of(p)
    for r in rows:
        if getattr(r, "source", "") == "derivatives":
            continue
        if r.underlying != getattr(p, "underlying", "") or r.direction != want_dir:
            continue
        reds = getattr(r, "current_reds", None)
        return None if reds is None else int(reds)
    if snap is not None:
        # The contract's own premium series first — it is what a derivatives-source
        # position's counter is defined against, and it is keyed by the exact symbol
        # we hold, so it cannot be confused with another leg on the same underlying.
        contract_reds = getattr(snap, "contract_reds", None) or {}
        held = contract_reds.get(str(getattr(p, "symbol", "") or ""))
        if held is not None:
            return int(held)
        by_dir = (getattr(snap, "underlying_reds", None) or {}).get(
            str(getattr(p, "underlying", "") or ""))
        if by_dir:
            # Same direction rule as step 2: a bear position's reds are the SHORT
            # count. Reading the long count here is C5 through a third door.
            reds = by_dir.get(want_dir)
            if reds is not None:
                return int(reds)
    return None


async def _update_open_position_trails(client, uid: str) -> None:
    """After each scan, push tightened trail stops to open positions.

    Covers the in-scan trail-update gap: the scanner computes fresh ST levels
    every 5 min but the original entry stop was never updated.  This pass:
      1. Reads the freshly-computed signal rows from the scanner snapshot.
      2. For each open position, computes whether the trail has tightened.
      3. Updates the in-memory stop (positions.update_stop).
      4. Moves the broker GTT if one is registered (protective_stop.move_stop).
      5. Re-subscribes the tick subscription (no-op if already subscribed).
    """
    open_pos = positions.open_positions(uid)
    if not open_pos:
        return
    snap = scanner.snapshot(uid)
    rows = snap.rows
    cfg = state.get_effective_config(uid)
    for p in open_pos:
        if p.status != positions.OPEN:
            continue
        new_sl = _new_trail_for_open(p, rows)
        if new_sl is not None:
            old_sl = p.stop_premium
            # The alert is sent below, once the BROKER stop's fate is known.
            positions.update_stop(uid, p.symbol, new_sl, notify=False)
            state.log(uid, "info",
                      f"Trail updated {p.symbol} ({p.vehicle}): "
                      f"₹{old_sl:.2f} → ₹{new_sl:.2f}")
            broker_trail = bool(p.gtt_id and cfg.stop_mode in ("broker", "both"))
            trail_alert = dict(
                dedupe_key=positions.stop_alert_key(p, new_sl), title=p.symbol,
                detail=_lifecycle_alerts.build_detail(
                    tsl=new_sl, tsl_from=old_sl, qty=p.qty,
                    notes=[f"GTT #{int(p.gtt_id)}"] if broker_trail else ()))
            if not broker_trail:
                # Monitor-only stop: the registry level IS the protection.
                _lifecycle_alerts.emit(uid, event_type="TSL UPDATED", **trail_alert)
            if broker_trail:
                product = positions.broker_product(p.product)
                if not product:
                    state.log(uid, "order_failed", f"{p.symbol}: trail product identity unknown; no trigger changed")
                    continue
                try:
                    ltp_key = f"{p.exchange}:{p.symbol}"
                    ltp_data = await client.get_ltp([ltp_key])
                    ltp = float((ltp_data or {}).get(ltp_key, {}).get("last_price") or new_sl)
                except Exception:  # noqa: BLE001
                    ltp = new_sl
                from app.services.snapback_family_mode import (
                    INTENT_PROTECT,
                    canonical_broker_capability,
                )
                with canonical_broker_capability(
                    f"trail-protection:{getattr(p, 'account_id', '') or 'paper'}:{p.symbol}:{p.gtt_id}",
                    intent=INTENT_PROTECT,
                ):
                    moved = await protective_stop.move_stop(
                        client, trigger_id=p.gtt_id,
                        tradingsymbol=p.symbol, exchange=p.exchange,
                        qty=p.qty, trigger_premium=new_sl, last_price=ltp,
                        direction=p.direction,
                        # Carried on every move: a GTT modify rewrites the whole trigger,
                        # so omitting the target would quietly turn the OCO into a bare
                        # stop the first time the trail ratcheted.
                        target_premium=float(getattr(p, "target_premium", 0.0) or 0.0),
                        product=product)
                if moved:
                    state.log(uid, "info",
                              f"Broker GTT #{p.gtt_id} trailed to ₹{new_sl:.2f} for {p.symbol}")
                    _lifecycle_alerts.emit(uid, event_type="TSL UPDATED", **trail_alert)
                else:
                    _lifecycle_alerts.emit(
                        uid, event_type="PROTECTION FAILED", severity="CRITICAL",
                        dedupe_key=f"supertrend:trail-failed:{positions.stop_alert_key(p, new_sl)}",
                        title=p.symbol,
                        detail=_lifecycle_alerts.build_detail(
                            sl=old_sl, tsl=new_sl, qty=p.qty,
                            reason=(f"Broker GTT #{int(p.gtt_id)} NOT moved: Zerodha still holds "
                                    f"{_lifecycle_alerts.inr(old_sl)}; only the tick monitor "
                                    f"enforces {_lifecycle_alerts.inr(new_sl)}")))
                    # The registry now says ₹new_sl while the broker still holds ₹old_sl.
                    # The tick monitor enforces the tighter one, so the position is not
                    # unguarded — but a silent failure here is how the two drift apart.
                    state.log(uid, "order_failed",
                              f"⚠ {p.symbol}: broker GTT #{p.gtt_id} could NOT be trailed to "
                              f"₹{new_sl:.2f} — the stop at Zerodha is still ₹{old_sl:.2f}; "
                              f"only the tick monitor is enforcing the tighter level")

        # ── red-count awareness (scan driven) ─────────────────────────────────
        # The monitor exits on current_red_count >= the exit_mode threshold, so what is
        # written here is a market SELL waiting to happen. Two things it must get right:
        #
        #   1. WHICH ROW. Match on the SIGNAL direction, not just the underlying. With
        #      scan_source="both" one underlying yields a bull row AND a bear row, and
        #      taking whichever came first (the old `break`) read the counter of the
        #      opposite trade.
        #   2. WHICH BAR. `current_reds` is computed at the LATEST bar. The old code read
        #      `row.alignment`, which is frozen at the ENTRY bar, and counted it against
        #      `p.direction` — "long" for every option, CE and PE alike. So a PE opened on
        #      an all-red bear signal scored 3-of-3 against itself immediately and was
        #      market-sold on the very next tick, with the SuperTrend still perfectly
        #      aligned in its favour.
        #
        # See `_live_red_count` for how the row is chosen. None → leave the last known
        # count alone: writing 0 would disarm the red exit for a position whose underlying
        # dropped out of this scan's universe entirely.
        #
        # The signal ending no longer freezes it. A row exists only where there was an
        # entry transition, so a position routinely outlives the row that opened it —
        # and the counter used to stop there, which is precisely when its exit stopped
        # working. The scan computes the regime for every instrument it evaluates
        # whether or not a row comes out, and `snap` carries that reading. What is left
        # is the genuinely unknowable case: an instrument this scan never looked at.
        current_reds = _live_red_count(p, rows, snap)
        if current_reds is None:
            _warn_if_red_count_stale(uid, p)
        if current_reds is not None:
            _red_stale_warned.discard((uid, p.symbol))
            want_dir = positions.signal_direction_of(p)
            has_counter = any(
                r.underlying == p.underlying and getattr(r, "direction", "") != want_dir
                and (getattr(r, "is_active", False) or getattr(r, "is_fresh", False))
                for r in rows if getattr(r, "source", "") != "derivatives"
            )
            positions.update_health(uid, p.symbol, current_reds, getattr(p, 'exit_mode', None), counter_signal_fired=has_counter)
            if current_reds > 0:
                mode = getattr(p, 'exit_mode', 'one_red')
                from app.engines.common.exit_counter import get_exit_threshold, exit_needs_counter_signal
                thresh = get_exit_threshold(mode)
                needs_counter = exit_needs_counter_signal(mode)
                if current_reds >= thresh and (not needs_counter or has_counter):
                    state.log(uid, "info", f"Red count hit {current_reds}/{thresh} for open {p.symbol} under {mode} — monitor will consider for exit")


async def _maintain_owned_positions_without_scan(client, uid: str) -> None:
    """Manage existing exposure without producing a new SuperTrend signal."""
    # Recovery must run even when the position registry looks empty: a durable
    # canonical intent can survive a crash before its position projection.
    await _reconcile_pending_positions(client, uid)
    await _reconcile_closed_positions(client, uid)
    await _reconcile_orphan_stops(client, uid)
    await _square_off_expiring(client, uid)
    await _time_stop_positions(client, uid)


async def _maintain_after_failed_scan(client, uid: str, *, done: set) -> None:
    """Keep managing owned exposure when the scan itself raised.

    The expiry square-off, the time stop and the orphan-stop sweep need no signal
    snapshot, so a failed instrument refresh or scanner error must not skip them: on
    expiry eve that skip is a stock-option delivery risk. The trail ratchet does need a
    fresh snapshot and stays out. Each step is isolated, so one failing never hides the
    next; the caller re-raises the original scan error afterwards.
    """
    for step in (_reconcile_pending_positions, _reconcile_closed_positions,
                 _reconcile_orphan_stops, _square_off_expiring, _time_stop_positions):
        if step in done:
            continue
        try:
            await step(client, uid)
        except Exception as exc:  # noqa: BLE001
            state.log(uid, "order_failed",
                      f"Maintenance after a failed scan: {step.__name__.lstrip('_')} failed: {exc}")
            log.warning("post-failure maintenance %s failed for %s: %s", step.__name__, uid, exc)


#: SuperTrend trades in ONE mode (the strategy's horizon_mode). The board also shows the
#: signals the other modes would give, so a user can filter by mode: after each live scan,
#: one other mode is scanned in turn, with no order callback and into its own scanner slot,
#: so open positions, trails and exits only ever read the live mode's rows.
PREVIEW_MODES = ("ultra_scalping", "scalping", "intraday", "overnight", "swing")
_preview_turn: Dict[str, int] = {}


def preview_key(uid: str, mode: str) -> str:
    return f"{uid}|view:{mode}"


async def _preview_next_mode(client, uid: str, cfg_model, *, spot_universe, nfo, bfo,
                             deriv_universe, confluence_universe) -> None:
    others = [m for m in PREVIEW_MODES if m != cfg_model.horizon_mode]
    if not others:
        return
    turn = _preview_turn.get(uid, 0) % len(others)
    _preview_turn[uid] = turn + 1
    mode = others[turn]
    # These rows are explicitly view-only: yield the existing shared budget to
    # selected live strategies and restore the caller's priority on every exit.
    from app.services.exchanges.kite.client import BACKGROUND_CALLS
    background_token = BACKGROUND_CALLS.set(True)
    try:
        preview_cfg = dataclasses.replace(_ts_cfg(cfg_model), horizon_mode=mode, signal_timeframe_minutes=None)
        await scanner.scan(
            uid=preview_key(uid, mode), client=client, universe=spot_universe, nfo_rows=nfo, bfo_rows=bfo,
            cfg=preview_cfg, moneyness=cfg_model.strike_moneyness,
            expiry_types=cfg_model.scan_expiries,
            expiry_types_indices=cfg_model.scan_expiries_indices,
            expiry_types_stocks=cfg_model.scan_expiries_stocks,
            expiry_types_derivatives=cfg_model.deriv_expiries,
            place_cb=None, deriv_universe=deriv_universe, confluence_universe=confluence_universe,
            log_cb=None, close_feed=None,
            max_spread_pct=cfg_model.max_spread_pct, min_oi=cfg_model.min_oi)
        state.log(uid, "info", f"View-only {mode} scan refreshed ({len(scanner.snapshot(preview_key(uid, mode)).rows)} rows)")
    except Exception as exc:  # noqa: BLE001 - a preview must never break the live cycle
        log.warning("SuperTrend view-only %s scan failed for %s: %s", mode, uid, exc)

    finally:
        BACKGROUND_CALLS.reset(background_token)


def preview_rows(uid: str, active_mode: str) -> list:
    """Rows the other modes produced, marked view-only, for the board's mode filter."""
    out = []
    for mode in PREVIEW_MODES:
        if mode == active_mode:
            continue
        key = preview_key(uid, mode)
        # After a restart the slot is empty until that mode's turn comes round
        # (up to four scan cycles); read its saved rows instead of showing nothing.
        us = scanner._users.get(key)
        if us is None:
            from app.core.mode_execution import timeframe_minutes
            us = scanner.snapshot(key)
            # Stamp the slot with its own mode, or the next preview scan sees a
            # mismatch and wipes the saved rows before it has new ones.
            us.horizon_mode = mode
            us.timeframe_minutes = timeframe_minutes(mode, None)
        out.extend(r.model_copy(update={"view_only": True}) for r in us.rows)
    return out


async def scan_user(client, uid: str, *, interval_s: float = SCAN_INTERVAL_S) -> int:
    """Run one SuperTrend cycle for ``uid``. Return the active signal count."""
    cfg_model = state.get_effective_config(uid)
    if not cfg_model.engine_enabled:
        # OFF means no new SuperTrend scan or entry. It must never mean
        # "abandon exposure that Sterling already owns."
        await _maintain_owned_positions_without_scan(client, uid)
        return 0
    if state.status(uid).scanning:
        state.log(uid, "info", "Scan skipped — another scan is already in progress for this account.")
        return 0
    if state.clear_cooldown(uid):
        state.log(uid, "info", "Scan skipped — cancelled recently (60s cooldown).")
        return 0
    state.set_scanning(uid, True)
    from app.core.mode_execution import timeframe_minutes
    state.log(uid, "scan_start", f"Initiating {timeframe_minutes(cfg_model.horizon_mode, cfg_model.signal_timeframe_minutes)}m {cfg_model.horizon_mode} SuperTrend scan…")
    done: set = set()  # maintenance steps that already completed this cycle
    try:
        # Broker truth comes before signal origination. A missed fill/exit postback
        # must be reconciled before this cycle is allowed to request new exposure.
        await _reconcile_pending_positions(client, uid)
        done.add(_reconcile_pending_positions)
        await _reconcile_closed_positions(client, uid)
        done.add(_reconcile_closed_positions)

        # Fetch the four exchange dumps concurrently (warm cache → instant; cold →
        # parallel downloads instead of ~1s of sequential round-trips).
        nfo, bfo, nse, bse = await asyncio.gather(
            client.search_instruments("", "NFO", limit=1_000_000),
            client.search_instruments("", "BFO", limit=1_000_000),
            client.search_instruments("", "NSE", limit=1_000_000),
            client.search_instruments("", "BSE", limit=1_000_000),
        )
        full_universe = build_universe(nfo_instruments=nfo, bfo_instruments=bfo, equities=nse + bse)
        source = cfg_model.scan_source
        # Granular selection applies to BOTH scans.
        selected = select_scan_universe(
            full_universe, indices=cfg_model.scan_indices,
            stocks=cfg_model.scan_stocks, all_stocks=cfg_model.scan_all_stocks,
            stock_contracts=getattr(cfg_model, "scan_stock_contracts", True))
        spot_universe = selected if source in ("spot", "both") else []
        deriv_universe = selected if source in ("derivatives", "both") else None
        # Confluence runs its own pass (underlying regime + per-leg premium confirmation),
        # so it uses neither the plain spot nor the plain deriv universe.
        confluence_universe = selected if source == "confluence" else None
        state.log(uid, "info", f"Scan plan: Scanning {len(selected)} instruments using '{source}' source.")

        # Master AUTO is shared across strategies; SuperTrend also has its own
        # strategy-level arming bit. Navigator uses the same placement callback
        # from its own runtime and applies its own auto_execute_originated gate,
        # so this check belongs at the SuperTrend scan call-site, not inside
        # _make_place_cb itself.
        place_cb = _make_place_cb(client, uid) if supertrend_auto_entry_armed(cfg_model) else None
        await scanner.scan(
            uid=uid, client=client, universe=spot_universe, nfo_rows=nfo, bfo_rows=bfo,
            cfg=_ts_cfg(cfg_model), moneyness=cfg_model.strike_moneyness,
            expiry_types=cfg_model.scan_expiries,
            expiry_types_indices=cfg_model.scan_expiries_indices,
            expiry_types_stocks=cfg_model.scan_expiries_stocks,
            expiry_types_derivatives=cfg_model.deriv_expiries,
            place_cb=place_cb,
            deriv_universe=deriv_universe, confluence_universe=confluence_universe,
            log_cb=lambda msg: state.log(uid, "info", msg),
            close_feed=((lambda name, close, ts=None: state.feed_correlation(uid, name, close, bar_ts_ms=ts))
                        if cfg_model.wire_risk_infra else None),
            max_spread_pct=cfg_model.max_spread_pct, min_oi=cfg_model.min_oi)
        snap = scanner.snapshot(uid)
        # Release scope is intentionally limited to SuperTrend, Gamma-Unwind,
        # and Snapback. Navigator confirmation/origination is not part of this
        # production cycle, so SuperTrend rows remain pure SuperTrend evidence
        # and this scan performs no Navigator config/candle work.

        # The board now retains recently-ended setups too, but the "ready" count, badge
        # and return value should reflect only live (running/just-fired) signals.
        live = sum(1 for r in snap.rows if r.is_active or r.is_fresh)
        ended = len(snap.rows) - live
        d = snap.diag
        mode = "auto-exec ON" if place_cb else "advisory"
        parts = []
        if source in ("spot", "both"):
            # Index breakdown makes the 'no index signals' case visible: if indices
            # have 0 with data, the live index candle fetch is coming back empty.
            ix = f"indices {d.index_fired} fired, {d.index_evaluated}/{d.indices} with data"
            if d.indices and d.index_evaluated == 0:
                ix += " — index candle fetch returned nothing"
            parts.append(ix)
        if source in ("derivatives", "both"):
            # Per-stage so a zero-signal scan is self-explaining:
            #   resolved 0           → chains/strikes didn't resolve (config/expiry)
            #   resolved N, charts 0 → premium fetch returned nothing
            #   charts N, fired 0    → scanning fine; no fresh BUY this bar (base rate)
            dv = (f"deriv {d.deriv_fired} fired / {d.deriv_charts} charts "
                  f"(resolved {d.deriv_resolved}, bars {d.deriv_min_bars}–{d.deriv_max_bars})")
            if d.deriv_no_data:
                dv += f", {d.deriv_no_data} no-data"
            if d.deriv_no_spot:
                dv += f", {d.deriv_no_spot} no-spot (underlying price unavailable)"
            if d.deriv_resolved == 0 and d.deriv_no_spot == 0:
                dv += " — no option contracts resolved from chains"
            parts.append(dv)
        if source == "confluence":
            # Merged rows where the underlying AND a leg's own premium both fired.
            # deriv_charts here counts the candidate premiums checked for confirmation.
            cf = (f"confluence {d.confluence_fired} fired (spot+premium), "
                  f"{d.deriv_charts} premiums checked (bars {d.deriv_min_bars}–{d.deriv_max_bars})")
            parts.append(cf)
        if d.premium_missing:
            # Blank Entry/SL/TSL cells were previously indistinguishable from "no
            # signal". Name the count so a rate-limited option-history fetch is
            # visible instead of being read as a data-less contract.
            parts.append(
                f"⚠ {d.premium_missing}/{d.premium_ok + d.premium_missing} candidate legs "
                f"have no entry premium (option history empty and the signal is too old "
                f"to use today's LTP) — their Entry/SL/TSL show “—”"
            )
        # Maintenance of ALREADY-OPEN positions: ratchet their stops to the freshly
        # computed trail, square off anything near expiry, apply time stops.
        #
        # This used to be gated on `auto_execute`, which is the switch for OPENING new
        # positions. Turning AUTO off left every open position frozen on the stop it was
        # entered with — the trail stopped ratcheting, the broker GTT stopped moving, and
        # expiry/time stops stopped running — on exactly the positions the engine had
        # already committed real money to. Maintaining a position you hold is not the
        # same decision as opening a new one.
        # Entry/exit broker truth was reconciled before signal origination above.
        # Now use the fresh scan to maintain scan-derived trails and lifecycle exits.
        await _reconcile_orphan_stops(client, uid)
        done.add(_reconcile_orphan_stops)
        await _update_open_position_trails(client, uid)
        await _square_off_expiring(client, uid)
        done.add(_square_off_expiring)
        await _time_stop_positions(client, uid)
        done.add(_time_stop_positions)
        await _preview_next_mode(client, uid, cfg_model, spot_universe=spot_universe, nfo=nfo, bfo=bfo,
                                 deriv_universe=deriv_universe, confluence_universe=confluence_universe)
        board = f"{live} live signal(s)" + (f" + {ended} ended" if ended else "")
        state.log(uid, "scan_done",
                  f"Scan complete — {board} / {len(selected)} instruments "
                  f"[{source}] ({mode}) · {' · '.join(parts)}")
        state.mark_scan_done(uid, signal_count=live, next_in_s=interval_s)
        return live
    except Exception as exc:  # noqa: BLE001
        state.set_scanning(uid, False)
        state.log(uid, "error", f"Scan failed: {exc}")
        log.warning("kite-engine scan_user failed for %s: %s", uid, exc)
        await _maintain_after_failed_scan(client, uid, done=done)
        raise


#: Orphan-stop warnings already issued, per (uid, trigger_id). The sweep runs every
#: scan; without this it would repeat the same alarm every few minutes until the user
#: acts, and an alert that cries every scan stops being read.
_orphan_warned: set = set()


async def _reconcile_orphan_stops(client, uid: str) -> None:
    """Find protective triggers resting at Zerodha with NO position behind them.

    Every live path that can orphan a trigger is now closed at the point it happens — a
    rejected entry cancels its GTT, an exit filled outside the engine cancels it, an
    unconfirmed cancel is chased after the sell. What none of them covers is a trigger
    that was ALREADY orphaned: the process restarted while one was armed, or a cancel
    failed and only logged "check Zerodha for a resting SELL" before the position left
    the registry. Nothing ever looked again. A resting SELL with nothing behind it opens
    a naked short the moment it fires.

    Reports, never cancels. We cannot tell our own abandoned trigger from a stop the
    user placed by hand in the Kite app, and silently deleting the second would remove
    the protection they were relying on — the same class of harm, pointed the other way.
    The broker's own net quantity is the discriminator that makes the warning safe: a
    trigger over a holding they actually have is legitimate whoever placed it, so only a
    trigger with NO underlying holding is reported.
    """
    try:
        triggers = await client.get_gtts()
        raw = await client.get_positions_raw()
    except Exception as exc:  # noqa: BLE001
        log.debug("kite orphan-stop sweep skipped for %s: %s", uid, exc)
        return
    if not isinstance(triggers, list) or not triggers:
        return
    held = {str(p.get("tradingsymbol", "")).strip().upper()
            for p in ((raw or {}).get("net") or [])
            if int(p.get("quantity", 0) or 0) != 0}
    live = {p.symbol.upper() for p in positions.open_positions(uid)
            if p.status in (positions.PENDING, positions.OPEN)}
    for t in triggers:
        if not isinstance(t, dict):
            continue
        if str(t.get("status") or "").strip().lower() != "active":
            continue  # only a RESTING trigger can still fire
        tid = int(t.get("id") or t.get("trigger_id") or 0)
        if not tid or (uid, tid) in _orphan_warned:
            continue
        cond = t.get("condition") if isinstance(t.get("condition"), dict) else {}
        sym = str(cond.get("tradingsymbol") or "").strip().upper()
        if not sym or sym in held or sym in live:
            continue
        _orphan_warned.add((uid, tid))
        state.log(uid, "order_failed",
                  f"⚠ ORPHANED STOP: GTT #{tid} is resting at Zerodha for {sym}, but you "
                  f"hold no {sym} and the engine has no open position in it. If it "
                  f"triggers it will SELL something you do not own — cancel it in Kite.")


def _broker_open_slots(positions_net: list) -> set:
    """Build the set of auto-open guard slots from raw broker positions.

    The guard key is the option tradingsymbol for derivatives slots and the
    underlying name for spot slots, so we emit BOTH for every position with a
    non-zero net quantity: the full tradingsymbol and its leading alpha prefix
    (e.g. ``NIFTY24JUN24000CE`` → ``NIFTY``). Reconcile intersects the persisted
    guard with this set, so an unmatched key is *cleared* (re-entry allowed) —
    we err toward emitting more candidate keys to avoid clearing a live slot.
    """
    slots: set = set()
    for p in positions_net or []:
        try:
            if int(p.get("quantity", 0) or 0) == 0:
                continue
            ts = str(p.get("tradingsymbol", "")).strip()
            if not ts:
                continue
            slots.add(ts)
            prefix = re.match(r"^[A-Z&-]+", ts.upper())
            if prefix:
                slots.add(prefix.group(0))
        except Exception:
            continue
    return slots


async def reconcile_user_auto_open(client, uid: str) -> None:
    """Sync ``uid``'s auto-open guard to the broker's real open positions.

    Called on startup before the scan loop: a server restart loses nothing
    (the guard is DB-persisted) but the persisted guard may be stale (positions
    closed / expired while we were down). Fetching ``GET /positions`` and
    intersecting prevents both a forever-blocked slot and a double-entry.
    """
    try:
        raw = await client.get_positions_raw()
        broker_slots = _broker_open_slots((raw or {}).get("net", []))
        before = state.auto_open_underlyings(uid)
        after = state.reconcile_auto_open(uid, broker_slots)
        dropped = before - after
        if dropped:
            state.log(uid, "info",
                      f"Auto-open guard reconciled against broker: cleared {len(dropped)} "
                      f"stale slot(s) ({', '.join(sorted(dropped))}); {len(after)} still open.")
    except Exception as exc:  # noqa: BLE001
        log.warning("kite-engine auto-open reconcile failed for %s: %s", uid, exc)
    # A restart is the likeliest way to miss an exit postback entirely, so repair the
    # POSITIONS too — not just the guard slots — before the first scan can act on them.
    await _reconcile_closed_positions(client, uid)


async def reconcile_all_auto_open() -> None:
    """Reconcile each user's active connected account on startup."""
    from app.services.exchanges.kite import accounts as kite_accounts
    from app.services.exchanges.kite.errors import KiteTokenError
    try:
        accts = [
            a for a in kite_accounts._load_from_db()
            if a.connected and a.is_active
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("kite-engine auto-open reconcile: account load failed: %s", exc)
        return
    for acct in accts:
        try:
            client = await kite_accounts.acquire_client(acct)
            await reconcile_user_auto_open(client, acct.user_id)
        except KiteTokenError:
            continue
        except Exception:  # noqa: BLE001
            continue


async def _scan_all_connected_once() -> None:
    """One pass over each user's active connected Kite account."""
    global _first_scan_done, _last_scan_wall_s
    from app.services.exchanges.kite import accounts as kite_accounts
    from app.services.exchanges.kite.errors import KiteTokenError
    try:
        accts = [
            a for a in kite_accounts._load_from_db()
            if a.connected and a.is_active
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("kite-engine auto-scan: account load failed: %s", exc)
        return
    async def scan_account(acct) -> bool:
        # Warm cached client — keeps the instrument dump (1h TTL) hot across scan
        # cycles instead of re-downloading all four exchange dumps every interval.
        client = await kite_accounts.acquire_client(acct)
        try:
            try:
                await client.get_profile()
            except KiteTokenError:
                kite_accounts.clear_session(acct.user_id, acct.id)
                await kite_accounts.release_client(acct.id)
                state.log(acct.user_id, "info",
                          "Kite session expired — auto-disconnected; re-login required.")
                return False
            await scan_user(client, acct.user_id)
            return True
        except Exception as _exc:
            log.debug("suppressed: %s", _exc)
        return False

    scanned = False
    for acct in accts:
        if is_sim_uid(acct.user_id):
            # The virtual tenant never sits in the live walk (nor sets the live scan clock below): its pass runs
            # in its own lane, so a slow one cannot delay the real accounts' scans.
            sim_scan_lane.spawn("supertrend", acct.user_id, lambda acct=acct: scan_account(acct))
            continue
        scanned = await scan_account(acct) or scanned
    if scanned:
        _first_scan_done = True
        _last_scan_wall_s = time.time()


#: How often open positions are re-marked against the daily-loss limit.
DAILY_LOSS_WATCH_S = 30.0
_daily_loss_checked: dict = {}


async def _daily_loss_watch(client, uid: str, now: float) -> None:
    """Re-mark open positions between signals. Waiting for the next signal to
    notice a breach would let an open loss run unchecked on a quiet tape."""
    if now - _daily_loss_checked.get(uid, 0.0) < DAILY_LOSS_WATCH_S:
        return
    _daily_loss_checked[uid] = now
    if not live_safety.daily_loss_config(uid).flatten_on_breach:
        return
    if not any(p.status == positions.OPEN for p in positions.open_positions(uid)):
        return
    mtm = await live_safety.refresh_open_mtm(uid, client)
    loss = live_safety.daily_loss_state(uid=uid, unrealized_inr=mtm)
    # Flatten only on a breach that holds now; the day-long halt alone (after a
    # recovery or an administrator's loosening) blocks entries, it never sells.
    if loss.get("live_level", loss["level"]) == "halt":
        await _flatten_on_daily_loss(
            client, uid, f"loss ₹{-loss['pnl_inr']:.0f} ≥ limit ₹{-loss['hard_halt_inr']:.0f} (realized+unrealized)")


async def _mode_deadline_loop() -> None:
    """Manage new-mode clocks independently of slow whole-universe scans."""
    from app.services.exchanges.kite import accounts as kite_accounts
    while True:
        try:
            if is_management_session():
                for account in kite_accounts._load_from_db():
                    if not account.connected or not account.is_active:
                        continue
                    try:
                        await _daily_loss_watch(await kite_accounts.acquire_client(account),
                                                account.user_id, time.monotonic())
                    except Exception as exc:  # noqa: BLE001
                        log.warning('daily-loss watch failed for %s: %s', account.user_id, exc)
                    held = positions.open_positions(account.user_id)
                    if not any(getattr(p, 'mode_policy', {}) and getattr(p, 'horizon_mode', 'swing') != 'swing' for p in held):
                        continue
                    try:
                        client = await kite_accounts.acquire_client(account)
                        await _time_stop_positions(client, account.user_id)
                    except Exception as exc:
                        log.warning('mode deadline management failed for %s: %s', account.user_id, exc)
        except Exception as exc:
            log.warning('mode deadline observer failed: %s', exc)
        await asyncio.sleep(5)


#: Wake this long after a bar closes, so the broker has published the closed bar.
BAR_CLOSE_GRACE_S = 3.0


def next_bar_close_delay_s(now: datetime, timeframe_minutes: int, *,
                           grace_s: float = BAR_CLOSE_GRACE_S) -> float:
    """Seconds from ``now`` until the next ``timeframe_minutes`` bar close + grace.

    Bars are anchored to the 09:15 IST open; the session's last bar is truncated at
    the continuous close (the same clamp ``drop_forming`` applies), so it is scanned
    at that close rather than at a 60m grid point after the market has shut. After
    the close this targets the next day's first bar; the caller caps the sleep, and
    holidays/weekends are left to the loop's own closed-market gate.
    """
    from datetime import time as clock
    local = now.astimezone(_IST)
    step = timedelta(minutes=max(1, int(timeframe_minutes)))
    for day_offset in (0, 1):
        day = local.date() + timedelta(days=day_offset)
        session_open = datetime.combine(day, clock(9, 15), tzinfo=_IST)
        try:
            close_at = market_hours.continuous_close(day, "NSE", cas_eligible=True)
        except Exception:  # noqa: BLE001
            close_at = clock(15, 30)
        session_close = datetime.combine(day, close_at, tzinfo=_IST)
        boundary = session_open
        while boundary < session_close:
            boundary = min(boundary + step, session_close)
            fire_at = boundary + timedelta(seconds=grace_s)
            if fire_at > local:
                return (fire_at - local).total_seconds()
    return float(step.total_seconds())


#: A scan this long after the session close sees the final bar published.
_POST_CLOSE_SETTLE_S = 120.0


def _persisted_board_generated_s() -> float:
    """Oldest board time (epoch s) across connected live accounts; 0 if any has none.

    Lets a restart on a closed market reuse the board the last post-close pass
    already persisted, instead of re-scanning the universe at 01:00 on a Sunday.
    """
    import json as _json

    from app.services import db
    from app.services.exchanges.kite import accounts as kite_accounts

    oldest = None
    for account in kite_accounts._load_from_db():
        if not account.connected or not account.is_active or is_sim_uid(account.user_id):
            continue
        raw = db.get_config(f"kite_engine_signals_{account.user_id}")
        generated_ms = int((_json.loads(raw) or {}).get("generated_ms") or 0) if raw else 0
        if generated_ms <= 0:
            return 0.0
        oldest = generated_ms / 1000 if oldest is None else min(oldest, generated_ms / 1000)
    return float(oldest or 0.0)


def _closed_market_scan_due(now_s: float | None = None) -> bool:
    """On a closed market, scan only if no pass has run since the last session close.

    That one pass is the post-close refresh (the last bar of the session, or a
    host that slept through the session). Everything after it on a weekend or a
    holiday re-reads bars that cannot change and spends Kite API budget for
    nothing; the previous rule re-scanned every four hours all weekend and on
    every restart. When the calendar cannot say when the market last closed, the
    old four-hour catch-up applies.
    """
    now_s = time.time() if now_s is None else now_s
    last_scan = _last_scan_wall_s
    if not _first_scan_done:
        try:
            last_scan = max(last_scan, _persisted_board_generated_s())
        except Exception as exc:  # noqa: BLE001 - unknown board -> seed it
            log.debug("persisted board time unreadable: %s", exc)
            last_scan = 0.0
    try:
        close = market_hours.last_session_close(datetime.fromtimestamp(now_s, _IST))
    except Exception:  # noqa: BLE001
        close = None
    if close is None:
        return (now_s - last_scan) >= _CATCHUP_STALE_S
    due_after = close.timestamp() + _POST_CLOSE_SETTLE_S
    return now_s >= due_after and last_scan < due_after


async def auto_scan_loop(interval_s: float = SCAN_INTERVAL_S) -> None:
    """Background task: scan all connected accounts, aligned to bar closes.
    Each wake is the earliest next bar close (+ ``BAR_CLOSE_GRACE_S``) across the
    active lanes, never later than ``interval_s``. Scans run during a management
    session; on a closed market only one post-close refresh runs (or a seed scan
    when no board was persisted since the last close), see
    :func:`_closed_market_scan_due`."""
    global _auto_running
    _auto_running = True
    deadline_task = asyncio.create_task(_mode_deadline_loop(), name='supertrend-mode-deadlines')
    log.info("kite-engine auto-scan loop started (every %ss)", interval_s)
    try:
        while True:
            try:
                if not is_management_session() and not _closed_market_scan_due():
                    await asyncio.sleep(30)  # check market hours every 30s when closed
                    continue
                pass_started = time.monotonic()
                await _scan_all_connected_once()
                log.info("kite-engine auto-scan pass took %.1fs",
                         time.monotonic() - pass_started)
            except Exception as exc:  # noqa: BLE001
                log.warning("kite-engine auto-scan iteration error: %s", exc)
            cadence = interval_s
            try:
                from app.core.mode_execution import timeframe_minutes
                from app.services.exchanges.kite import accounts as kite_accounts
                lane_minutes = set()
                for account in kite_accounts._load_from_db():
                    if account.connected and account.is_active:
                        cfg = state.get_effective_config(account.user_id)
                        lane_minutes.add(timeframe_minutes(cfg.horizon_mode, cfg.signal_timeframe_minutes))
                now = datetime.now(_IST)
                for minutes in lane_minutes:
                    cadence = min(cadence, next_bar_close_delay_s(now, minutes))
            except Exception:
                pass
            await asyncio.sleep(max(0.5, cadence))
    except asyncio.CancelledError:
        log.info("kite-engine auto-scan loop stopped")
        raise
    finally:
        deadline_task.cancel()
        await asyncio.gather(deadline_task, return_exceptions=True)
        _auto_running = False


def _lot_ceiling_diagnostic(rows, mode, max_lots, hard_halt, now_ms):
    """Observed signal stop risk, not a position size or a guaranteed loss bound."""
    from statistics import median
    ist = timezone(timedelta(hours=5, minutes=30))
    today = datetime.fromtimestamp(now_ms / 1000, ist).date()
    def value(obj, key, default=None):
        return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)
    samples = {}
    for row in sorted(rows, key=lambda row: value(row, 'timestamp_ms', 0) or 0):
        at = value(row, 'timestamp_ms', 0) or 0
        if (not at or at > now_ms or datetime.fromtimestamp(at / 1000, ist).date() != today
                or value(row, 'horizon_mode') != mode or value(row, 'view_only', False)
                or not value(row, 'is_active', False)):
            continue
        for leg in value(row, 'legs', []) or []:
            if value(leg, 'is_active', True) is False or value(leg, 'view_only', False):
                continue
            symbol = value(leg, 'option_symbol')
            entry = value(leg, 'premium_spot')
            stop = value(leg, 'entry_sl')
            if stop is None:
                stop = value(leg, 'premium_sl')
            lot = value(leg, 'lot_size')
            try:
                entry, stop, lot = float(entry), float(stop), int(lot)
            except (ValueError, TypeError):
                continue
            if symbol and math.isfinite(entry) and math.isfinite(stop) and 0 < stop < entry and lot > 0:
                samples[symbol] = (entry-stop)*lot
    med = float(median(samples.values())) if samples else None
    ceiling = med*int(max_lots) if med is not None else None
    data = {'max_lots': int(max_lots), 'lot_cap_is_ceiling': True, 'sample_contracts': len(samples),
            'median_one_lot_stop_inr': round(med, 2) if med is not None else None,
            'lot_ceiling_stop_inr': round(ceiling, 2) if ceiling is not None else None,
            'sample_session': today.isoformat()}
    warning = None
    if ceiling is not None and hard_halt > 0 and ceiling > hard_halt:
        warning = (f"Max lots ({int(max_lots)}) is a ceiling, not a target. At the median current "
                   f"one-lot plan stop of ₹{med:,.0f}, that ceiling represents ₹{ceiling:,.0f}, "
                   f"above the account halt of ₹{hard_halt:,.0f}. Actual quantity must pass risk sizing; "
                   "these estimates exclude gaps, slippage and charges.")
    return data, warning


def effective_entry_limits(uid: str, cfg, capital: float, *, is_live: bool) -> dict:
    """The limits that actually bind a SuperTrend entry, and where each comes from.

    Several independent limits exist (strategy ``max_lots`` / ``risk_pct`` /
    ``max_daily_loss_pct``, the shared risk settings, the account daily-loss hard
    halt, and, live only, the day-one envelope in ``core/live_minimum``), and every
    one of them blocks on its own, so the effective limit is the tightest. This only
    REPORTS them; it decides nothing. Rupee figures that need capital are ``None``
    when capital is unreadable rather than a placeholder.
    """
    from app.services.shared_risk import selected, sizing_inputs

    def _pick(cands: list) -> dict:
        known = [c for c in cands if c.get("value") is not None]
        if not known:
            return {"value": None, "binding": [], "candidates": cands}
        low = min(c["value"] for c in known)
        return {"value": low, "binding": [c["source"] for c in known if c["value"] == low],
                "candidates": cands}

    envelope = None
    if is_live:
        from app.core.live_minimum import configured_envelope
        envelope = configured_envelope()

    # Lots per entry.
    lots = [{"source": "strategy max_lots", "value": int(cfg.max_lots)}]
    if envelope is not None and envelope.max_lots is not None:
        lots.append({"source": "live day-one envelope ("
                     + str(envelope.sources.get("max_lots", "default: one lot per entry")) + ")",
                     "value": int(envelope.max_lots)})

    # Risk per trade (rupees at the current capital).
    shared = selected(uid, "supertrend")
    risk = None
    if getattr(cfg, "risk_sizing", True) and capital > 0:
        risk_capital, risk_pct = sizing_inputs(uid, capital, float(cfg.risk_pct))
        src = ("shared risk per-trade limit" if shared and shared.per_trade_risk_inr is not None
               else f"strategy risk_pct {float(cfg.risk_pct):g}%")
        risk = {"value": round(risk_capital * risk_pct / 100, 2), "source": src,
                "pct": round(risk_pct, 4), "capital_inr": round(risk_capital, 2)}

    # Daily loss (rupees). Each is a separate breaker; the smallest trips first.
    daily = []
    pct = getattr(cfg, "max_daily_loss_pct", None)
    if pct is not None and shared and shared.max_daily_loss_inr is not None:
        daily.append({"source": "shared risk max daily loss", "basis": "realized+unrealized",
                      "value": float(shared.max_daily_loss_inr)})
    elif pct is not None:
        daily.append({"source": f"strategy max_daily_loss_pct {float(pct):g}%"
                                + ("" if capital > 0 else " (capital unreadable)"),
                      "basis": "realized+unrealized",
                      "value": round(capital * float(pct) / 100, 2) if capital > 0 else None})
    acct = live_safety.daily_loss_config(uid)
    halt = abs(float(acct.hard_halt_inr))
    if acct.enabled:
        daily.append({"source": "account daily-loss hard halt", "basis": "realized+unrealized",
                      "value": halt})
    if envelope is not None:
        budget = envelope.daily_loss_budget
        if budget is None and halt:
            budget = halt
        if budget is not None:
            daily.append({"source": "live day-one envelope ("
                          + str(envelope.sources.get(
                              "daily_loss_budget", "derived: the account's daily-loss hard halt"))
                          + ")",
                          "basis": "realized", "value": float(budget)})

    out = {"lots": _pick(lots), "daily_loss_inr": _pick(daily), "risk_per_trade_inr": risk}
    lot_v, loss_v = out["lots"], out["daily_loss_inr"]
    parts = [f"{lot_v['value']} lot(s) per entry ({' = '.join(lot_v['binding'])})"]
    if risk:
        parts.append(f"risk \u20b9{risk['value']:,.0f} per trade ({risk['source']})")
    if loss_v["value"] is not None:
        parts.append(f"daily loss -\u20b9{loss_v['value']:,.0f} ({' = '.join(loss_v['binding'])})")
    else:
        parts.append("daily loss: rupee limit shown once Zerodha funds are readable")
    out["summary"] = "Binding now: " + "; ".join(parts) + "."
    return out


async def check_live_readiness(client, uid: str) -> dict:
    """Comprehensive pre-flight health and safety diagnostic for live production trading.

    Evaluates:
      1. Broker Session: Connectivity and authentication validity (Zerodha Kite).
      2. Available Capital: F&O segment cash balance vs minimum recommended trading threshold.
      3. Registry Integrity: Verifies position store and durable journal via autoexec_preflight.
      4. Emergency Kill Switch: Checks global kill switch state.
      5. Circuit Breaker / Daily Loss: Compares realized PnL vs configured max_daily_loss_pct.
      6. Stop-Loss Mode: Checks for dual/broker stop protection ("broker" or "both").
      7. Strategy Parameters: Evaluates production hardening knobs (adx_min, time_stop_bars, etc.).
      8. Market Hours: Checks session phase and time to close.
    """
    now_ms = int(time.time() * 1000)
    cfg = state.get_effective_config(uid)
    checks: dict[str, dict] = {}
    blockers: list[str] = []
    warnings: list[str] = []

    # 1. Broker Session & Auth
    from app.services.exchanges.kite import accounts as kite_accounts, auth as kite_auth
    acct = kite_accounts.get_active(uid)
    is_live = False
    acct_label = "No Active Account"
    if acct is None:
        blockers.append("No active Kite account configured.")
        checks["broker_session"] = {
            "name": "Broker Session",
            "status": "blocked",
            "detail": "No active account found. Add or select an account in Connect tab.",
        }
    else:
        acct_label = acct.label or acct.id
        is_live = not getattr(acct, "is_paper", True)
        if not acct.has_credentials:
            blockers.append("Kite account has no API credentials.")
            checks["broker_session"] = {
                "name": "Broker Session",
                "status": "blocked",
                "detail": "API credentials missing.",
            }
        else:
            try:
                session_health = await kite_auth.ensure_session(uid, acct, force_validate=False)
                if not session_health.connected:
                    blockers.append(f"Broker session disconnected: {session_health.message}")
                    checks["broker_session"] = {
                        "name": "Broker Session",
                        "status": "blocked",
                        "detail": session_health.message,
                    }
                else:
                    checks["broker_session"] = {
                        "name": "Broker Session",
                        "status": "ok",
                        "detail": f"{'LIVE' if is_live else 'SIMULATION'} · Connected as {session_health.user_name or acct.kite_user_id or 'Authorized'}",
                        "data": {
                            "is_paper": acct.is_paper,
                            "kite_user_id": acct.kite_user_id,
                            "expires_at_ms": session_health.expires_at_ms,
                        },
                    }
            except Exception as exc:
                blockers.append(f"Broker session check failed: {exc}")
                checks["broker_session"] = {
                    "name": "Broker Session",
                    "status": "blocked",
                    "detail": str(exc),
                }

    # 2. Capital & F&O Margin
    cap = 0.0
    if client is not None:
        try:
            cap = await available_fo_capital(client)
        except Exception:
            cap = 0.0
    min_capital = MIN_LIVE_CAPITAL_INR
    if cap <= 0:
        if is_live:
            blockers.append(f"Available F&O capital is ₹{cap:.2f}. Minimum ₹{min_capital:,.0f} required for live trading.")
            checks["capital"] = {
                "name": "F&O Capital",
                "status": "blocked",
                "detail": f"Zero or unreadable capital (₹{cap:.2f}). Check Zerodha funds.",
                "data": {"available_inr": cap, "min_required": min_capital},
            }
        else:
            warnings.append(f"Simulation capital read as ₹{cap:.2f}; sizing evidence is unavailable.")
            checks["capital"] = {
                "name": "F&O Capital",
                "status": "warning",
                "detail": f"Simulation capital: ₹{cap:.2f}.",
                "data": {"available_inr": cap, "min_required": min_capital},
            }
    elif cap < min_capital:
        msg = f"Available capital ₹{cap:,.0f} is below recommended minimum ₹{min_capital:,.0f}."
        if is_live:
            warnings.append(msg)
            checks["capital"] = {
                "name": "F&O Capital",
                "status": "warning",
                "detail": msg,
                "data": {"available_inr": cap, "min_required": min_capital},
            }
        else:
            checks["capital"] = {
                "name": "F&O Capital",
                "status": "ok",
                "detail": f"₹{cap:,.0f} available.",
                "data": {"available_inr": cap, "min_required": min_capital},
            }
    else:
        checks["capital"] = {
            "name": "F&O Capital",
            "status": "ok",
            "detail": f"₹{cap:,.0f} available in F&O margin.",
            "data": {"available_inr": cap, "min_required": min_capital},
        }

    # 3. Position Registry & Durable Journal (autoexec_preflight)
    preflight_reasons = autoexec_preflight(uid)
    open_count = len([p for p in positions.open_positions(uid) if p.status in (positions.OPEN, positions.PENDING)])
    if preflight_reasons:
        for r in preflight_reasons:
            blockers.append(r)
        checks["registry"] = {
            "name": "Position Registry & Journal",
            "status": "blocked",
            "detail": "; ".join(preflight_reasons),
            "data": {"open_positions": open_count, "reasons": preflight_reasons},
        }
    else:
        checks["registry"] = {
            "name": "Position Registry & Journal",
            "status": "ok",
            "detail": f"Clear. {open_count} tracked position(s) reconciled.",
            "data": {"open_positions": open_count},
        }

    # 4. Operator master new-entry switch
    from app.core.lane_registry import LIVE_EXECUTION_ENABLED
    if LIVE_EXECUTION_ENABLED:
        checks["live_execution_floor"] = {
            "name": "Live Capital Execution",
            "status": "ok",
            "detail": "The operator master new-entry switch is enabled; account and strategy gates still apply.",
            "data": {"live_execution_enabled": True},
        }
    else:
        blockers.append(
            "New entries are halted by the operator master switch (STERLING_LIVE_EXECUTION)."
        )
        checks["live_execution_floor"] = {
            "name": "Live Capital Execution",
            "status": "blocked",
            "detail": (
                "Observation and reconciliation may use the real broker account, "
                "but the operator master switch (STERLING_LIVE_EXECUTION) is halting new entries."
            ),
            "data": {"live_execution_enabled": False},
        }

    # 5. Emergency Kill Switch
    ks = live_safety.effective_kill_switch_state()
    if ks.get("enabled"):
        reason = ks.get("reason") or "manual halt"
        blockers.append(f"Global Kill Switch is ACTIVE: {reason}")
        checks["kill_switch"] = {
            "name": "Kill Switch",
            "status": "blocked",
            "detail": f"Halted: {reason}",
            "data": ks,
        }
    else:
        checks["kill_switch"] = {
            "name": "Kill Switch",
            "status": "ok",
            "detail": "Disarmed. Release, lane, account, and strategy gates still apply.",
            "data": ks,
        }

    # 6. Circuit Breaker / Daily Loss
    day_pnl = state.daily_realized_pnl(uid)
    loss_pct = getattr(cfg, "max_daily_loss_pct", None)
    if loss_pct is None:
        msg = "No max_daily_loss_pct is configured."
        if is_live:
            blockers.append(msg + " Live automatic entry requires a daily-loss circuit breaker.")
            checks["circuit_breaker"] = {
                "name": "Daily Loss Circuit Breaker",
                "status": "blocked",
                "detail": f"Today's PnL ₹{day_pnl:,.2f}; live entry is blocked until a daily-loss cap is configured.",
                "data": {"day_pnl_inr": day_pnl, "max_daily_loss_pct": None},
            }
        else:
            warnings.append(msg)
            checks["circuit_breaker"] = {
                "name": "Daily Loss Circuit Breaker",
                "status": "warning",
                "detail": f"Today's PnL ₹{day_pnl:,.2f}; no daily-loss cap configured.",
                "data": {"day_pnl_inr": day_pnl, "max_daily_loss_pct": None},
            }
    else:
        from app.services.shared_risk import daily_loss_limit
        # No placeholder rupee figure: with unreadable capital the limit is unknown
        # (a shared-risk rupee limit is still known).
        from app.services.shared_risk import selected as _shared_selected
        _shared = _shared_selected(uid, "supertrend")
        loss_limit_inr = (daily_loss_limit(uid, cap, loss_pct)
                          if cap > 0 or (_shared and _shared.max_daily_loss_inr is not None)
                          else None)
        if loss_limit_inr is not None and day_pnl < 0 and (-day_pnl) >= loss_limit_inr:
            blockers.append(f"Daily loss limit breached: ₹{-day_pnl:,.2f} >= ₹{loss_limit_inr:,.2f} ({loss_pct}%).")
            checks["circuit_breaker"] = {
                "name": "Daily Loss Circuit Breaker",
                "status": "blocked",
                "detail": f"Halted: Realized loss ₹{-day_pnl:,.2f} reached {loss_pct}% limit.",
                "data": {"day_pnl_inr": day_pnl, "max_daily_loss_pct": loss_pct, "limit_inr": loss_limit_inr},
            }
        else:
            # With no readable capital the rupee figure is a placeholder, not 3% of anything.
            cap_text = (f"-₹{loss_limit_inr:,.0f}" if loss_limit_inr is not None
                        else "rupee amount shown once Zerodha funds are readable")
            checks["circuit_breaker"] = {
                "name": "Daily Loss Circuit Breaker",
                "status": "ok",
                "detail": f"Today's PnL ₹{day_pnl:,.2f} within {loss_pct}% cap ({cap_text}).",
                "data": {"day_pnl_inr": day_pnl, "max_daily_loss_pct": loss_pct, "limit_inr": loss_limit_inr},
            }

    # 6b. Account-level daily-loss limit. The strategy cap above is a percentage of capital;
    # the limit that actually halts ALL new entries (every strategy, via the safety
    # supervisor) is the account's own rupee hard halt, which ships at a small fixed default.
    # A stop-out that is perfectly normal at this strategy's risk setting can exceed it, so
    # the operator is told before the first trade rather than by the first halt.
    try:
        acct_loss = live_safety.daily_loss_config(uid)
        has_override = live_safety.daily_loss_customised(uid)
        acct_halt = abs(float(acct_loss.hard_halt_inr))
        risk_budget = (float(cfg.risk_pct) / 100.0) * cap if cap > 0 else 0.0
        data = {"enabled": bool(acct_loss.enabled), "hard_halt_inr": -acct_halt,
                "soft_warn_inr": float(acct_loss.soft_warn_inr), "is_account_override": has_override,
                "risk_budget_per_trade_inr": round(risk_budget, 2)}
        scan_state = scanner._users.get(uid)
        ceiling_data, ceiling_warning = _lot_ceiling_diagnostic(
            list(scan_state.rows) if scan_state else [], cfg.horizon_mode,
            cfg.max_lots, acct_halt, now_ms)
        data.update(ceiling_data)
        if ceiling_warning and acct_loss.enabled:
            warnings.append(ceiling_warning)
        if not acct_loss.enabled:
            msg = ("The account-level daily-loss halt is DISABLED; only the per-strategy cap "
                   "limits a bad day.")
            warnings.append(msg)
            checks["account_daily_loss"] = {
                "name": "Account Daily-Loss Limit", "status": "warning", "detail": msg, "data": data}
        elif risk_budget > 0 and acct_halt < risk_budget:
            msg = (f"The account daily-loss hard halt is ₹{acct_halt:,.0f}"
                   f"{'' if has_override else ' (the shipped default)'}, below one trade's risk "
                   f"budget of ₹{risk_budget:,.0f} ({cfg.risk_pct:g}% of capital): the first "
                   f"stop-out larger than that halts ALL new entries, in every strategy, for the "
                   f"rest of the day. The administrator sets the loss this user accepts in "
                   f"Administration → Users → Daily loss (PUT /api/v1/auth/users/{uid}/daily-loss).")
            warnings.append(msg)
            checks["account_daily_loss"] = {
                "name": "Account Daily-Loss Limit", "status": "warning", "detail": msg, "data": data}
        else:
            checks["account_daily_loss"] = {
                "name": "Account Daily-Loss Limit", "status": "ok",
                "detail": f"Hard halt at -₹{acct_halt:,.0f} for the day, across every strategy.",
                "data": data}
        if ceiling_warning and acct_loss.enabled:
            checks["account_daily_loss"]["status"] = "warning"
            checks["account_daily_loss"]["detail"] += " " + ceiling_warning
    except Exception as exc:  # noqa: BLE001 - an unreadable limit is itself worth saying
        warnings.append(f"The account daily-loss limit could not be read: {exc}")
        checks["account_daily_loss"] = {
            "name": "Account Daily-Loss Limit", "status": "warning",
            "detail": f"Could not be read: {exc}"}

    # 6c. The single effective limit. Every limit above blocks on its own; the trader
    # needs the one that binds first and what sets it, not four disagreeing numbers.
    try:
        eff = effective_entry_limits(uid, cfg, cap, is_live=is_live)
        checks["effective_limits"] = {
            "name": "Effective Limits", "status": "ok", "detail": eff["summary"], "data": eff}
    except Exception as exc:  # noqa: BLE001 - reporting only; never blocks
        checks["effective_limits"] = {
            "name": "Effective Limits", "status": "warning",
            "detail": f"Could not be computed: {exc}"}

    # 7. Stop Mode
    if cfg.stop_mode not in ("broker", "both"):
        msg = (
            "stop_mode is monitor-only. A process restart or feed outage can leave "
            "a position without broker-resting protection."
        )
        if is_live:
            blockers.append(msg)
            checks["stop_protection"] = {
                "name": "Stop Protection Mode",
                "status": "blocked",
                "detail": "Live entry requires broker-resting protection ('broker' or 'both').",
                "data": {"stop_mode": cfg.stop_mode},
            }
        else:
            warnings.append(msg)
            checks["stop_protection"] = {
                "name": "Stop Protection Mode",
                "status": "warning",
                "detail": "Simulation may use monitor-only; live entry requires broker protection.",
                "data": {"stop_mode": cfg.stop_mode},
            }
    else:
        checks["stop_protection"] = {
            "name": "Stop Protection Mode",
            "status": "ok",
            "detail": f"Broker-resting protection ({cfg.stop_mode}) enabled.",
            "data": {"stop_mode": cfg.stop_mode},
        }

    # 8. Production Hardening Knobs
    tuning_warnings: list[str] = []
    if cfg.adx_min is None:
        tuning_warnings.append("adx_min is None (recommend 25.0 to filter choppy false signals)")
    if getattr(cfg, "time_stop_bars", 0) <= 0:
        tuning_warnings.append("time_stop_bars is 0 (recommend 48 to curb long option theta bleed)")
    if not getattr(cfg, "wire_risk_infra", False):
        tuning_warnings.append("wire_risk_infra is False (drawdown & correlation sizing inactive)")

    if tuning_warnings:
        for w in tuning_warnings:
            warnings.append(w)
        checks["strategy_tuning"] = {
            "name": "Production Tuning",
            "status": "warning",
            "detail": "; ".join(tuning_warnings),
            "data": {"adx_min": cfg.adx_min, "time_stop_bars": cfg.time_stop_bars, "wire_risk_infra": cfg.wire_risk_infra},
        }
    else:
        checks["strategy_tuning"] = {
            "name": "Production Tuning",
            "status": "ok",
            "detail": "ADX filter (25.0), time-stop (48 bars), and risk infrastructure wired.",
            "data": {"adx_min": cfg.adx_min, "time_stop_bars": cfg.time_stop_bars, "wire_risk_infra": cfg.wire_risk_infra},
        }

    # 9. Market Hours
    market_open = is_market_open()
    phase = market_hours.session_phase()
    if not market_open:
        warnings.append(f"Market is currently closed (phase: {phase}). Orders will be blocked until market opens.")
        checks["market_hours"] = {
            "name": "Market Hours",
            "status": "warning",
            "detail": f"Closed ({phase}). Normal trading 09:15–15:30 IST.",
            "data": {"is_open": False, "phase": phase},
        }
    else:
        checks["market_hours"] = {
            "name": "Market Hours",
            "status": "ok",
            "detail": f"Continuous trading ({phase}).",
            "data": {"is_open": True, "phase": phase},
        }

    ready = len(blockers) == 0
    return {
        "ready_for_live": ready,
        "is_live_account": is_live,
        "account_label": acct_label,
        "checks": checks,
        "blockers": blockers,
        "warnings": warnings,
        "timestamp_ms": now_ms,
    }


#: (key, operator label, module exposing ``flatten_all``, position registry module,
#:  operator hint when the strategy cannot be flattened from here)
_OTHER_STRATEGIES = (
    ("snapback", "Snapback", "app.services.snapback_live_exits",
     "app.services.snapback_live_positions", "close it from the Snapback panel"),
    ("gamma", "Gamma", "app.services.gamma_move_runner",
     "app.services.gamma_move_positions", "close it from the Gamma panel"),
    ("price_rules", "Price Rules", "app.services.price_rules",
     "app.services.price_rules_store", "close it from the Price Rules panel"),
)


async def _flatten_other_strategies(client, uid: str, *, reason: str) -> list[dict]:
    """Ask Snapback and Gamma to flatten through their own canonical exits.

    Each strategy runs alone in its own try/except so one failure never stops the
    next. Returns one ``{"strategy", "label", "closed", "failed", "skipped",
    "error"}`` row per strategy. A strategy that exposes no ``flatten_all`` is
    reported by name only if it still holds open positions.
    """
    import importlib

    rows: list[dict] = []
    for key, label, module_path, registry_path, hint in _OTHER_STRATEGIES:
        row = {"strategy": key, "label": label, "closed": 0, "failed": [],
               "skipped": [], "error": ""}
        try:
            flatten = getattr(importlib.import_module(module_path), "flatten_all", None)
            if callable(flatten):
                out = await flatten(uid, client, reason=reason)
                if not isinstance(out, dict):
                    raise RuntimeError("flatten_all returned an unreadable result")
                row["closed"] = int(out.get("closed") or 0)
                row["failed"] = [str(x) for x in (out.get("failed") or [])]
                row["skipped"] = [str(x) for x in (out.get("skipped") or [])]
            else:
                held = [str(getattr(p, "symbol", "") or getattr(p, "option_symbol", "")
                            or "position")
                        for p in importlib.import_module(registry_path).open_positions(uid)]
                if held:
                    row["failed"] = [f"{sym} ({hint})" for sym in held]
        except Exception as exc:  # noqa: BLE001
            row["error"] = f"{type(exc).__name__}: {exc}"
            state.log(uid, "order_failed", f"Emergency flatten of {label} failed: {row['error']}")
            log.error("emergency flatten of %s failed for %s", key, uid, exc_info=True)
        rows.append(row)
    return rows


def _split_skipped(skipped: list) -> tuple[list, list]:
    """``(in_progress, unresolved)`` from a strategy's ``skipped`` notes.

    A skip is NOT a flatten. Gamma's "already closed" is the one that is genuinely done and
    counts nowhere. "an exit is already in progress" is an exit another path submitted: it
    awaits broker confirmation. Everything else (Snapback's ``market_closed``,
    ``other_account``, an entry that may exist at the broker, ...) left exposure or a
    possibly-live order untouched and is unresolved operator work.
    """
    in_progress: list = []
    unresolved: list = []
    for note in skipped:
        text = str(note).lower()
        if "already closed" in text:
            continue
        if "exit is already in progress" in text:
            in_progress.append(str(note))
        else:
            unresolved.append(str(note))
    return in_progress, unresolved


def _other_strategy_note(row: dict) -> str:
    parts = []
    if row["closed"]:
        parts.append(f"{row['closed']} closed")
    if row["failed"]:
        parts.append("could not close " + ", ".join(row["failed"]))
    if row["skipped"]:
        parts.append("skipped " + ", ".join(row["skipped"]))
    if row["error"]:
        parts.append(f"error {row['error']}")
    return f"{row['label']}: " + ("; ".join(parts) if parts else "nothing open")


async def emergency_square_off_all(client, uid: str, *, reason: str = "emergency_square_off") -> dict:
    """Request emergency exits without confusing an order ACK with a filled exit.

    Covers every strategy on the account: Supertrend here, then Snapback and Gamma
    through their own ``flatten_all``.

    The position monitor owns cleanup of the tick subscription and auto-open
    guard once a broker fill or broker-flat reconciliation is confirmed. Never
    release either here: an order can be rejected, ambiguous, partially filled,
    or merely acknowledged while exposure remains open.
    """
    open_pos = [p for p in positions.open_positions(uid)
                if p.status in (positions.OPEN, positions.PENDING)]
    results: list[dict] = []
    confirmed_closed = 0
    submitted = 0
    failed = 0

    state.log(uid, "info", f"🚨 Emergency square-off initiated for {len(open_pos)} open position(s)")

    for p in open_pos:
        key = f"{p.exchange}:{p.symbol}"
        ltp = float(p.stop_premium or p.fill_price or 1.0)
        if client is not None:
            try:
                q = await client.get_ltp([key])
                if q and key in q and q[key].get("last_price"):
                    ltp = float(q[key]["last_price"])
            except Exception as exc:
                log.debug("ltp fetch fallback for %s: %s", key, exc)

        try:
            acknowledged = await monitor._exit_position(
                client, uid, p, ltp, price_stop_exit=False, forced=True,
                reason="emergency_square_off",
            )
            current = positions.get(uid, p.symbol)
            if current is not None and current.status == positions.CLOSED:
                # A confirmed postback or broker-flat reconciliation can race
                # this call; do not count the stale input snapshot as still open.
                confirmed_closed += 1
                results.append({"symbol": p.symbol, "status": "confirmed_closed", "price": ltp})
            elif acknowledged:
                submitted += 1
                results.append({
                    "symbol": p.symbol,
                    "status": "submitted_awaiting_fill",
                    "detail": "Broker accepted exit request; exposure is not yet confirmed closed",
                })
            else:
                failed += 1
                results.append({
                    "symbol": p.symbol,
                    "status": "failed_or_unknown",
                    "detail": "Exit rejected, in flight, or pending broker reconciliation",
                })
        except Exception as exc:
            failed += 1
            results.append({"symbol": p.symbol, "status": "error", "detail": str(exc)})
            state.log(uid, "order_failed", f"Emergency square-off failed for {p.symbol}: {exc}")

        # IMPORTANT: no clear_auto_open/unsubscribe here. The position remains
        # protected and monitored until monitor.on_order_update() or the
        # broker-flat reconciliation confirms the final close.

    total_count = len(open_pos)
    others = await _flatten_other_strategies(client, uid, reason=reason)
    other_notes = [_other_strategy_note(r) for r in others
                   if r["closed"] or r["failed"] or r["skipped"] or r["error"]]
    skipped_unresolved = 0
    for r in others:
        r_failed = len(r["failed"]) + (1 if r["error"] and not r["failed"] else 0)
        in_progress, unresolved = _split_skipped(r["skipped"])
        confirmed_closed += r["closed"]
        failed += r_failed + len(unresolved)
        submitted += len(in_progress)
        skipped_unresolved += len(unresolved)
        total_count += r["closed"] + r_failed + len(unresolved) + len(in_progress)
        if r["closed"] or r_failed or r["skipped"]:
            results.append({
                "strategy": r["strategy"], "status": (
                    "failed_or_unknown" if (r_failed or unresolved)
                    else "submitted_awaiting_fill" if in_progress
                    else "confirmed_closed"),
                "closed": r["closed"], "failed": r["failed"], "skipped": r["skipped"],
                "detail": _other_strategy_note(r),
            })

    status = (
        "EXIT_RECONCILIATION_REQUIRED" if failed
        else "PENDING_BROKER_CONFIRMATION" if submitted
        else "ok"
    )
    state.log(
        uid, "info",
        f"🚨 Emergency square-off requests: {confirmed_closed} confirmed flat, "
        f"{submitted} submitted awaiting fill, {failed} failed/unknown"
        + (f" ({skipped_unresolved} skipped without an exit)" if skipped_unresolved else ""),
    )
    message = (
        f"Emergency square-off: {confirmed_closed} confirmed flat, "
        f"{submitted} submitted awaiting broker fill, "
        f"{failed} failed or unresolved of {total_count} position(s)"
        + (f" ({skipped_unresolved} skipped without an exit)" if skipped_unresolved else "")
    )
    if other_notes:
        message += ". " + ". ".join(other_notes)
    return {
        "status": status,
        "message": message,
        "other_strategies": ". ".join(other_notes),
        "positions_count": total_count,
        "squared_off": confirmed_closed,
        "submitted_awaiting_fill": submitted,
        "failed": failed,
        "skipped_unresolved": skipped_unresolved,
        "details": results,
    }


async def emergency_halt(client, uid: str, reason: str = "Operator Emergency Halt") -> dict:
    """Simultaneously engage the global kill switch and square off all open positions."""
    import time
    degraded = False
    try:
        live_safety.set_kill_switch(True, reason=reason, uid=uid, reason_code="EMERGENCY_HALT")
    except Exception as exc:
        log.warning("Kill switch persistence failed during emergency halt: %s; retaining in-memory halt and proceeding to square-off", exc)
        live_safety._KILL_SWITCH.update({"enabled": True, "reason": reason, "set_ts_ms": int(time.time() * 1000)})
        degraded = True

    cfg = state.get_effective_config(uid)
    if cfg.auto_execute:
        state.set_config(uid, cfg.model_copy(update={"auto_execute": False}))
    square_off_res = await emergency_square_off_all(client, uid, reason="emergency_halt")
    pending = int(square_off_res.get("submitted_awaiting_fill", 0))
    unresolved = int(square_off_res.get("failed", 0))
    confirmed = int(square_off_res.get("squared_off", 0))
    state.log(
        uid, "kill_switch",
        f"🚨 EMERGENCY HALT engaged: {reason}. Auto-execute disabled. "
        f"{confirmed} confirmed flat, {pending} awaiting broker fill, "
        f"{unresolved} failed/unknown.",
    )
    return {
        "status": (
            "DEGRADED_EMERGENCY_HALT" if degraded
            else "EXIT_RECONCILIATION_REQUIRED" if (pending or unresolved)
            else "ok"
        ),
        "message": (
            f"Emergency halt engaged (degraded={degraded}): Kill switch ON; "
            f"{confirmed} confirmed flat, {pending} awaiting fill, "
            f"{unresolved} failed/unknown."
            + (f" {square_off_res['other_strategies']}." if square_off_res.get("other_strategies") else "")
        ),
        "kill_switch": live_safety.effective_kill_switch_state(),
        "square_off": square_off_res,
        "degraded": degraded,
    }
