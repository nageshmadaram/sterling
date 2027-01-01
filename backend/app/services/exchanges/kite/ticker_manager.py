"""
Per-user KiteTicker lifecycle + fan-out to the app WebSocket.

Each user gets at most one live :class:`KiteTicker` (built from their active,
connected Kite account). Decoded ticks are broadcast to the StreamManager channel
``kite_ticks:{user_id}`` so the frontend consumes them over the existing
``/api/v1/stream/ws`` socket — no second public socket to operate.
"""
from __future__ import annotations

import asyncio
import re
import time

from typing import Dict, List, Optional, Set, Tuple

from app.core.logging import get_logger
from app.engines.apex.capture import Capture
from app.engines.pcr import passive_stream as _pcr_stream
from app.services.simulation import identity as _sim_identity

from . import accounts as _accounts
from . import constants as K
from .ticker import KiteTicker

log = get_logger(__name__)

_tickers: Dict[str, KiteTicker] = {}
_ticker_accounts: Dict[str, str] = {}
_lifecycle_locks: Dict[str, asyncio.Lock] = {}

# Explicitly started research-only capture; no order routes or implicit
# subscriptions. Account identity is checked before every callback/drain.
_apex_captures: Dict[str, Tuple[str, Capture]] = {}
_APEX_OWNER = "apex-research"

# Separate optional VECTOR research capture. No disk I/O on the reader.
_vector_captures: Dict[str, Tuple[str, Capture]] = {}
_VECTOR_OWNER = "vector-research"


def _vector_transition(user_id: str, account_id: Optional[str], connected: bool) -> None:
    binding = _vector_captures.get(user_id)
    if binding is not None and account_id == binding[0]:
        binding[1].transition(connected)


def _vector_ingress(user_id: str, account_id: Optional[str], ticks: List[dict],
                    received_ms: int, unix_ms: int) -> None:
    binding = _vector_captures.get(user_id)
    if binding is not None and account_id == binding[0]:
        binding[1].push(ticks, received_ms=received_ms, unix_ms=unix_ms)


def _apex_transition(user_id: str, account_id: Optional[str], connected: bool) -> None:
    binding = _apex_captures.get(user_id)
    if binding is not None and account_id == binding[0]:
        binding[1].transition(connected)


def _apex_ingress(user_id: str, account_id: Optional[str], ticks: List[dict],
                        received_ms: int, unix_ms: int) -> None:
    binding = _apex_captures.get(user_id)
    if binding is not None and account_id == binding[0]:
        binding[1].push(ticks, received_ms=received_ms, unix_ms=unix_ms)

# Which components asked for a token. There is exactly one subscription set per
# account, so a component that has finished with a token cannot just unsubscribe
# it -- the operator may have its chart open, or the protection monitor may be
# watching it for a stop. This registry lets release() tell "nobody wants this
# any more" from "someone else still does".
#
# _ANY records a subscription that arrived without an owner tag: the operator's
# UI, the protection monitor. It is never removed by release(), because a caller
# that did not claim ownership cannot be assumed to be finished, and starving the
# protection monitor of ticks would leave a real stop unguarded.
_ANY = "*"
_owners: Dict[Tuple[str, int], Set[str]] = {}


def _claim_tag(claimant: str, owner: Optional[str]) -> str:
    """The claim an ``owner`` tag stands for when ``claimant`` makes it.

    The virtual tenant shares its owner's ticker and the owner's tags (``gamma-unwind``,
    ``kite-engine:<symbol>`` ...), so its claim is stored under a ``sim:`` prefixed tag of its own: the
    live tenant releasing a token never drops what the sim still needs, and the sim never frees the live
    tenant's. An untagged claim stays the one shared ``_ANY``.
    """
    if not owner:
        return _ANY
    return _sim_identity.SIM_PREFIX + owner if _sim_identity.is_sim_uid(claimant) else owner


def protection_owner(symbol: str) -> str:
    """Stable owner for a single protected position's ticker subscription."""
    name = str(symbol or "").strip().upper()
    if not name:
        raise ValueError("protection subscription requires a symbol")
    return f"kite-protection:{name}"


def _stream_matches_active_account(user_id: str, account_id: str) -> bool:
    """Reject in-flight callbacks from a ticker belonging to an old account.

    Switching accounts invalidates the old stream immediately, even before its
    websocket task has finished closing. Unknown account state is not permission
    to feed prices/order updates into the new account's position registry.
    """
    if not account_id or _ticker_accounts.get(user_id) != account_id:
        return False
    try:
        active = _accounts.get_active(user_id)
        return bool(
            active is not None
            and active.connected
            and not active.is_paper
            and str(getattr(active, "id", "") or "").strip() == account_id
        )
    except Exception:
        return False


def _credentials_rotated(ticker, acct) -> bool:
    """True when the active account holds a different Kite session than ``ticker``.

    Kite access tokens are re-issued on every login. A ticker built before the
    login keeps the dead token, so without this check ``ensure()`` returns it as
    "active" all day while it reconnect-loops against HTTP 403.
    """
    match = getattr(ticker, "credentials_match", None)
    if match is None:
        return False
    try:
        return not match(acct.api_key, acct.access_token)
    except Exception:  # noqa: BLE001 - unknown is not rotated
        return False


