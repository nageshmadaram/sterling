"""Recover durable live entries and protect only broker-confirmed holdings.

Broker observations are journaled before projection. Recovery repeats projection,
never submission. An uncertain initial GTT request requires reconciliation, not a
second trigger. A signed ledger settles fills and costs. Live scale-ins stay blocked:
that is a protection question, not an accounting one.
"""
from __future__ import annotations

import asyncio
import inspect
import time
from dataclasses import fields
from datetime import datetime, timedelta, timezone

from app.core.logging import get_logger
from app.core.quantities import exact_quantity
from app.services.kite_engine import execution_lease, fill_ledger
from app.services.kite_engine import lifecycle_alerts as _alerts
from app.services.kite_engine import order_journal as journal, positions, state
from app.services import trade_journal_adapters as _journal
from app.services.simulation.seam import is_live_like as _live_like

log = get_logger(__name__)

_locks: dict[tuple[str, str], asyncio.Lock] = {}


def _ident(p) -> str:
    """What makes this holding distinct from an earlier one in the same contract."""
    return str(getattr(p, "order_id", "") or getattr(p, "opened_ms", "") or "")


def account_id(client) -> str:
    value = str(getattr(client, "_account_id", "") or "")
    if not value:
        raise ValueError("live_account_identity_missing")
    return value


def _intent_product(intent) -> str:
    # Older Sterling Kite intents omitted product because their contract was
    # NRML. Explicitly unknown values are not that historical default.
    product = positions.broker_product(intent.payload.get("product", "NRML"))
    if not product:
        raise ValueError("journal_product_identity_unknown")
    return product


def register_pending(intent, order_id: str) -> positions.OpenPosition:
    """Idempotent projection of an accepted entry; ACK carries zero filled qty."""
    product = _intent_product(intent)
    prior = positions.get(intent.uid, intent.symbol)
    if prior and prior.order_id == order_id and prior.account_id == intent.account_id:
        if prior.exchange != intent.exchange or positions.broker_product(prior.product) != product:
            raise ValueError("position_journal_identity_mismatch")
        return prior
    if prior and prior.opened_ms > intent.created_ms:
        raise ValueError("position_journal_generation_mismatch")
    if prior and prior.status in (positions.OPEN, positions.PENDING):
        raise ValueError("live_scale_in_or_account_collision")
    if prior and (prior.gtt_id or prior.protection_pending):
        raise ValueError("previous_position_protection_unresolved")
    allowed = {f.name for f in fields(positions.OpenPosition)}
    payload = {k: v for k, v in intent.payload.items() if k in allowed}
    payload.update(uid=intent.uid, account_id=intent.account_id, product=product,
                   symbol=intent.symbol, exchange=intent.exchange, qty=0,
                   order_id=order_id, entry_requested_qty=intent.quantity,
                   entry_pending=True, status=positions.PENDING, qty_by_order={})
    p = positions.register(positions.OpenPosition(**payload))
    positions.persist_strict(intent.uid)
    if p.guard_key:
        state.mark_auto_open(intent.uid, p.guard_key)
    return p


async def _protect(client, p) -> None:
    from app.services.exchanges.kite import constants as K, ticker_manager
    from app.services.kite_engine import protective_stop as stops

    if p.qty <= 0 or p.status != positions.OPEN:
        return
    if p.token:
        try:
            subscription = await ticker_manager.subscribe(
                p.uid, [p.token], mode=K.MODE_LTP,
                owner=ticker_manager.protection_owner(p.symbol),
            )
            if not isinstance(subscription, dict) or subscription.get("ok") is not True:
                raise RuntimeError(f"ticker_subscription_refused:{subscription!r}")
        except Exception:
            state.log(p.uid, "order_failed", f"{p.symbol}: live tick subscription unavailable")
    if p.stop_mode not in {"broker", "both"} or p.stop_premium <= 0:
        return
    if p.protection_pending:
        return  # prior placement could have succeeded; do not create a rival stop
    if str(getattr(p, "exit_order_id", "") or ""):
        # An exit SELL is working, or its outcome is unknown. The exit cancelled the old stop
        # to make room for itself; a stop armed now fires on top of it and sells twice. The
        # exit's own terminal path (rejected/cancelled postback, resolve_resting_exit) clears
        # the claim first and re-arms from there.
        return
    account_id = str(getattr(p, "account_id", "") or "")
    if account_id and _unsettled_exit_exists(p.uid, account_id, p.symbol, p.exchange):
        return  # canonical exit may be live before the registry claim is projected
    if not account_id:
        await _place_protection(client, p)   # paper: no broker to race for
        return
    # Two processes placing a stop for one position leaves TWO live triggers, and
    # the second one sells an option we no longer own the moment it fires.
    try:
        with execution_lease.guard(execution_lease.PROTECTION, account_id=account_id,
                                   uid=p.uid, symbol=p.symbol) as token:
            if token is None:
                state.log(p.uid, "info",
                          f"{p.symbol}: another engine process is arming protection; "
                          f"not placing a second trigger")
                return
            await _place_protection(client, p, lease_token=token)
    except Exception as exc:  # noqa: BLE001
        state.log(p.uid, "order_failed",
                  f"{p.symbol}: protection ownership cannot be established ({exc}); "
                  f"no trigger sent")
        _halt_new_entries_after_protection_failure(
            client, p, f"protection ownership unavailable: {exc}"
        )


class _PlaceGttRecorder:
    """Pass-through broker client that remembers why ``place_gtt`` raised.

    ``place_stop`` reports only "no id", which covers both a request the broker
    refused (nothing exists) and one whose answer was lost (something may exist).
    The two need opposite handling, so the cause is read from the exception itself.
    """

    def __init__(self, client) -> None:
        self._client = client
        self.error = None

    def __getattr__(self, name):
        return getattr(self._client, name)

    async def place_gtt(self, **kwargs):
        try:
            return await self._client.place_gtt(**kwargs)
        except Exception as exc:  # noqa: BLE001
            self.error = exc
            raise


def _is_definitive_refusal(exc: BaseException) -> bool:
    """True when ``exc`` proves a GTT placement created NOTHING at the broker.

    The broker-write guard refused before the call left this process, the request
    never reached the wire (connect / pool failures), or Kite answered with a 4xx.
    A read timeout, a 5xx or any other transport error proves nothing: the trigger
    may exist, so the outcome stays UNKNOWN and the position stays fenced.
    """
    if isinstance(exc, PermissionError):
        return True
    try:
        import httpx

        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)):
            return True
    except Exception:  # noqa: BLE001
        pass
    from app.services.exchanges.kite.errors import KiteError

    if isinstance(exc, KiteError):
        try:
            return 400 <= int(exc.status_code or 0) < 500
        except (TypeError, ValueError):
            return False
    return False


def _halt_new_entries_after_protection_failure(client, p, reason: str) -> None:
    """Block every strategy from adding risk while a live holding lacks broker protection.

    SuperTrend's own preflight already refuses another SuperTrend entry when a
    confirmed position has no GTT. That is not enough: Gamma-Unwind or Snapback
    must not add exposure on top of the same unprotected account. The shared
    live-safety stop is therefore engaged at the moment protection becomes
    unavailable. It never blocks exits, protection repair or reconciliation.

    A virtual (Simulation) client halts only its own tenant, through the same helper
    every other lifecycle site uses; the instant paper client has no broker to protect.
    """
    if not _live_like(client):
        return
    try:
        from app.services.simulation.halt import engage_kill_switch

        engage_kill_switch(
            p.uid,
            f"SuperTrend broker protection unavailable for {p.symbol}: {reason}",
        )
    except Exception as exc:  # noqa: BLE001
        state.log(
            p.uid,
            "order_failed",
            f"{p.symbol}: failed to persist global entry halt after protection failure ({exc})",
        )