_SECRET_PARAM = re.compile(r"(access_token|api_key|token)=[^&\s'\")]+", re.IGNORECASE)


def stream_status_event(user_id: str) -> dict:
    """The broker-feed health frame the UI uses to tell "quiet" from "down"."""
    st = status(user_id)
    err = st.get("last_error")
    return {
        "type": "kite_stream_status",
        "ts_ms": int(time.time() * 1000),
        "started": bool(st.get("started", st.get("active"))),
        "active": bool(st.get("active")),
        "connected": bool(st.get("connected")),
        "last_tick_ms": int(st.get("last_tick_ms") or 0),
        "subscribed_count": len(st.get("subscribed") or []),
        "last_error": _SECRET_PARAM.sub(r"\1=***", str(err)) if err else None,
    }


async def publish_stream_status(user_id: str) -> None:
    """Tell connected browsers whether the Kite socket is up. Never raises."""
    try:
        from app.api.v1.endpoints.stream import stream_manager
        await stream_manager.broadcast_to_channel(
            f"kite_ticks:{user_id}", stream_status_event(user_id)
        )
    except Exception as exc:  # noqa: BLE001 - UI delivery never decides stream health
        log.debug("kite stream status broadcast failed for %s: %s", user_id, exc)


def _make_status_broadcaster(user_id: str, *, account_id: Optional[str] = None):
    async def _publish(_status: dict) -> None:
        if account_id is not None and not _stream_matches_active_account(user_id, account_id):
            return
        _apex_transition(user_id, account_id, bool(_status.get("connected")))
        _pcr_stream.transition(user_id, account_id, bool(_status.get("connected")))
        _vector_transition(user_id, account_id, bool(_status.get("connected")))
        from app.services import stepup_next_dynamic_ticker
        stepup_next_dynamic_ticker.on_stream_status(user_id,account_id,bool(_status.get("connected")))
        await publish_stream_status(user_id)
    return _publish


async def _warm_client(user_id: str):
    """Best-effort warm client for the user's active account (for monitor exits)."""
    try:
        acct = _accounts.get_active(user_id)
        if acct and acct.connected:
            return await _accounts.acquire_client(acct)
    except Exception as exc:  # noqa: BLE001
        log.debug("kite monitor client acquire failed for %s: %s", user_id, exc)
    return None


def _snapback_tick(tick: dict) -> dict:
    """Shape a Kite binary tick into the stop monitor's quote view."""
    depth = (tick or {}).get("depth") or {}
    buy_levels = depth.get("buy") or []
    sell_levels = depth.get("sell") or []
    buy = buy_levels[0] if buy_levels else {}
    sell = sell_levels[0] if sell_levels else {}
    return {
        "tradingsymbol": tick.get("tradingsymbol") or tick.get("symbol") or "",
        "instrument_token": tick.get("instrument_token"),
        "bid": buy.get("price"),
        "ask": sell.get("price"),
        "bid_quantity": buy.get("quantity") or 0,
        "ask_quantity": sell.get("quantity") or 0,
        "exchange_timestamp": tick.get("exchange_timestamp") or tick.get("timestamp"),
    }


async def _feed_simulation(user_id: str, ticks: List[dict]) -> None:
    """Hand the owner's ticks to the owner's virtual Simulation tenant.

    The tenant has no broker socket, so its tick-driven work (the Supertrend trail and stop monitor, Gamma's E1
    watchers and T1/T2/SL follow-up, the virtual exchange's own triggers) runs on the owner's real feed, exactly as
    the owner's live positions do. A no-op while the tenant holds nothing and watches nothing. Never raises."""
    try:
        if _sim_identity.is_sim_uid(user_id) or _accounts.sim_account_for(user_id) is None:
            return                                   # a tenant that does not exist has nothing to watch
        sim = _sim_identity.sim_uid(user_id)
        from app.services.kite_engine import monitor, positions
        if positions.open_positions(sim):
            client = await _warm_client(sim)
            if client is not None:
                await monitor.on_ticks(sim, ticks, client=client)
    except Exception as exc:  # never let the simulation kill the tick loop
        log.debug("Simulation monitor on_ticks failed for %s: %s", user_id, exc)
    try:
        from app.services import gamma_move_runner as gm_runner
        sim = _sim_identity.sim_uid(user_id)
        if _accounts.sim_account_for(user_id) is not None and gm_runner.has_tick_work(sim):
            await gm_runner.on_ticks(sim, ticks)
    except Exception as exc:
        log.debug("Simulation Gamma-Unwind on_ticks failed for %s: %s", user_id, exc)
    try:
        from app.services.simulation import sim_runtime
        sim_runtime.on_ticks(user_id, ticks)
    except Exception as exc:
        log.debug("Simulation exchange tick feed failed for %s: %s", user_id, exc)


# The Simulation feed runs OFF the owner's websocket reader: the reader also dispatches the owner's LIVE order
# updates, and a virtual exit does REST price reads (10 s timeout, shared rate limiter) that must never delay a
# live tick or a live fill. One worker per owner (single flight); batches that arrive while it is busy are queued
# in order, bounded, and handed over together; a pass that hangs is cut off.
_SIM_FEED_TIMEOUT_S = 30.0
_SIM_FEED_MAX_PENDING = 2000
_sim_feed_tasks: Dict[str, "asyncio.Task"] = {}
_sim_feed_pending: Dict[str, List[dict]] = {}


async def _sim_feed_worker(owner: str) -> None:
    try:
        while True:
            batch = _sim_feed_pending.pop(owner, None)
            if not batch:
                return
            try:
                await asyncio.wait_for(_feed_simulation(owner, batch), timeout=_SIM_FEED_TIMEOUT_S)
            except asyncio.CancelledError:
                raise
            except asyncio.TimeoutError:
                log.warning("Simulation tick feed for %s timed out after %gs; cut off", owner, _SIM_FEED_TIMEOUT_S)
            except Exception as exc:  # noqa: BLE001 - the simulation never reaches the live reader
                log.debug("Simulation tick feed failed for %s: %s", owner, exc)
    finally:
        _sim_feed_tasks.pop(owner, None)        # no await between the empty check and here: no lost batch


def _hand_to_simulation(user_id: str, ticks: List[dict]) -> None:
    """Queue ``ticks`` for the owner's virtual tenant and return at once. Never raises, never awaits."""
    try:
        if not ticks or _sim_identity.is_sim_uid(user_id) or _accounts.sim_account_for(user_id) is None:
            return                               # no virtual tenant: nothing to feed, nothing scheduled
        pending = _sim_feed_pending.setdefault(user_id, [])
        pending.extend(ticks)
        if len(pending) > _SIM_FEED_MAX_PENDING:
            del pending[:len(pending) - _SIM_FEED_MAX_PENDING]       # a long stall keeps the newest
        loop = asyncio.get_running_loop()
        task = _sim_feed_tasks.get(user_id)
        if task is None or task.done() or task.get_loop() is not loop:     # a dead worker never blocks a new one
            _sim_feed_tasks[user_id] = loop.create_task(_sim_feed_worker(user_id))
    except Exception as exc:  # noqa: BLE001
        log.debug("Simulation tick feed not scheduled for %s: %s", user_id, exc)


async def drain_simulation_feed() -> None:
    """Wait for every in-flight Simulation feed pass (the tests' and the shutdown's join point)."""
    while True:
        live = [t for t in _sim_feed_tasks.values() if not t.done()]
        if not live:
            return
        await asyncio.gather(*live, return_exceptions=True)


def _make_broadcaster(user_id: str, *, account_id: Optional[str] = None):
    async def _broadcast(ticks: List[dict]) -> None:
        received_ms, unix_ms = time.monotonic_ns() // 1_000_000, time.time_ns() // 1_000_000
        if account_id is not None and not _stream_matches_active_account(user_id, account_id):
            log.warning("Dropping stale Kite tick batch for %s from account %s", user_id, account_id)
            return
        # Opt-in bounded memory only; never block live protection with research I/O.
        try:
            _apex_ingress(user_id, account_id, ticks, received_ms, unix_ms)
        except Exception:
            _apex_transition(user_id, account_id, False)
            log.exception("Apex capture invalidated for %s", user_id)
        # PCR is passive; no await, broker I/O or disk writes in this hook.
        _pcr_stream.push(user_id, account_id, ticks, received_ms=received_ms, unix_ms=unix_ms)
        try:
            from app.services import stepup_signals as _stepup_signals
            _stepup_signals.on_ticker_ticks(user_id, account_id, ticks, unix_ms=unix_ms)
        except Exception:
            pass
        try:
            from app.services import stepup_next_dynamic_ticker
            stepup_next_dynamic_ticker.on_ticker_ticks(user_id, account_id, ticks, unix_ms=unix_ms)
        except Exception:
            log.exception("Dynamic StepUp Next ticker ingress failed")
        # Feed the tick-driven exit monitor FIRST (C/D) — a trail breach must
        # trigger a server-side exit regardless of whether any UI is listening.
        try:
            from app.services.kite_engine import monitor, positions
            if positions.open_positions(user_id):
                client = await _warm_client(user_id)
                if client is not None:
                    await monitor.on_ticks(user_id, ticks, client=client)
        except Exception as exc:  # never let the monitor kill the tick loop
            log.debug("kite monitor on_ticks failed for %s: %s", user_id, exc)
        # Then Adaptive Edge, for the same reason: its stop and trail are
        # enforced on ticks, and a protective stop that only runs while a UI is
        # open is not a protective stop.
        try:
            from app.services import adaptive_edge_positions as ae_positions
            from app.services import adaptive_edge_runner as ae_runner
            if ae_positions.open_positions(user_id):
                await ae_runner.on_ticks(user_id, ticks)
        except Exception as exc:  # never let this kill the tick loop
            log.debug("Adaptive Edge on_ticks failed for %s: %s", user_id, exc)
        # Gamma-Unwind needs ticks BEFORE a position exists: the client
        # reference arms E2 on a closed 5m bar and fires E1 on the live breakout
        # tick. Held positions use the same stream for T1/T2/SL follow-up.
        try:
            from app.services import gamma_move_runner as gm_runner
            if gm_runner.has_tick_work(user_id):
                await gm_runner.on_ticks(user_id, ticks)
        except Exception as exc:  # never let this kill the tick loop
            log.debug("Gamma-Unwind on_ticks failed for %s: %s", user_id, exc)
        # Then the intraday pack: its premium trail and its stop are both
        # enforced on ticks. A trailing stop that only runs while a browser is
        # open is not a trailing stop.
        try:
            from app.services import intraday_positions as id_positions
            from app.services import intraday_runner as id_runner
            if id_positions.open_positions(user_id):
                await id_runner.on_ticks(user_id, ticks)
        except Exception as exc:  # never let this kill the tick loop
            log.debug("Intraday on_ticks failed for %s: %s", user_id, exc)
        # Snapback stop observation. A 30-second REST poll cannot see a breach that
        # opens and closes between two polls, so the frozen stop rules run on ticks.
        try:
            from app.services.snapback_stop_monitor import get_stop_monitor

            sb_monitor = get_stop_monitor()
            for tick in ticks or []:
                try:
                    # Stop monitoring reads/writes the warehouse; keep SQLite
                    # contention off the event loop, preserving tick order.
                    await asyncio.to_thread(sb_monitor.on_tick, _snapback_tick(tick))
                except Exception as tick_exc:
                    log.debug("Snapback stop monitor tick failed: %s", tick_exc)
        except Exception as exc:
            log.debug("Snapback stop monitor unavailable for %s: %s", user_id, exc)

        _hand_to_simulation(user_id, ticks)

        # VECTOR observes after existing protection handlers. It is optional,
        # memory-bounded and isolated from all broker execution callbacks.
        if user_id in _vector_captures:
            try:
                _vector_ingress(user_id, account_id, ticks, received_ms, unix_ms)
            except Exception:
                _vector_transition(user_id, account_id, False)
                log.exception("VECTOR capture invalidated for %s", user_id)

        try:
            from app.api.v1.endpoints.stream import stream_manager
            await stream_manager.broadcast_to_channel(
                f"kite_ticks:{user_id}",
                {"type": "kite_ticks", "ticks": ticks},
            )
        except Exception as exc:  # never let a broadcast error kill the tick loop
            log.debug("kite tick broadcast failed for %s: %s", user_id, exc)
    return _broadcast