def _protection_snapshot(p) -> tuple:
    """Broker request identity, including pending and exit state."""
    return (p.uid, p.account_id, p.symbol, p.exchange, positions.broker_product(p.product),
            p.order_id, p.opened_ms, p.status, p.gtt_id, p.qty, p.direction,
            p.stop_premium, p.target_premium, p.stop_mode, p.exit_order_id,
            p.protection_pending, p.protection_pending_ms)


def _protection_current(p, expected) -> bool:
    return positions.get(p.uid, p.symbol) is p and _protection_snapshot(p) == expected


async def _place_protection(client, p, *, lease_token=None, reference_price=None, previous_stop=None) -> None:
    """Arm or resize the broker trigger. Caller owns the protection lease."""
    from app.services.kite_engine import protective_stop as stops

    product = positions.broker_product(p.product)
    if not product:
        state.log(p.uid, "order_failed", f"{p.symbol}: protection product identity unknown; no trigger sent")
        return

    if (client is None or p.status != positions.OPEN or p.qty <= 0
            or p.exit_order_id or (p.account_id and account_id(client) != p.account_id)):
        return
    generation = (p.account_id, p.order_id, p.opened_ms, p.exchange, product)
    requested = _protection_snapshot(p)

    def check_lease():
        if p.account_id:
            positions.verify_current(p.uid)
            if not execution_lease.renew(execution_lease.PROTECTION, account_id=p.account_id,
                                         uid=p.uid, symbol=p.symbol, owner=lease_token):
                raise RuntimeError("protection_lease_expired")
    def check_request(expected):
        check_lease()
        if (not _protection_current(p, expected) or p.exit_order_id
                or (p.account_id and _unsettled_exit_exists(p.uid, p.account_id, p.symbol, p.exchange))):
            raise RuntimeError("protection_request_stale")

    check_request(requested)
    ref_last_price = float(reference_price if reference_price is not None else
                           getattr(p, "current_price", None) or p.fill_price or p.entry_premium or 0.0)

    kwargs = dict(
        tradingsymbol=p.symbol,
        exchange=p.exchange,
        qty=p.qty,
        trigger_premium=p.stop_premium,
        last_price=ref_last_price,
        direction=p.direction,
        target_premium=p.target_premium,
        product=product,
    )
    from app.services.snapback_family_mode import (
        INTENT_PROTECT,
        canonical_broker_capability,
    )

    with canonical_broker_capability(
        f"protect:{p.account_id or 'paper'}:{p.symbol}",
        intent=INTENT_PROTECT,
    ):
        if p.gtt_id:
            # Persist uncertainty before a MODIFY can leave the process. A
            # failed halt write or a crash cannot leave the old row "healthy".
            p.protection_pending = True
            p.protection_pending_ms = int(time.time() * 1000)
            positions.persist_strict(p.uid)
            submitted = _protection_snapshot(p)
            check_request(submitted)
            moved = await stops.move_stop(client, trigger_id=p.gtt_id,
                                          before_submit=lambda: check_request(submitted), **kwargs)
            check_request(submitted)
            if moved is not True:
                p.protection_pending = True
                positions.persist_strict(p.uid)
                _alerts.emit(
                    p.uid,
                    dedupe_key=(
                        f"supertrend:protection-failed:{p.symbol}:{_ident(p)}:{int(p.gtt_id)}:"
                        f"{float(p.stop_premium):.2f}:{int(p.qty)}"
                    ),
                    event_type="PROTECTION FAILED",
                    title=p.symbol,
                    detail=_alerts.build_detail(
                        **_alerts.stop_fields(p), qty=p.qty, tsl_from=previous_stop,
                        reason=(f"Broker GTT #{int(p.gtt_id)} update not confirmed; "
                                "new entries must remain halted")),
                    severity="CRITICAL",
                )
            else:
                p.protection_pending = False
                p.protection_pending_ms = 0
                positions.persist_strict(p.uid)
                _alerts.emit(
                    p.uid,
                    dedupe_key=(
                        f"supertrend:protection:{p.symbol}:{_ident(p)}:{int(p.gtt_id)}:"
                        f"{float(p.stop_premium):.2f}:{int(p.qty)}"
                    ),
                    # A modify of a resting trigger is a re-sync (quantity resize or
                    # recovery), not a stop move: the stop alert is "TSL UPDATED".
                    event_type="PROTECTION SYNCED",
                    title=p.symbol,
                    detail=_alerts.build_detail(
                        **_alerts.stop_fields(p), qty=p.qty,
                        notes=[f"GTT #{int(p.gtt_id)}"]),
                )
            return
        submitted = None

        def record_submission():
            nonlocal submitted
            check_request(requested)
            p.protection_pending = True
            p.protection_pending_ms = int(time.time() * 1000)
            positions.persist_strict(p.uid)  # durable before the broker write
            submitted = _protection_snapshot(p)
            check_request(submitted)

        recorder = _PlaceGttRecorder(client)
        gid = await stops.place_stop(recorder, **kwargs, before_submit=record_submission)
        try:
            check_request(submitted if submitted is not None else requested)
            if gid and submitted is None:
                raise RuntimeError("protection_ack_without_durable_submission")
        except RuntimeError:
            # A known late id may still act. Keep it attached only to the
            # same position generation; never call a stale acknowledgement healthy.
            try:
                check_lease()
                if (gid and submitted is not None and positions.get(p.uid, p.symbol) is p
                        and not p.gtt_id and generation == (p.account_id, p.order_id,
                            p.opened_ms, p.exchange, positions.broker_product(p.product))):
                    p.gtt_id = int(gid)
                    p.protection_pending = True
                    p.protection_pending_ms = p.protection_pending_ms or int(time.time() * 1000)
                    positions.persist_strict(p.uid)
            finally:
                _halt_new_entries_after_protection_failure(client, p, "stale protection acknowledgement")
            raise
        if not gid and recorder.error is not None and _is_definitive_refusal(recorder.error):
            # The broker provably created nothing (a 4xx, or the request never left
            # this process): there is no unknown outcome to protect against, and a
            # latched flag would block every exit and every retry for good.
            p.protection_pending = False
            p.protection_pending_ms = 0
            positions.persist_strict(p.uid)
        if gid:
            p.gtt_id = int(gid)
            p.protection_pending = False
            p.protection_pending_ms = 0
            positions.persist_strict(p.uid)
            _journal.st_protection(p.uid, p)
            _alerts.emit(
                p.uid,
                dedupe_key=(
                    f"supertrend:protection:{p.symbol}:{_ident(p)}:{int(p.gtt_id)}:"
                    f"{float(p.stop_premium):.2f}:{int(p.qty)}"
                ),
                event_type="SL ARMED",
                title=p.symbol,
                detail=_alerts.build_detail(
                    **_alerts.stop_fields(p), qty=p.qty, notes=[f"GTT #{int(p.gtt_id)}"]),
            )
        else:
            state.log(p.uid, "order_failed", f"{p.symbol}: broker protection unavailable; reconcile before retry")
            _halt_new_entries_after_protection_failure(
                client,
                p,
                "initial protective GTT was not confirmed",
            )
            _alerts.emit(
                p.uid,
                dedupe_key=(
                    f"supertrend:protection-uncertain:{p.symbol}:{_ident(p)}:"
                    f"{float(p.stop_premium):.2f}:{int(p.qty)}"
                ),
                event_type="PROTECTION UNCERTAIN" if p.protection_pending else "PROTECTION FAILED",
                title=p.symbol,
                detail=_alerts.build_detail(
                    **_alerts.stop_fields(p), qty=p.qty,
                    reason="Broker protection unavailable; reconciliation required"),
                severity="CRITICAL",
            )


async def tighten_protection(client, p, new_stop: float) -> bool:
    """Ratchet a known trigger through the same authority as placement and recovery.

    A desired stop and the uncertainty fence are persisted together. A failed
    modify leaves reconciliation pending, not a claim that the new level is live.
    No unknown trigger is adopted and no replacement is placed by this path.
    """
    from contextlib import nullcontext
    from math import isfinite

    if (client is None or not isfinite(new_stop) or new_stop <= 0
            or not p.gtt_id or p.status != positions.OPEN or p.qty <= 0
            or p.protection_pending or p.exit_order_id):
        return False
    if _live_like(client) and not p.account_id:
        return False
    if p.account_id and str(getattr(client, "_account_id", "")) != p.account_id:
        return False
    lease = (execution_lease.guard(execution_lease.PROTECTION, account_id=p.account_id,
                                   uid=p.uid, symbol=p.symbol) if p.account_id
             else nullcontext("paper"))
    try:
        with lease as token:
            if token is None:
                return False
            if p.account_id:
                positions.verify_current(p.uid)
                if (_unsettled_exit_exists(p.uid, p.account_id, p.symbol, p.exchange)
                        or not execution_lease.renew(execution_lease.PROTECTION,
                            account_id=p.account_id, uid=p.uid, symbol=p.symbol, owner=token)):
                    return False
            if (positions.get(p.uid, p.symbol) is not p or p.status != positions.OPEN
                    or p.exit_order_id or p.protection_pending or not p.gtt_id
                    or p.qty <= 0 or not positions.broker_product(p.product)):
                return False
            if not (new_stop < p.stop_premium if p.direction == "short"
                    else new_stop > p.stop_premium):
                return False
            previous_stop = p.stop_premium
            p.stop_premium = float(new_stop)
            p.protection_pending = True
            p.protection_pending_ms = int(time.time() * 1000)
            positions.persist_strict(p.uid)
            # Paper transport uses the caller's quote as reference; real
            # transport always obtains its own fresh quote before sending.
            ref = None
            if not _live_like(client):
                key = f"{p.exchange}:{p.symbol}"
                quotes = await client.get_ltp([key])
                ref = float((quotes.get(key) or {}).get("last_price") or 0)
                if not isfinite(ref) or ref <= 0:
                    return False
            await _place_protection(client, p, lease_token=token if p.account_id else None,
                                    reference_price=ref, previous_stop=previous_stop)
            return (positions.get(p.uid, p.symbol) is p and p.status == positions.OPEN
                    and p.stop_premium == new_stop and bool(p.gtt_id)
                    and not p.protection_pending and not p.exit_order_id)
    except Exception as exc:
        state.log(p.uid, "order_failed", f"{p.symbol}: trail reconciliation required ({exc})")
        _halt_new_entries_after_protection_failure(client, p, "trail update unconfirmed")
        return False


def exchange_ms(order: dict) -> int:
    """Epoch ms the EXCHANGE stamped on this event, or 0 when it did not.

    The ledger replays increments in exchange order, so a real timestamp is what
    lets a late event land in its true place. 0 means "unknown" and must stay 0 —
    substituting arrival time here would look like ordering information and
    silently defeat the replay.
    """
    from app.services.exchanges.kite.client import _parse_kite_ts
    raw = order.get("exchange_timestamp") or order.get("exchange_update_timestamp")
    if not raw:
        return 0
    try:
        return int(_parse_kite_ts(raw))
    except Exception as exc:  # noqa: BLE001
        log.debug("suppressed exchange timestamp parse: %s", exc)
        return 0


async def _settle_order_charge_quote(client, *, uid: str, aid: str, symbol: str,
                                    exchange: str, order_id: str, order: dict):
    """One order-scoped broker cost quote, not a contract note or cash debit."""
    import math
    if client is None or not _live_like(client) or account_id(client) != aid:
        return None
    charges = getattr(client, "order_charges", None)
    if not callable(charges):
        return None
    qty = exact_quantity(order.get("filled_quantity"))
    price = float(order.get("average_price") or 0)
    if not qty or not math.isfinite(price) or price <= 0:
        return None
    req = {
        "order_id": order_id, "exchange": exchange, "tradingsymbol": symbol,
        "transaction_type": str(order.get("transaction_type") or "").upper(),
        "variety": str(order.get("variety") or "regular"),
        "product": str(order.get("product") or "NRML"),
        "order_type": str(order.get("order_type") or "MARKET"),
        "quantity": qty, "average_price": price,
    }
    if req["transaction_type"] not in ("BUY", "SELL") or not positions.broker_product(req["product"]):
        return None
    generation = str(getattr(client, "_account_generation", "") or "")
    rows = await charges([req])
    if (account_id(client) != aid or str(getattr(client, "_account_generation", "") or "") != generation
            or not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)):
        return None
    row = rows[0]
    for key in ("order_id", "exchange", "tradingsymbol", "transaction_type", "product"):
        if key in row and str(row[key]) != str(req[key]):
            return None
    if "quantity" in row and exact_quantity(row["quantity"]) != qty:
        return None
    if "average_price" in row and float(row["average_price"]) != price:
        return None
    raw_total = row["charges"]["total"]
    if type(raw_total) not in (int, float) or not math.isfinite(raw_total) or raw_total < 0:
        return None
    total = float(raw_total)
    inv = fill_ledger.apply_fees(account_id=aid, uid=uid, symbol=symbol, order_id=order_id,
                                 fees=total, source="broker", expected_quantity=qty)
    return total if inv is not None else None


async def apply_broker_charges(client, uid: str, p,
                                order_id: str, order: dict) -> None:
    """Ask the broker what this order actually cost and record it against the fills.

    Realized PnL is gross of costs until this lands, so it reads better than the
    truth — the direction that delays the daily-loss breaker rather than tripping
    it early. Best effort: charges are computed after the fact and a failure here
    must not disturb an exit that has already happened. ``Inventory.fees_complete``
    is what says whether the figure is net.
    """
    try:
        total = await _settle_order_charge_quote(
            client, uid=uid, aid=p.account_id, symbol=p.symbol, exchange=p.exchange,
            order_id=order_id, order=order)
        if total is not None:
            _journal.st_charges(uid, p, order_id, total, str(order_id) == str(p.order_id))
    except Exception as exc:  # noqa: BLE001
        state.log(uid, "info", f"{p.symbol}: broker charge quote for #{order_id} unavailable ({exc})")


async def _recover_missing_charges(client, uid: str, aid: str) -> None:
    """Retry canonical terminal cost quotes independently of position projection."""
    if not _live_like(client) or not callable(getattr(client, "order_charges", None)):
        return
    for intent in journal.pending_charge_quotes(uid, aid):
        try:
            raw = journal.durable_projection_evidence(intent.intent_key, require_pending=False)
            if raw is None or positions.broker_product(raw.get("product")) != _intent_product(intent):
                continue
            await _settle_order_charge_quote(client, uid=uid, aid=aid, symbol=intent.symbol,
                exchange=intent.exchange, order_id=intent.order_id, order=raw)
        except Exception as exc:
            state.log(uid, "info", f"{intent.symbol}: deferred charge quote unavailable ({exc})")