def _make_order_broadcaster(
    user_id: str, *, client=None, strict_monitor: bool = False,
    account_id: Optional[str] = None,
):
    async def _broadcast(order: dict) -> None:
        if account_id is not None and not _stream_matches_active_account(user_id, account_id):
            log.warning("Dropping stale Kite order update for %s from account %s", user_id, account_id)
            return
        # Confirm fills / rejections against our position registry FIRST (E).
        # Websocket delivery is best-effort, but the signed HTTP postback can
        # request strict monitor processing so it never claims a failed fill was routed.
        monitor_error = None
        try:
            from app.services.kite_engine import monitor
            monitor_client = client or await _warm_client(user_id)
            if strict_monitor:
                await monitor.on_order_update(
                    user_id, order, client=monitor_client, strict=True
                )
            else:
                await monitor.on_order_update(
                    user_id, order, client=monitor_client
                )
        except Exception as exc:
            monitor_error = exc
            log.warning("kite monitor on_order_update failed for %s: %s", user_id, exc)
        try:
            from app.api.v1.endpoints.stream import stream_manager
            await stream_manager.broadcast_to_channel(
                f"kite_orders:{user_id}",
                {"type": "kite_order_update", "order": order},
            )
        except Exception as exc:
            # UI delivery must never decide broker/position truth.
            log.debug("kite order broadcast failed for %s: %s", user_id, exc)
        if strict_monitor and monitor_error is not None:
            raise monitor_error
    return _broadcast


async def broadcast_order_update(
    user_id: str, order: dict, *, client=None, strict_monitor: bool = False
) -> None:
    """Process and publish one order update.

    The websocket callback keeps best-effort monitor processing so one bad event
    cannot kill the broker stream. The signed HTTP postback sets strict_monitor
    so its response cannot report routed=True after reconciliation failed.
    """
    await _make_order_broadcaster(
        user_id, client=client, strict_monitor=strict_monitor
    )(order)


async def ensure(user_id: str) -> Optional[KiteTicker]:
    """Serialize lifecycle changes so concurrent subscribe calls share one socket."""
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        return await _ensure_unlocked(user_id)