def _record_canonical_close(p, client) -> bool:
    """Record full-generation gross return only from attributed signed increments."""
    import math
    if not p.calibration_close_event or p.qty != 0 or p.status != positions.CLOSED:
        return False
    if not p.order_id or set(p.qty_by_order) != {p.order_id} or not p.exit_fills:
        return False
    entry_qty = p.qty_by_order[p.order_id]
    if entry_qty <= 0 or sum(p.exit_fills.values()) != entry_qty:
        return False
    increments = fill_ledger.increments(p.uid, account_id=p.account_id, symbol=p.symbol)
    expected = {p.order_id: entry_qty, **p.exit_fills}
    if p.order_id in p.exit_fills:
        return False
    values = {}
    direction = 1 if p.direction == "long" else -1 if p.direction == "short" else 0
    if not direction:
        return False
    for oid, qty in expected.items():
        rows = [r for r in increments if r["order_id"] == oid]
        sign = direction if oid == p.order_id else -direction
        if (not rows or any(r["exchange"] != p.exchange or r["signed_quantity"] * sign <= 0 for r in rows)
                or sum(r["signed_quantity"] for r in rows) != qty * sign):
            return False
        value = math.fsum(abs(r["signed_quantity"]) * r["price"] for r in rows)
        if not math.isfinite(value) or value <= 0:
            return False
        values[oid] = value
    entry = values[p.order_id]
    exit_value = math.fsum(values[oid] for oid in p.exit_fills)
    pnl_pct = direction * (exit_value - entry) / entry * 100.0
    provider = positions._calibration_provider()
    entry_intent = journal.find(uid=p.uid, account_id=p.account_id, order_id=p.order_id)
    if entry_intent is None or entry_intent.strategy_id != "sterling-kite" or entry_intent.symbol != p.symbol or entry_intent.exchange != p.exchange:
        return False
    mode = entry_intent.payload.get("calibration_mode")
    if mode is None:
        # Older canonical rows remain explicitly unscoped; never relabel them
        # based on today's transport or a user-selected workspace.
        return bool(provider.record_trade_once(p.calibration_close_event, pnl_pct,
                                               str(p.vehicle or "unknown")))
    from app.services.calibration import canonical_calibration_mode
    if mode != canonical_calibration_mode(client, p.uid, p.account_id):
        return False
    return bool(provider.record_scoped_trade_once(
        p.calibration_close_event, pnl_pct, str(p.vehicle or "unknown"),
        uid=p.uid, account_id=p.account_id, mode=mode,
        generation_id=entry_intent.generation_id))


def _book_entry(uid: str, account_id: str, intent, order: dict) -> bool:
    """Record the journal's confirmed entry quantity/value in the signed ledger.

    The journal already holds the broker's cumulative figures and rejects older
    or contradictory evidence, so it is the right thing to forward: the ledger
    derives the increment itself and is safe to call again on every replay.

    False means the cost basis did NOT reach the ledger. That is not cosmetic:
    every later exit for this holding then settles on the legacy accumulator, so
    the caller flags the position rather than letting it look accounted for.
    """
    if intent.filled_quantity <= 0 or intent.filled_value <= 0 or not intent.order_id:
        return True
    try:
        applied = fill_ledger.record(
            account_id=account_id, uid=uid, symbol=intent.symbol,
            exchange=intent.exchange, side=intent.side.upper(),
            order_id=intent.order_id, cumulative_quantity=intent.filled_quantity,
            cumulative_value=intent.filled_value, source="entry",
            lot_size=int(intent.payload.get("lot_size") or 0),
            exchange_ts_ms=exchange_ms(order))
    except Exception as exc:  # noqa: BLE001
        state.log(uid, "order_failed",
                  f"{intent.symbol}: entry fill could not be booked to the ledger "
                  f"({exc}); cost basis needs reconciliation")
        return False
    if applied.reconciliation_required or applied.reason == "older_cumulative":
        state.log(uid, "order_failed",
                  f"{intent.symbol}: contradictory or stale entry fill evidence "
                  f"({applied.inventory.reconciliation_reason})")
        return False
    return True


def _book_exit(uid: str, account_id: str, intent, order: dict) -> bool:
    """Record the journal's confirmed exit quantity/value in the signed ledger."""
    if intent.filled_quantity <= 0 or intent.filled_value <= 0 or not intent.order_id:
        return True
    try:
        applied = fill_ledger.record(
            account_id=account_id, uid=uid, symbol=intent.symbol,
            exchange=intent.exchange, side=intent.side.upper(),
            order_id=intent.order_id, cumulative_quantity=intent.filled_quantity,
            cumulative_value=intent.filled_value, source="exit",
            lot_size=int(intent.payload.get("lot_size") or 0),
            exchange_ts_ms=exchange_ms(order), reduce_only=True)
    except Exception as exc:  # noqa: BLE001
        state.log(uid, "order_failed",
                  f"{intent.symbol}: exit fill could not be booked to the ledger "
                  f"({exc}); cost basis needs reconciliation")
        return False
    if applied.reconciliation_required or applied.reason == "older_cumulative":
        state.log(uid, "order_failed",
                  f"{intent.symbol}: contradictory or stale exit fill evidence "
                  f"({applied.inventory.reconciliation_reason})")
        return False
    return True


# A Gamma entry younger than this may still be inside arm(): the order is at the
# broker and the registry row is about to be written. Recovery must not call it
# an orphan until it has had time to finish.
ORPHAN_ENTRY_GRACE_MS = 120_000


async def _observe_foreign_intent(uid: str, aid: str, intent, order: dict,
                                  *, recovering: bool = False) -> bool:
    """Journal a non-SuperTrend order's broker evidence; project nothing into the
    SuperTrend registry.

    Conflicting evidence stays quarantined (the intent remains unresolved, so
    entries stay blocked). A Gamma entry that FILLED but has no Gamma row, as when
    the submit timed out and the process then lost the row, would otherwise be a
    live position that is unprotected, unmanaged and invisible: recovery pages it
    loudly and halts new entries until the operator adopts or closes it.
    """
    oid = str(order.get("order_id") or "")
    symbol = str(order.get("tradingsymbol") or "")
    async with _locks.setdefault((uid, aid), asyncio.Lock()):
        observed = journal.observe_order(
            intent.intent_key,
            status=str(order.get("status") or ""),
            order_id=oid,
            filled_quantity=order.get("filled_quantity", 0),
            average_price=order.get("average_price", 0),
            raw=order,
        )
        if observed.reconciliation_required:
            state.log(
                uid,
                "order_failed",
                f"{symbol}: conflicting {intent.strategy_id} broker fill evidence",
            )
            return True
        verdict = _gamma_projection_verdict(uid, observed.intent, recovering=recovering)
        if verdict == _DEFER:
            # Gamma's own arm/reconcile projects this fill into its registry and
            # then acknowledges the journal version; acknowledging it here would
            # hide an entry nobody has recorded yet.
            return True
        journal.mark_projected(intent.intent_key, observed.intent.projection_version)
    if verdict == _ORPHAN:
        _flag_orphan_entry(uid, observed.intent)
    return True


_DEFER = "defer"
_ORPHAN = "orphan"
_SETTLED = "settled"


def _gamma_projection_verdict(uid: str, intent, *, recovering: bool) -> str:
    """Who projects this observed order: Gamma (defer), nobody (orphan), or no one needed."""
    if str(intent.strategy_id or "") != "gamma_move":
        return _SETTLED
    if str(intent.side or "").upper() != "BUY" or int(intent.filled_quantity or 0) <= 0:
        return _SETTLED
    try:
        from app.services import gamma_move_positions as gamma_store
        row = gamma_store.get(uid, intent.symbol)
    except Exception:  # noqa: BLE001
        return _DEFER  # cannot tell: fail closed, leave the projection outstanding
    if row is not None and intent.order_id and str(row.order_id or "") == str(intent.order_id):
        # The row exists. While it is live Gamma's reconcile projects the fill;
        # a closed or rejected row has nothing left to project.
        return _DEFER if row.status in ("pending", "open") else _SETTLED
    if not recovering:
        return _DEFER  # the order stream can beat arm()'s row write by milliseconds
    age_ms = int(time.time() * 1000) - int(intent.created_ms or 0)
    if age_ms < ORPHAN_ENTRY_GRACE_MS:
        return _DEFER
    return _ORPHAN


def _flag_orphan_entry(uid: str, intent) -> None:
    """A filled Gamma entry with no registry row: alert and halt new entries."""
    state.log(uid, "order_failed",
              f"{intent.symbol}: Gamma entry filled ({intent.filled_quantity}) with no "
              "position row; it is unprotected until adopted or closed")
    try:
        from app.services.simulation.halt import engage_kill_switch
        engage_kill_switch(
            uid,
            f"Gamma-Unwind entry filled with no position row for {intent.symbol}",
        )
    except Exception as exc:  # noqa: BLE001
        log.critical("Orphan entry halt persistence failed for %s: %s", uid, exc)
    try:
        from app.services.notifications.telegram_lifecycle import enqueue_best_effort
        enqueue_best_effort(
            uid,
            dedupe_key=f"gamma:orphan-entry:{intent.intent_key}",
            strategy="Gamma-Unwind",
            event_type="ORPHAN POSITION",
            title=intent.symbol,
            detail=(
                f"Entry order {intent.order_id} filled {int(intent.filled_quantity)} but "
                "Gamma has no position row · no stop, no management · adopt or close it "
                "in Kite · new entries halted"
            ),
            severity="CRITICAL",
        )
    except Exception:  # noqa: BLE001
        pass


async def consume_order(client, uid: str, order: dict, *, recovering: bool = False) -> bool:
    """True means a journal-owned entry or exit was handled (including blocked evidence).

    ``recovering`` is set only by :func:`recover`; it lets an observed fill that no
    strategy will ever project be declared an orphan instead of waiting for a row.
    """
    aid = account_id(client)
    oid = str(order.get("order_id") or "")
    symbol = str(order.get("tradingsymbol") or "")
    intent = journal.find(uid=uid, account_id=aid, order_id=oid,
                          tag=str(order.get("tag") or ""))
    if intent is None:
        return False

    # Validate immutable broker identity before any strategy-specific
    # projection. Snapback shares this canonical journal even though it owns a
    # different position schema.
    try:
        product = _intent_product(intent)
    except ValueError:
        state.log(uid, "order_failed", f"{intent.symbol}: journal product identity unknown")
        return True
    if (not oid or symbol != intent.symbol or order.get("exchange") != intent.exchange
            or str(order.get("transaction_type") or "").upper() != intent.side.upper()
            or str(order.get("product") or "").strip().upper() != product
            or exact_quantity(order.get("quantity")) != intent.quantity):
        state.log(uid, "order_failed", f"{intent.symbol}: journal/broker identity mismatch")
        return True

    # An omitted fill count is not evidence of zero. Validate before either
    # foreign or SuperTrend projection, including malformed terminal events.
    import math
    filled_quantity = exact_quantity(order.get("filled_quantity"))
    try:
        raw_price = order["average_price"]
        if isinstance(raw_price, bool):
            raise ValueError("boolean execution price")
        average_price = float(raw_price)
        if (filled_quantity is None or not math.isfinite(average_price)
                or average_price < 0 or (filled_quantity == 0) != (average_price == 0)):
            raise ValueError("invalid cumulative fill")
    except (KeyError, TypeError, ValueError, OverflowError):
        if intent.order_id and intent.order_id == oid:
            journal.quarantine_evidence(intent.intent_key, order_id=oid,
                                        reason="invalid_postback_fill_evidence")
        state.log(uid, "order_failed", f"{intent.symbol}: malformed broker cumulative fill; unresolved")
        return True
    order = {**order, "filled_quantity": filled_quantity, "average_price": average_price}

    # Every other strategy (Snapback, Gamma Unwind, ...) owns its own position
    # schema. Their broker evidence is observed in the canonical journal so that
    # recovery can settle ANY strategy's intent, but a SuperTrend position is
    # never registered for it: that would create a phantom position and leave the
    # real strategy out of sync with its own broker order.
    from app.services.kite_engine.canonical_entry import STRATEGY_ID as KITE_STRATEGY_ID
    if intent.strategy_id != KITE_STRATEGY_ID:
        return await _observe_foreign_intent(uid, aid, intent, order, recovering=recovering)
    prior = positions.get(uid, symbol)
    if prior and prior.status in (positions.OPEN, positions.PENDING) and (
        prior.account_id != aid or prior.exchange != intent.exchange
        or positions.broker_product(prior.product) != product
    ):
        state.log(uid, "order_failed", f"{intent.symbol}: registry/journal identity mismatch")
        return True
    async with _locks.setdefault((uid, aid), asyncio.Lock()):
        observed = journal.observe_order(
            intent.intent_key, status=str(order.get("status") or ""), order_id=oid,
            filled_quantity=order.get("filled_quantity", 0),
            average_price=order.get("average_price", 0), raw=order)
        if observed.reconciliation_required:
            state.log(uid, "order_failed", f"{symbol}: conflicting broker fill evidence")
            return True

        is_exit = (
            intent.payload.get("intent_type") == "EXIT"
            or intent.payload.get("exposure_effect") in ("CLOSE_POSITION", "REDUCE_EXPOSURE")
        )
        if is_exit:
            p = positions.get(uid, symbol)
            latest = observed.intent
            filled = latest.filled_quantity
            if not latest.projection_pending:
                return True  # settled replay cannot mutate a newer registry row

            def projection_blocked(reason: str) -> None:
                state.log(uid, "order_failed", f"{symbol}: exit projection pending: {reason}")
                if p is not None and p.account_id == aid and p.exchange == intent.exchange:
                    p.pnl_reconciliation_required = True
                    positions.persist_strict(uid)

            if (p is None or p.account_id != aid or p.exchange != intent.exchange
                    or positions.broker_product(p.product) != product
                    or p.direction not in ("long", "short")
                    or intent.side != ("SELL" if p.direction == "long" else "BUY")):
                projection_blocked("position_identity_unverified")
                return True
            if p.opened_ms > intent.created_ms:
                projection_blocked("position_generation_mismatch")
                return True
            if filled > 0:
                if not _book_exit(uid, aid, latest, order):
                    projection_blocked("signed_exit_booking_failed")
                    return True
                try:
                    inv = fill_ledger.inventory(aid, uid, symbol)
                except Exception:
                    projection_blocked("signed_inventory_unavailable")
                    return True
                if (inv is None or inv.reconciliation_required or inv.exchange != intent.exchange
                        or (inv.net_quantity != 0 and
                            (inv.net_quantity > 0) != (p.direction == "long"))):
                    projection_blocked("signed_inventory_unverified")
                    return True
            if p:
                was_closed = p.status == positions.CLOSED
                if filled > 0:
                    # Absolute signed inventory; never subtract cumulative fills.
                    p.qty = abs(inv.net_quantity)
                    p.exit_fills[oid] = filled
                    if p.gtt_id:
                        # The previously armed quantity may now exceed holdings.
                        # Keep the fence until a broker-confirmed repair, never
                        # resize while a canonical exit is still outstanding.
                        p.protection_pending = True
                        p.protection_pending_ms = p.protection_pending_ms or int(time.time() * 1000)

                if p.qty == 0 and latest.state in journal.TERMINAL:
                    p.status = positions.CLOSED
                    p.entry_pending = False
                    p.realized_booked = True
                    # Flat inventory does not prove a broker trigger is absent.
                    if p.gtt_id:
                        p.protection_pending = True
                        p.protection_pending_ms = p.protection_pending_ms or int(time.time() * 1000)
                    if not p.closed_ms:
                        p.closed_ms = int(time.time() * 1000)
                    if not was_closed and filled:
                        from hashlib import sha256
                        import json
                        p.calibration_close_event = sha256(json.dumps(
                            ["supertrend-close-v1", uid, aid, p.exchange, p.symbol,
                             p.order_id, p.opened_ms], separators=(",", ":")).encode()).hexdigest()
                positions.persist_strict(uid)

                if filled > 0:
                    avg_exit = (
                        float(latest.filled_value) / int(filled)
                        if int(filled) > 0 else 0.0
                    )
                    closed = p.qty == 0 and latest.state in journal.TERMINAL
                    entry_px = float(p.fill_price or p.entry_premium or 0.0)
                    pnl = _alerts.realized_pnl(entry_px, avg_exit, filled, p.direction)
                    reason = str(p.exit_reason or "")
                    if closed:
                        _journal.st_closed(uid, p, avg_exit, reason or "broker exit", int(filled), oid)
                    else:
                        _journal.st_partial(uid, p, int(filled), avg_exit, oid, reason)
                    stop_out = any(w in reason.lower() for w in ("stop", "breach", "trail", "gtt"))
                    label = f"{_alerts.stop_kind(p)} hit" if stop_out else ""
                    _alerts.emit(
                        uid,
                        dedupe_key=(
                            f"supertrend:exit:{symbol}:{oid}:{int(filled)}:"
                            f"{avg_exit:.2f}"
                        ),
                        event_type="POSITION CLOSED" if closed else "PARTIAL EXIT",
                        title=symbol,
                        detail=_alerts.build_detail(
                            entry=entry_px, exit=avg_exit, pnl=pnl, qty=filled,
                            qty_total=intent.quantity,
                            reason=(f"{label} · {reason}" if label and reason else (label or reason))),
                        severity=(
                            "WARNING"
                            if (stop_out or (pnl is not None and pnl < 0))
                            and not (pnl is not None and pnl > 0)
                            else "INFO"
                        ),
                    )

                if p.qty == 0 and latest.state in journal.TERMINAL:
                    if p.gtt_id:
                        await cleanup_terminal_protection(client, p)
                    if p.guard_key and not p.protection_pending:
                        state.clear_auto_open(uid, p.guard_key)
                    if p.token:
                        try:
                            from app.services.exchanges.kite import ticker_manager
                            await ticker_manager.release(
                                uid,
                                [p.token],
                                owner=ticker_manager.protection_owner(p.symbol),
                            )
                        except Exception as exc:  # noqa: BLE001
                            log.debug(
                                "SuperTrend exit ticker release failed for %s: %s",
                                p.symbol, exc,
                            )
            if latest.state in journal.TERMINAL and p and filled > 0:
                await apply_broker_charges(client, uid, p, oid, order)
            if p and p.calibration_close_event and p.status == positions.CLOSED:
                try:
                    if not _record_canonical_close(p, client):
                        raise ValueError("calibration_generation_evidence_incomplete")
                except Exception as exc:
                    state.log(uid, "order_failed", f"{symbol}: calibration settlement pending ({exc})")
                    return True
            journal.mark_projected(intent.intent_key, latest.projection_version)
            return True

        if not observed.accepted and not observed.intent.projection_pending:
            p = positions.get(uid, symbol)
            if p and p.order_id == oid and p.account_id == aid and not p.gtt_id:
                await _protect(client, p)
            return True
        latest = observed.intent
        filled = latest.filled_quantity
        p = register_pending(latest, oid)
        if p.status in (positions.CLOSED, positions.REJECTED):
            # A late entry observation cannot reopen or silently settle a
            # terminal holding. Positive unresolved fills require attribution.
            if filled:
                p.pnl_reconciliation_required = True
                positions.persist_strict(uid)
                state.log(uid, "order_failed", f"{symbol}: terminal entry projection requires reconciliation")
            elif p.status == positions.REJECTED and latest.state in journal.TERMINAL:
                journal.mark_projected(intent.intent_key, latest.projection_version)
            return True
        previous = p.qty_by_order.get(oid, 0)
        if (type(previous) is not int or previous < 0 or previous > filled
                or p.qty < 0 or p.qty > previous
                or any(key != oid for key in p.qty_by_order)):
            p.pnl_reconciliation_required = True
            positions.persist_strict(uid)
            return True
        # Registry quantity is the surviving holding, not original entry size.
        # A committed registry write and a committed ledger write may be
        # recovered in either order; the cumulative entry cursor is durable.
        expected_qty = p.qty + filled - previous
        if filled > previous and p.gtt_id:
            p.protection_pending = True
            p.protection_pending_ms = p.protection_pending_ms or int(time.time() * 1000)
        p.qty = expected_qty
        p.qty_by_order = {oid: filled} if filled else {}
        p.fill_price = latest.filled_value / filled if filled else 0.0
        p.entry_pending = latest.state not in journal.TERMINAL
        p.status = (positions.OPEN if expected_qty else
                    positions.PENDING if p.entry_pending else positions.REJECTED if not filled else positions.CLOSED)
        positions.persist_strict(uid)
        if filled > 0:
            _journal.st_filled(uid, p, oid)
            event_type = (
                "ENTRY FILLED"
                if latest.state in journal.TERMINAL and filled >= int(intent.quantity)
                else "PARTIAL ENTRY FILL"
            )
            _alerts.emit(
                uid,
                dedupe_key=(
                    f"supertrend:entry:{symbol}:{oid}:{int(filled)}:"
                    f"{float(p.fill_price or 0.0):.2f}"
                ),
                event_type=event_type,
                title=symbol,
                detail=_alerts.build_detail(
                    entry=p.fill_price, sl=p.stop_premium, qty=filled,
                    qty_total=intent.quantity),
            )
        # Settle the money before the projection is acknowledged. A crash in
        # between leaves the intent projection_pending, so recovery replays this
        # same cumulative evidence and the ledger books it exactly once.
        if not _book_entry(uid, aid, latest, order):
            p.pnl_reconciliation_required = True
            positions.persist_strict(uid)
            # Preserve journal replay eligibility. Broker-confirmed exposure
            # still requires protection even if accounting is unavailable.
            await _protect(client, p)
            return True
        if filled:
            try:
                inv = fill_ledger.inventory(aid, uid, symbol)
                expected_signed = expected_qty if p.direction == "long" else -expected_qty
                if (inv is None or inv.reconciliation_required or inv.exchange != intent.exchange
                        or inv.net_quantity != expected_signed):
                    raise ValueError("entry_inventory_projection_mismatch")
            except Exception:
                p.pnl_reconciliation_required = True
                positions.persist_strict(uid)
                state.log(uid, "order_failed", f"{symbol}: entry inventory mismatch; projection retained")
                return True
        if latest.state in journal.TERMINAL and filled:
            await apply_broker_charges(client, uid, p, oid, order)
        if not journal.mark_projected(intent.intent_key, latest.projection_version):
            return True
        if p.status == positions.REJECTED and p.guard_key:
            state.clear_auto_open(uid, p.guard_key)
        if p.protection_pending and p.gtt_id and p.status == positions.OPEN:
            await _reconcile_pending_protection(client, p)
        else:
            await _protect(client, p)
    return True