async def _ensure_unlocked(user_id: str) -> Optional[KiteTicker]:
    """Internal ensure; caller must hold this user's lifecycle lock."""
    existing = _tickers.get(user_id)

    acct = _accounts.get_active(user_id)
    if not acct or not acct.connected or acct.is_paper:
        # A previously running LIVE websocket does not become harmless simply
        # because the active account is now PAPER or disconnected.
        if existing is not None:
            await _stop_unlocked(user_id)
        return None

    account_id = str(getattr(acct, "id", "") or "").strip()
    if not account_id:
        if existing is not None:
            await _stop_unlocked(user_id)
        log.warning("Refusing KiteTicker with missing active account identity for %s", user_id)
        return None
    existing_account_id = str(_ticker_accounts.get(user_id) or "").strip()
    if existing is not None and existing_account_id != account_id:
        # A live ticker is authenticated with the account that created it. If
        # the user's active account changes, returning the old socket would make
        # fresh ticks/order updates from account A look like account B. Tear it
        # down and let this caller establish a new account-bound stream.
        log.warning(
            "KiteTicker account changed for %s (%s -> %s); replacing stale socket",
            user_id,
            existing_account_id or "unknown",
            account_id or "unknown",
        )
        await _stop_unlocked(user_id)
        existing = None

    if existing is not None and _credentials_rotated(existing, acct):
        # Same account, new Kite session (the daily re-login). Keep the ticker and
        # its subscription set; only the credentials change.
        log.warning("KiteTicker for %s: Kite session rotated — adopting the new token", user_id)
        _apex_transition(user_id, account_id, False)
        _pcr_stream.invalidate(user_id)
        _vector_transition(user_id, account_id, False)
        await existing.update_credentials(acct.api_key, acct.access_token)

    if existing and existing.is_active:
        return existing

    if existing is not None:
        # The ticker exists but is not running -- its `_run()` task finished
        # without `stop()` being called.
        #
        # Restart THIS one rather than building a fresh ticker. `start()` is
        # already safe to call on a finished task (it guards on the task, not on
        # the flag), and the existing object still holds `_subscribed`, which
        # `_resubscribe_all()` replays the moment it reconnects. A new ticker
        # would come up subscribed to nothing and every caller that had already
        # registered its tokens would sit there waiting for ticks that were never
        # coming.
        #
        # Before the liveness fix in ticker.py this branch was unreachable: a
        # dead task left `is_active` True, so this function returned the corpse
        # and the whole app silently ran on the 30-second REST heartbeat.
        log.warning(
            "KiteTicker for %s was not running (last error: %s) — restarting with %d instruments",
            user_id, existing.last_error or "none recorded", len(existing.status().get("subscribed") or []),
        )
        await existing.start()
        return existing
    ticker = KiteTicker(
        api_key=acct.api_key, access_token=acct.access_token,
        on_ticks=_make_broadcaster(user_id, account_id=account_id),
        on_order_update=_make_order_broadcaster(
            user_id, client=await _accounts.acquire_client(acct), account_id=account_id,
        ),
        on_status=_make_status_broadcaster(user_id, account_id=account_id),
    )
    _tickers[user_id] = ticker
    _ticker_accounts[user_id] = account_id
    try:
        await ticker.start()
    except Exception:
        await _stop_unlocked(user_id)
        raise
    return ticker


async def subscribe(user_id: str, tokens: List[int], mode: str = K.MODE_QUOTE,
                    owner: Optional[str] = None) -> dict:
    """Subscribe tokens, optionally claiming them for ``owner``.

    Passing ``owner`` opts into refcounted cleanup via :func:`release`. Callers
    that omit it keep the historical behaviour: the subscription lives until
    something unsubscribes it explicitly or the ticker restarts.
    """
    # The virtual Simulation tenant has no broker socket: its view shows the owner's real
    # prices, so its subscriptions ride the owner's ticker.
    claim = _claim_tag(user_id, owner)
    user_id = _sim_identity.owner_uid(user_id)
    ticker = await ensure(user_id)
    if not ticker:
        return {"ok": False, "message": "No connected (live) Kite account — log in first."}
    await ticker.subscribe(tokens, mode)
    tag = claim
    for t in tokens:
        _owners.setdefault((user_id, int(t)), set()).add(tag)
    return {"ok": True, **ticker.status()}


def pcr_full_tokens(user_id: str, account_id: str, now_ms: int) -> set[int]:
    """Consider only already flowing, recent full ticks on the actual owner's feed."""
    ticker = _tickers.get(user_id)
    if (ticker is None or _sim_identity.is_sim_uid(user_id)
            or _ticker_accounts.get(user_id) != account_id or not ticker.connected):
        return set()
    return {
        tick["instrument_token"] for tick in ticker.snapshot()
        if tick.get("mode") == "full" and tick.get("tradable") is True
        and type(tick.get("instrument_token")) is int
        and type(tick.get("exchange_timestamp")) is int
        and 0 <= now_ms - tick["exchange_timestamp"] * 1000 <= 3000
    }


async def start_pcr_capture(user_id: str, account_id: str, tokens: List[int],
                            *, capacity=2048, duration_ms=300000, transient=False) -> dict:
    """Internal opt-in only: reuse an existing feed without changing its modes.

    The caller must establish entitlement and verified instrument metadata
    before enrollment. This function never calls ensure/subscribe.
    """
    if _sim_identity.is_sim_uid(user_id):
        raise ValueError("capture requires the real feed owner")
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        if not _stream_matches_active_account(user_id,account_id):
            raise ValueError("active Kite account mismatch")
        ticker=_tickers.get(user_id)
        if ticker is None or not ticker.is_active or not ticker.connected:
            raise ValueError("Existing connected ticker required")
        return _pcr_stream.start(user_id,account_id,tokens,ticker.status().get("subscribed",[]),
                                 connected=ticker.connected,capacity=capacity,duration_ms=duration_ms,transient=transient)


def pcr_capture_status(user_id: str, account_id: str) -> dict:
    """Internal status; account rotation invalidates, never joins new streams."""
    if not _stream_matches_active_account(user_id,account_id):
        raise ValueError("active Kite account mismatch")
    return _pcr_stream.status(user_id,account_id)