async def _restore_monitor_subscription(p) -> None:
    """Restore tick monitoring for an owned open position after restart."""
    if not p.token or p.qty <= 0 or p.status != positions.OPEN:
        return
    try:
        from app.services.exchanges.kite import constants as K, ticker_manager
        subscription = await ticker_manager.subscribe(
            p.uid,
            [p.token],
            mode=K.MODE_LTP,
            owner=ticker_manager.protection_owner(p.symbol),
        )
        if not isinstance(subscription, dict) or subscription.get("ok") is not True:
            raise RuntimeError(f"ticker_subscription_refused:{subscription!r}")
    except Exception:
        state.log(
            p.uid,
            "order_failed",
            f"{p.symbol}: live tick subscription could not be restored",
        )


async def _terminal_trigger_consumed(client, p, gid: int) -> bool:
    """Prove a fired trigger's children are complete and already attributed.

    Absence, a terminal position or a flat account alone does not prove that a
    trigger has no working child. Never clear ownership on those observations.
    """
    from app.core.quantities import exact_quantity

    try:
        row = await client.get_gtt(gid)
        if (not isinstance(row, dict) or exact_quantity(row.get("id")) != gid
                or row.get("status") != "triggered"):
            return False
        condition = row.get("condition")
        legs = row.get("orders")
        if (not isinstance(condition, dict) or condition.get("tradingsymbol") != p.symbol
                or condition.get("exchange") != p.exchange
                or not isinstance(legs, list) or not 1 <= len(legs) <= 2):
            return False
        side = "SELL" if p.direction == "long" else "BUY"
        children = {}
        for leg in legs:
            if (not isinstance(leg, dict) or leg.get("tradingsymbol") != p.symbol
                    or leg.get("exchange") != p.exchange or leg.get("product") != p.product
                    or leg.get("transaction_type") != side):
                return False
            quantity = exact_quantity(leg.get("quantity"))
            if not quantity:
                return False
            result = leg.get("result")
            if result is None:
                continue  # The other OCO leg did not submit a child.
            if not isinstance(result, dict) or not isinstance(result.get("order_result"), dict):
                return False
            oid = result["order_result"].get("order_id")
            if (not isinstance(oid, str) or not oid or oid in children
                    or exact_quantity(p.exit_fills.get(oid)) != quantity):
                return False
            children[oid] = quantity
        if not children:
            return False
        for oid, quantity in children.items():
            rows = await client.get_order_history(oid)
            if not isinstance(rows, list) or not rows or any(
                    not isinstance(item, dict) or item.get("order_id") != oid for item in rows):
                return False
            order = rows[-1]
            if (order.get("status") != "COMPLETE" or order.get("tradingsymbol") != p.symbol
                    or order.get("exchange") != p.exchange or order.get("product") != p.product
                    or order.get("transaction_type") != side
                    or exact_quantity(order.get("quantity")) != quantity
                    or exact_quantity(order.get("filled_quantity")) != quantity):
                return False
        return True
    except Exception:
        return False