async def flush_pcr_capture(user_id: str, account_id: str, *, guard=None) -> dict:
    """Persist a staged immutable batch away from the ticker reader.

    Caller must revalidate account ownership and entitlement. Previously
    captured data may be saved after disconnection, but never re-scoped.
    """
    if _sim_identity.is_sim_uid(user_id) or not _accounts.get(user_id,account_id):
        raise ValueError("owned real account required")
    from app.services import pcr_stream_archive
    t=_pcr_stream.binding(user_id,account_id)
    if t.transient:
        raise ValueError("Transient capture cannot be persisted")
    if t.flushing:
        raise ValueError("Capture persistence already in progress")
    t.flushing=True
    try:
        capture_id,frames=_pcr_stream.stage(user_id,account_id)
        if not frames:
            return {"saved":0,"capture_id":capture_id}
        # Cancellation leaves the staged batch available for idempotent retry.
        result=await asyncio.to_thread(pcr_stream_archive.persist,user_id,account_id,capture_id,frames,**({"guard":guard} if guard is not None else {}))
        _pcr_stream.acknowledge(user_id,account_id,capture_id,frames)
        return result
    finally:
        t.flushing=False


async def stop_pcr_capture(user_id: str, account_id: str, *, guard=None) -> dict:
    """Stop accepting frames, then durably flush before removing the tap."""
    if _sim_identity.is_sim_uid(user_id) or not _accounts.get(user_id,account_id):
        raise ValueError("owned real account required")
    t=_pcr_stream.binding(user_id,account_id)
    if t.transient:
        raise ValueError("Transient capture requires identity-fenced cleanup")
    _pcr_stream.invalidate(user_id)
    saved=0
    while True:
        result=await flush_pcr_capture(user_id,account_id,**({"guard":guard} if guard is not None else {}))
        saved+=0 if result.get("deduplicated") else result["saved"]
        if not result["saved"]:
            break
    _pcr_stream.close(user_id,account_id)
    return {"started":False,"newly_saved_frames":saved}


async def start_apex_capture(user_id: str, account_id: str,
                                  tokens: List[int], capacity: int = 4096, *,
                                  forward_partial_ticks: bool = False) -> dict:
    """Start an explicit account-scoped research buffer on the existing socket."""
    if _sim_identity.is_sim_uid(user_id):
        raise ValueError("capture requires the real feed owner")
    capture = Capture(tokens, capacity, forward_partial_ticks=forward_partial_ticks)
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        if user_id in _apex_captures:
            raise ValueError("capture already started")
        acct = _accounts.get_active(user_id)
        if (not acct or not acct.connected or acct.is_paper or
                str(getattr(acct, "id", "")) != account_id):
            raise ValueError("active Kite account mismatch")
        ticker = await _ensure_unlocked(user_id)
        if ticker is None or not _stream_matches_active_account(user_id, account_id):
            raise ValueError("Kite feed unavailable")
        capture.transition(ticker.connected)
        _apex_captures[user_id] = (account_id, capture)
        for t in capture.tokens:
            _owners.setdefault((user_id, t), set()).add(_APEX_OWNER)
        try:
            await ticker.subscribe(sorted(capture.tokens), K.MODE_FULL)
            if not _stream_matches_active_account(user_id, account_id):
                raise ValueError("Kite account changed during capture start")
        except BaseException:
            _apex_captures.pop(user_id, None)
            capture.transition(False)
            await release(user_id, sorted(capture.tokens), _APEX_OWNER)
            raise
        return capture.status()


def apex_capture_status(user_id: str, account_id: str) -> dict:
    binding = _apex_captures.get(user_id)
    if not binding or binding[0] != account_id or not _stream_matches_active_account(user_id, account_id):
        return {"started": False}
    return {"started": True, **binding[1].status()}


def drain_apex_capture(user_id: str, account_id: str):
    binding = _apex_captures.get(user_id)
    if not binding or binding[0] != account_id or not _stream_matches_active_account(user_id, account_id):
        raise ValueError("capture account mismatch or inactive capture")
    return binding[1].drain()


async def stop_apex_capture(user_id: str, account_id: str) -> dict:
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        binding = _apex_captures.get(user_id)
        if binding is None:
            return {"started": False}
        if binding[0] != account_id or not _stream_matches_active_account(user_id, account_id):
            raise ValueError("capture account mismatch")
        _apex_captures.pop(user_id, None)
        capture = binding[1]
        capture.transition(False)
        await release(user_id, sorted(capture.tokens), _APEX_OWNER)
        return {"started": False, "discarded_buffered": capture.status()["buffered"]}


async def start_vector_capture(user_id: str, account_id: str,
                               tokens: List[int], capacity: int = 4096) -> dict:
    """Explicit research-only capture, independent of Apex ownership."""
    if _sim_identity.is_sim_uid(user_id):
        raise ValueError("capture requires real feed owner")
    capture = Capture(tokens, capacity, forward_partial_ticks=True)
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        if user_id in _vector_captures:
            raise ValueError("VECTOR capture already started")
        acct = _accounts.get_active(user_id)
        if (not acct or not acct.connected or acct.is_paper or
                str(getattr(acct, "id", "")) != account_id):
            raise ValueError("active Kite account mismatch")
        ticker = await _ensure_unlocked(user_id)
        if ticker is None or not _stream_matches_active_account(user_id, account_id):
            raise ValueError("Kite feed unavailable")
        capture.transition(ticker.connected)
        _vector_captures[user_id] = (account_id, capture)
        for t in capture.tokens:
            _owners.setdefault((user_id, t), set()).add(_VECTOR_OWNER)
        try:
            await ticker.subscribe(sorted(capture.tokens), K.MODE_FULL)
            if not _stream_matches_active_account(user_id, account_id):
                raise ValueError("Kite account changed during VECTOR capture start")
        except BaseException:
            _vector_captures.pop(user_id, None)
            capture.transition(False)
            if _ticker_accounts.get(user_id) == account_id:
                await release(user_id, sorted(capture.tokens), _VECTOR_OWNER)
            raise
        return capture.status()