async def cleanup_terminal_protection(client, p) -> bool:
    """Remove only a known terminal position's trigger; retain uncertainty."""
    from app.services.kite_engine import protective_stop as stops
    from app.services.snapback_family_mode import INTENT_CANCEL, canonical_broker_capability

    if (positions.get(p.uid, p.symbol) is not p
            or p.status not in (positions.CLOSED, positions.REJECTED)):
        return False
    if not p.gtt_id:
        return not p.protection_pending
    p.protection_pending = True
    p.protection_pending_ms = p.protection_pending_ms or int(time.time() * 1000)
    persist = positions.persist_strict
    persist(p.uid)
    if client is None:
        return False
    if p.account_id and str(getattr(client, "_account_id", "")) != p.account_id:
        return False
    if _live_like(client) and not p.account_id:
        return False
    gid = int(p.gtt_id)
    def current_identity():
        return (p.account_id, p.order_id, p.opened_ms, p.gtt_id, p.status,
                p.symbol, p.exchange, p.product, p.direction, p.qty, dict(p.exit_fills))
    identity = current_identity()
    session_generation = getattr(client, "_account_generation", None)

    async def cancel_known(token=None) -> bool:
        if p.account_id:
            positions.verify_current(p.uid)
            if not execution_lease.renew(execution_lease.PROTECTION, account_id=p.account_id,
                                         uid=p.uid, symbol=p.symbol, owner=token):
                return False
        if positions.get(p.uid, p.symbol) is not p or identity != current_identity():
            return False
        with canonical_broker_capability(
            f"cleanup-terminal-protection:{p.account_id or 'paper'}:{p.symbol}:{gid}",
            intent=INTENT_CANCEL,
        ):
            outcome = await stops.cancel_stop_result(client, gid)
        consumed = outcome != stops.CANCELLED and await _terminal_trigger_consumed(client, p, gid)
        if ((p.account_id and str(getattr(client, "_account_id", "")) != p.account_id)
                or getattr(client, "_account_generation", None) != session_generation):
            return False
        if p.account_id and not execution_lease.renew(
                execution_lease.PROTECTION, account_id=p.account_id,
                uid=p.uid, symbol=p.symbol, owner=token):
            return False
        if p.account_id:
            positions.verify_current(p.uid)
        current = positions.get(p.uid, p.symbol)
        if current is not p or identity != current_identity():
            return False
        # GONE is heuristic and could mean a fired child is still working.
        if outcome != stops.CANCELLED and not consumed:
            state.log(p.uid, "order_failed",
                      f"{p.symbol}: terminal GTT #{gid} removal unconfirmed; reconciliation retained")
            return False
        p.gtt_id = 0
        p.protection_pending = False
        p.protection_pending_ms = 0
        try:
            persist(p.uid)
        except Exception:
            p.gtt_id = gid
            p.protection_pending = True
            p.protection_pending_ms = int(time.time() * 1000)
            raise
        if p.guard_key:
            state.clear_auto_open(p.uid, p.guard_key)
        return True

    if not p.account_id:
        return await cancel_known()
    with execution_lease.guard(execution_lease.PROTECTION, account_id=p.account_id,
                               uid=p.uid, symbol=p.symbol) as token:
        if token is None:
            return False
        return await cancel_known(token)


async def _reconcile_pending_protection(client, p) -> None:
    """Resolve protection uncertainty from positive broker evidence only."""
    from app.services.kite_engine import protective_stop as stops

    if not p.protection_pending or p.qty <= 0 or p.status != positions.OPEN:
        return
    product = positions.broker_product(p.product)
    if not product:
        state.log(
            p.uid,
            "order_failed",
            f"{p.symbol}: protection reconciliation blocked; product identity is unknown",
        )
        return

    if p.gtt_id:
        from contextlib import nullcontext

        if client is None or (p.account_id and account_id(client) != p.account_id):
            return
        lease = (execution_lease.guard(execution_lease.PROTECTION, account_id=p.account_id,
                                       uid=p.uid, symbol=p.symbol) if p.account_id
                 else nullcontext("paper"))
        with lease as token:
            if token is None:
                return

            def still_current(expected):
                if p.account_id:
                    positions.verify_current(p.uid)
                    if not execution_lease.renew(execution_lease.PROTECTION, account_id=p.account_id,
                                                 uid=p.uid, symbol=p.symbol, owner=token):
                        return False
                    if _unsettled_exit_exists(p.uid, p.account_id, p.symbol, p.exchange):
                        return False
                return _protection_current(p, expected) and not p.exit_order_id

            expected = _protection_snapshot(p)
            if not still_current(expected):
                return
            verdict = await stops.stop_status(
                client, int(p.gtt_id), tradingsymbol=p.symbol, direction=p.direction,
                exchange=p.exchange, product=product, qty=int(p.qty))
            if not still_current(expected):
                return
            if verdict == stops.STOP_ACTIVE:
                await _place_protection(client, p, lease_token=token if p.account_id else None)
            elif verdict == stops.STOP_ABSENT:
                # The exact snapshot was confirmed inert while owning the lease.
                # Keep the lease through replacement rather than opening a gap.
                p.gtt_id = 0
                p.protection_pending = False
                p.protection_pending_ms = 0
                positions.persist_strict(p.uid)
                await _place_protection(client, p, lease_token=token if p.account_id else None)
        return

    # No persisted GTT id means Sterling cannot prove ownership of any broker
    # trigger. A field-identical GTT may belong to a manual order or another
    # strategy that shares the same contract. Do not adopt, modify, or delete it.
    # Keep the durable uncertainty fence set and halt new exposure until an
    # operator reconciles ownership.
    state.log(
        p.uid,
        "order_failed",
        f"{p.symbol}: broker protection ownership is unknown; "
        "operator reconciliation is required before new entries",
    )
    try:
        from app.services.simulation.halt import engage_kill_switch
        engage_kill_switch(
            p.uid,
            f"SuperTrend protection ownership is unknown for {p.symbol}",
        )
    except Exception as exc:
        log.critical("Protection ownership halt persistence failed: %s", exc)
    _alerts.emit(
        p.uid,
        dedupe_key=f"supertrend:protection-ownership:{p.symbol}:{_ident(p)}",
        event_type="PROTECTION OWNERSHIP UNKNOWN",
        title=p.symbol,
        detail=_alerts.build_detail(
            **_alerts.stop_fields(p), qty=p.qty,
            reason="Cannot prove which broker trigger protects this position; "
                   "new entries are halted until it is reconciled"),
        severity="CRITICAL",
    )