def vector_capture_status(user_id: str, account_id: str) -> dict:
    binding = _vector_captures.get(user_id)
    if not binding or binding[0] != account_id or not _stream_matches_active_account(user_id, account_id):
        return {"started": False}
    return {"started": True, **binding[1].status()}


def drain_vector_capture(user_id: str, account_id: str):
    binding = _vector_captures.get(user_id)
    if not binding or binding[0] != account_id or not _stream_matches_active_account(user_id, account_id):
        raise ValueError("VECTOR capture account mismatch or inactive")
    return binding[1].drain()


async def stop_vector_capture(user_id: str, account_id: str) -> dict:
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        binding = _vector_captures.get(user_id)
        if binding is None:
            return {"started": False}
        if binding[0] != account_id or not _stream_matches_active_account(user_id, account_id):
            raise ValueError("VECTOR capture account mismatch")
        _vector_captures.pop(user_id, None)
        binding[1].transition(False)
        await release(user_id, sorted(binding[1].tokens), _VECTOR_OWNER)
        return {"started": False, "discarded_buffered": binding[1].status()["buffered"]}


async def unsubscribe(user_id: str, tokens: List[int], *, force: bool = False) -> dict:
    """Stop streaming these tokens.

    The caller is normally a client tidying up its own view -- the frontend
    reconciler dropping a chart nobody is looking at. That must not blind a
    running strategy that is watching the same token for an exit, so a token a
    named owner still claims is kept, and only the caller's own untagged claim
    goes.

    ``force`` is the operator's override: drop it regardless of who wants it.
    """
    if _sim_identity.is_sim_uid(user_id):
        # The simulation view shares the owner's feed; tidying up its own chart must not
        # blind the live view, so the shared subscription is left for the owner's reconciler.
        return {"ok": True, "message": "Simulation shares the owner's feed"}
    kept: List[int] = []
    drop: List[int] = []
    for t in tokens:
        key = (user_id, int(t))
        claimed = {o for o in _owners.get(key, set()) if o != _ANY}
        if claimed and not force:
            _owners[key].discard(_ANY)          # the caller is done, the owner is not
            kept.append(int(t))
            continue
        _owners.pop(key, None)
        drop.append(int(t))

    ticker = _tickers.get(user_id)
    if not ticker:
        return {"ok": True, "message": "No active ticker"}
    if drop:
        _pcr_stream.subscription_removed(user_id,drop)
        await ticker.unsubscribe(drop)
    out = {"ok": True, **ticker.status()}
    if kept:
        # Say so rather than reporting a clean success: a caller that asked for a
        # token to go and was refused should be able to see that in the reply.
        out["kept_for_owners"] = {str(t): sorted(_owners.get((user_id, t), set()))
                                  for t in kept}
    return out


async def release(user_id: str, tokens: List[int], owner: str) -> dict:
    """Drop ``owner``'s claim, unsubscribing only what nobody else wants.

    A token is unsubscribed only when ``owner`` was its last remaining claimant.
    A token that any untagged caller subscribed is never unsubscribed here, and a
    token this registry has never seen is left alone: not knowing who wants a
    token is a reason to keep it, not to drop it.
    """
    claim = _claim_tag(user_id, owner)
    user_id = _sim_identity.owner_uid(user_id)       # the virtual tenant's claims live under its owner's token
    drop: List[int] = []
    for t in tokens:
        key = (user_id, int(t))
        owners = _owners.get(key)
        if owners is None:
            continue
        owners.discard(claim)
        if not owners:
            drop.append(int(t))
    if not drop:
        return {"ok": True, "unsubscribed": []}
    # The claims for these tokens are already gone, so force is not overriding
    # anybody -- it just stops unsubscribe() from re-deciding what we decided.
    result = await unsubscribe(user_id, drop, force=True)
    return {**result, "unsubscribed": drop}


def owners_of(user_id: str, token: int) -> Set[str]:
    """Test/diagnostic hook: who currently claims this token."""
    return set(_owners.get((user_id, int(token)), set()))


async def stop(user_id: str) -> dict:
    async with _lifecycle_locks.setdefault(user_id, asyncio.Lock()):
        return await _stop_unlocked(user_id)


async def _stop_unlocked(user_id: str) -> dict:
    """Stop a ticker while its lifecycle lock is already held."""
    _pcr_stream.invalidate(user_id)
    binding = _apex_captures.pop(user_id, None)
    if binding is not None:
        binding[1].transition(False)
    vector_binding = _vector_captures.pop(user_id, None)
    if vector_binding is not None:
        vector_binding[1].transition(False)
    ticker = _tickers.pop(user_id, None)
    _ticker_accounts.pop(user_id, None)
    # The ticker's own subscription set dies with it, so the claims must go too.
    for key in [k for k in _owners if k[0] == user_id]:
        _owners.pop(key, None)
    if ticker:
        await ticker.stop()
        # Browsers must not keep showing the last prices as live.
        await publish_stream_status(user_id)
    return {"ok": True}