#: How old an unanswered submit must be before an empty day order book settles it.
_NO_EVIDENCE_SETTLE_AFTER_S = 120
_IST_OFFSET = timezone(timedelta(hours=5, minutes=30))


def _settles_without_broker_evidence(intent) -> bool:
    """Settle absence only in Sterling's complete, locally owned virtual book.

    A real broker's empty response and elapsed time do not certify completeness
    or nonacceptance. Real UNKNOWN submissions require positive broker evidence.
    """
    if intent.state != "UNKNOWN" or intent.order_id:
        return False
    if (intent.reconciliation_required or intent.projection_pending
            or intent.filled_quantity or intent.filled_value):
        return False
    now = time.time()
    created = float(intent.created_ms or 0) / 1000.0
    updated = float(intent.updated_ms or 0) / 1000.0
    if not 0 < created <= updated <= now or now - updated < _NO_EVIDENCE_SETTLE_AFTER_S:
        return False
    return (datetime.fromtimestamp(created, _IST_OFFSET).date()
            == datetime.fromtimestamp(now, _IST_OFFSET).date())


def _unsettled_exit_exists(uid: str, aid: str, symbol: str, exchange: str) -> bool:
    intents = journal.unresolved(uid, account_id=aid) + journal.pending_projection(uid, aid)
    return any(i.symbol == symbol and i.exchange == exchange and (
        i.payload.get("intent_type") == "EXIT" or
        i.payload.get("exposure_effect") in ("CLOSE_POSITION", "REDUCE_EXPOSURE")
    ) for i in intents)


def _recovery_order_tags(row: dict) -> set[str]:
    """An incomplete or malformed book cannot establish order absence."""
    oid = row.get("order_id")
    if not isinstance(oid, str) or not oid or oid != oid.strip():
        raise ValueError("malformed_recovery_order_identity")
    tag = row.get("tag")
    tags = row.get("tags")
    if tag is not None and not isinstance(tag, str):
        raise ValueError("malformed_recovery_order_tag")
    if tags is not None and (
        not isinstance(tags, list) or any(not isinstance(t, str) for t in tags)
    ):
        raise ValueError("malformed_recovery_order_tags")
    return {t for t in [tag, *(tags or [])] if t}


def _attributed_recovery_order(intent, row: dict) -> dict:
    """A history lookup cannot redirect recovery onto a different intent."""
    tags = _recovery_order_tags(row)
    if intent.order_id:
        if row["order_id"] != intent.order_id:
            raise ValueError("recovery_order_identity_mismatch")
    elif intent.tag not in tags:
        raise ValueError("recovery_order_tag_missing")
    if row.get("tag") and row["tag"] != intent.tag:
        raise ValueError("recovery_order_tag_conflict")
    # The general consumer accepts a singular tag. Recover a lost ACK from
    # the provider's tag array only when the canonical tag is explicitly present.
    if intent.tag in tags and not row.get("tag"):
        row = {**row, "tag": intent.tag}
    return row


async def recover(client, uid: str) -> None:
    """Replay unresolved broker evidence before re-arming protection."""
    aid = account_id(client)
    # An obsolete process must not discard potentially uncommitted local state
    # and resume broker writes. A quiescent restart loads the durable revision.
    positions.verify_current(uid)
    candidates = {i.intent_key: i for i in
                  journal.unresolved(uid, account_id=aid) + journal.pending_projection(uid, aid)}
    # Restore read-only monitoring independently of broker order repair.
    for p in positions.open_positions(uid):
        if p.account_id == aid:
            await _restore_monitor_subscription(p)

    # A real or virtual broker must be observed even when the local journal
    # is empty; otherwise a failed session can masquerade as clean recovery.
    if candidates or _live_like(client):
        reader = client.get_orders
        # The real Kite adapter exposes strict=True: its ordinary reader
        # intentionally normalizes some unavailable responses to an empty book.
        # Virtual clients and historical broker doubles may not expose strict.
        kwargs = {"strict": True} if "strict" in inspect.signature(reader).parameters else {}
        book = await reader(**kwargs)
        if not isinstance(book, list) or any(not isinstance(row, dict) for row in book):
            raise ValueError("malformed_broker_order_book")
        indexed_book = [(row, _recovery_order_tags(row)) for row in book]
        for intent in candidates.values():
            if intent.state == "RESERVED":
                continue  # no send claim; only the originating validated request may claim
            matches = [row for row, tags in indexed_book
                       if (intent.order_id and row["order_id"] == intent.order_id)
                       or intent.tag in tags]
            if not matches and intent.order_id:
                try:
                    history = await client.get_order_history(intent.order_id)
                except Exception:
                    # A transient read failure is not broker absence; only a
                    # durable accepted terminal observation can be replayed.
                    history = []
                if not isinstance(history, list) or any(not isinstance(row, dict) for row in history):
                    raise ValueError("malformed_recovery_order_history")
                if history:
                    # Every observation in this order-scoped response must
                    # belong to the requested order, not merely its last row.
                    for row in history:
                        _attributed_recovery_order(intent, row)
                    matches = [history[-1]]
                else:
                    evidence = journal.durable_projection_evidence(intent.intent_key)
                    if evidence is not None:
                        matches = [evidence]
            if len(matches) == 1:
                evidence = _attributed_recovery_order(intent, matches[0])
                await consume_order(client, uid, evidence, recovering=True)
            elif not matches and getattr(client, "_is_simulated", False) is True and _settles_without_broker_evidence(intent):
                if not journal.settle_virtual_absence(intent):
                    continue  # concurrent evidence moved it; the next pass reads that
                state.log(uid, "info",
                          f"{intent.symbol}: no broker order for an unanswered submit; "
                          "settled as not sent")
            else:
                state.log(uid, "order_failed", f"{intent.symbol}: broker entry unresolved; no resubmission")

    await _recover_missing_charges(client, uid, aid)

    # Re-read outstanding exit and projection state after replay, rather than
    # using the pre-recovery snapshot to decide whether another stop is safe.
    positions.verify_current(uid)
    for p in list(positions._load(uid).values()):
        if p.account_id != aid:
            continue
        if p.status in (positions.CLOSED, positions.REJECTED):
            if p.gtt_id:
                await cleanup_terminal_protection(client, p)
            continue
        if p.exit_order_id or _unsettled_exit_exists(uid, aid, p.symbol, p.exchange):
            continue
        if p.protection_pending:
            await _reconcile_pending_protection(client, p)
        elif not p.gtt_id:
            await _protect(client, p)