def known_users() -> List[str]:
    """Every user with a ticker in this process. For the operator runtime view."""
    return sorted(_tickers.keys())


def status(user_id: str) -> dict:
    user_id = _sim_identity.owner_uid(user_id)        # the virtual tenant reads the owner's feed
    ticker = _tickers.get(user_id)
    if not ticker:
        return {"active": False, "connected": False, "subscribed": [],
                "tick_count": 0, "last_tick_ms": 0, "account_id": None}
    return {
        **ticker.status(),
        "account_id": _ticker_accounts.get(user_id),
    }


async def _ensure_live_streams() -> None:
    """Open the order/tick stream for every live account that has a usable session.

    ``ensure`` is only ever called by a subscribe, and the subscribers are the browser
    (when its token set changes) and strategies that already hold a position or a
    watchlist. On a headless boot (nobody has the Kite tab open, no position yet, Gamma
    without a watchlist) nothing opened the websocket, so the broker's order postbacks
    had nowhere to land: a SuperTrend entry that filled stayed PENDING with no stop at the
    broker until the next five-minute scan replayed the order book. The stream is how a
    fill is confirmed, so it is brought up for the account itself rather than waiting for
    a subscriber. Accounts without a live token are skipped: a ticker built on an expired
    token only reconnect-loops against HTTP 403.
    """
    try:
        _accounts.bootstrap()
        stored = _accounts.all_accounts()
    except Exception as exc:  # noqa: BLE001 - an unreadable registry opens nothing
        log.warning("Ticker watchdog: account registry unreadable (%s)", exc)
        return
    for acct in stored:
        if (acct.is_paper or not acct.is_active or not acct.connected
                or not acct.token_is_live or acct.user_id in _tickers):
            continue
        log.warning("Ticker watchdog: no stream for %s (account %s) — opening it",
                    acct.user_id, acct.id)
        try:
            await ensure(acct.user_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            # One account's refusal must not leave the others without a stream.
            log.exception("Ticker watchdog could not open the stream for %s — continuing",
                          acct.user_id)


async def supervise_once() -> None:
    """One watchdog pass: open the stream where there is none, repair where it died."""
    await _ensure_live_streams()
    for uid, ticker in list(_tickers.items()):
        bound_account = _ticker_accounts.get(uid)
        if bound_account and not _stream_matches_active_account(uid, bound_account):
            # Account switch/disconnect can happen without a new subscribe.
            # Even a healthy old websocket must stop promptly.
            log.warning(
                "Ticker watchdog: stopping stale stream for %s (account %s)",
                uid, bound_account,
            )
            await stop(uid)
            continue
        if not ticker.died:
            # A live-looking ticker can still be useless: re-login issues
            # a new access token and the old one never reconnects.
            try:
                active = _accounts.get_active(uid)
            except Exception:  # noqa: BLE001
                active = None
            if active is not None and _credentials_rotated(ticker, active):
                log.warning(
                    "Ticker watchdog: %s holds a superseded Kite session — rotating", uid,
                )
                await ensure(uid)
            continue
        log.warning(
            "Ticker watchdog: %s stream had died (%s) — restarting",
            uid, ticker.last_error or "no error recorded",
        )
        await ensure(uid)


async def supervise(interval: float = 30.0) -> None:
    """Keep the broker stream up: open it for a live account that has none, restart one
    whose stream has died, and rotate one holding a superseded session.

    :func:`ensure` already revives a dead ticker, but only when something calls
    it — and its only caller is a subscribe, which the frontend issues when its
    token set CHANGES. A stream that died mid-session therefore stayed dead until
    somebody reloaded the page, and that is precisely the case that matters: an
    operator watching a board of live prices has no reason to touch anything, so
    nothing triggers the repair. Meanwhile every price falls back to the
    30-second REST heartbeat and still looks alive.

    Only a ``died`` ticker is touched — started, never stopped, not running. A
    ticker someone deliberately stopped has ``_active`` cleared and is therefore
    not ``died``, so this never fights an operator who shut the feed off.
    """
    while True:
        try:
            await supervise_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            # A watchdog that dies on a bad iteration is worse than no watchdog,
            # because the thing it was watching is now unwatched AND silent.
            log.exception("Ticker watchdog iteration failed — continuing")
        await asyncio.sleep(interval)


def _cancel_simulation_feed() -> None:
    for task in list(_sim_feed_tasks.values()):
        try:
            task.cancel()
        except RuntimeError:                      # its loop is already closed
            pass
    _sim_feed_tasks.clear()
    _sim_feed_pending.clear()


async def stop_all() -> None:
    _cancel_simulation_feed()
    for uid in list(_tickers.keys()):
        await stop(uid)


def clear() -> None:
    """Test hook — drop references without awaiting (no live sockets in tests)."""
    _tickers.clear()
    _ticker_accounts.clear()
    _lifecycle_locks.clear()
    for _, capture in _apex_captures.values():
        capture.transition(False)
    _apex_captures.clear()
    _pcr_stream.clear()
    _owners.clear()
    _cancel_simulation_feed()
