"""Reads the facts behind the day-one exposure envelope, then asks the rule.

:mod:`app.core.live_minimum` is deliberately pure: limits and numbers in, a
verdict out. This module is the other half -- it goes and reads the numbers from
the systems that own them, so a failure to read one shows up as an UNKNOWN input
(which the rule refuses) rather than as a limit that quietly answered "fine":

* open gross exposure and the lot size come from the fill-ledger inventory
  (``kite_inventory``), through the strict reader that raises on a database error;
* today's realised loss comes from the same account-level reading the
  daily-loss circuit breaker uses, and the breaker's own hard-halt figure is the
  default loss budget, so the two can never disagree about what "too much" is;
* the capital the order is measured against is the broker-verified figure the
  canonical executor already insisted on, never a caller-supplied one.

Only exposure-increasing entries on a live broker transport come through here.
The SafetySupervisor (safe mode, recovery state, unresolved intents, kill
switch, the loss halt itself, external exposure) has already been asked by the
time this runs, so the system-state half of the envelope is not asked again.
"""
from __future__ import annotations

import inspect
import logging
import math
from typing import Any, Mapping

from app.core.live_minimum import (
    DAILY_LOSS_ENV,
    DEFAULT_MAX_DEPLOYED_PCT,
    GROSS_EXPOSURE_ENV,
    MAX_DEPLOYED_PCT_ENV,
    MAX_LOTS_ENV,
    LiveMinimumEnvelope,
    LiveMinimumVerdict,
    check_order,
    configured_deployed_pct,
    configured_envelope,
)

from app.core.quantities import exact_quantity

log = logging.getLogger(__name__)

__all__ = [
    "evaluate_entry",
    "resolve_envelope",
    "open_gross_exposure",
    "describe_envelope",
]

#: Intent states that mean the order has already gone out. A repeat of the same
#: signal then resolves to the existing intent in the journal; the envelope must
#: not turn that idempotent replay into a refusal.
_PLACED_STATES = frozenset({"SUBMITTED", "FILLED", "PARTIAL", "ACKNOWLEDGED"})

#: Payload keys that may carry the order's unit price, in preference order.
_PRICE_KEYS = ("limit_price", "price", "entry_price")


def _is_replay_of_placed_intent(request: Any) -> bool:
    try:
        from app.services.kite_engine import order_journal

        key = order_journal.make_key(
            uid=request.uid,
            account_id=request.account_id,
            strategy_id=request.strategy_id,
            generation_id=request.generation_id,
            signal_id=request.signal_id,
            exchange=request.exchange,
            symbol=request.symbol,
            side=request.side,
        )
        existing = order_journal.get(key)
    except Exception:  # noqa: BLE001 - an unreadable journal is not a replay
        return False
    return existing is not None and str(existing.state) in _PLACED_STATES


def _read_inventory(request: Any) -> list[dict] | None:
    try:
        from app.services import db

        return list(db.get_inventory_all_strict(request.account_id, request.uid))
    except Exception as exc:  # noqa: BLE001 - unreadable is unknown, never "flat"
        log.warning("live-minimum: inventory unreadable: %s", exc)
        return None


def open_gross_exposure(rows: list[dict] | None) -> float | None:
    """Capital deployed in open positions: ``sum(|net qty| x average cost)``.

    ``None`` when it cannot be established -- an unreadable inventory, a held
    row with no cost basis, or a row the ledger has flagged as contradictory.
    """
    if rows is None:
        return None
    total = 0.0
    for row in rows:
        if not isinstance(row, Mapping):
            return None
        quantity = row.get("net_quantity")
        reconciliation = row.get("reconciliation_required", 0)
        if type(quantity) is not int or type(reconciliation) not in (int, bool) or reconciliation:
            return None
        if not quantity:
            continue
        raw_cost = row.get("average_cost")
        if isinstance(raw_cost, bool):
            return None
        try:
            cost = float(raw_cost)
            value = abs(quantity) * cost
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(value) or value <= 0:
            return None
        total += value
    return round(total, 2) if math.isfinite(total) else None


def _order_value(request: Any, order_value: float | None) -> float | None:
    """Use valid approved capital, or priced notional only if approval is absent."""
    quantity = getattr(request, "quantity", None)
    if type(quantity) is not int or not 0 < quantity <= 2**63 - 1:
        return None
    try:
        if order_value is not None:
            if type(order_value) not in (int, float):
                return None
            value = float(order_value)
        else:
            price = getattr(request, "price", None)
            if type(price) not in (int, float) or not math.isfinite(price) or price <= 0:
                return None
            value = float(price) * quantity
        return value if math.isfinite(value) and value > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _unit_price(request: Any, order_value: float | None) -> float | None:
    """Read explicit unit-price evidence; committed margin is not a price."""
    quantity = getattr(request, "quantity", None)
    if type(quantity) is not int or not 0 < quantity <= 2**63 - 1:
        return None
    payload = getattr(request, "payload", None)
    if payload is not None and not isinstance(payload, Mapping):
        return None
    payload = payload or {}
    for candidate in (getattr(request, "price", None),
                      *(payload.get(k) for k in _PRICE_KEYS)):
        if candidate is None:
            continue
        if type(candidate) not in (int, float):
            return None
        try:
            price = float(candidate)
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(price) or price < 0:
            return None
        if price > 0:
            return price
    # Capital can be margin, not the per-unit transaction value. Do not
    # invent a price from that value when evaluating an existing position.
    return None


def _averaging_down(rows: list[dict] | None, request: Any,
                    unit_price: float | None) -> bool | None:
    """Refuse ambiguous inventory before assessing same-direction additions.

    The current ledger key lacks exchange and product. A same-symbol row on
    another exchange is a collision, not evidence that this instrument is flat.
    """
    if not isinstance(rows, list) or any(not isinstance(row, Mapping) for row in rows):
        return None
    side = str(getattr(request, "side", "") or "").upper()
    symbol = getattr(request, "symbol", None)
    exchange = getattr(request, "exchange", None)
    if side not in {"BUY", "SELL"} or not isinstance(symbol, str) or not symbol.strip() or not isinstance(exchange, str) or not exchange.strip():
        return None
    matches = [row for row in rows if row.get("symbol") == symbol]
    if not matches:
        return False
    if len(matches) != 1:
        return None
    held = matches[0]
    net = held.get("net_quantity")
    reconciliation = held.get("reconciliation_required")
    if type(net) is not int or abs(net) > 2**63 - 1 or type(reconciliation) not in (int, bool) or reconciliation != 0:
        return None
    if held.get("exchange") != exchange:
        return None
    if not ((side == "BUY" and net > 0) or (side == "SELL" and net < 0)):
        return False
    try:
        raw_cost = held.get("average_cost")
        if type(raw_cost) not in (int, float) or type(unit_price) not in (int, float):
            return None
        cost = float(raw_cost)
        price = float(unit_price)
        if not math.isfinite(cost) or not math.isfinite(price) or cost <= 0 or price <= 0:
            return None
    except (TypeError, ValueError, OverflowError):
        return None
    return price < cost if side == "BUY" else price > cost


def _daily_loss(uid: str, *, unrealized_inr: float | None = None, require_mtm: bool = False) -> tuple[float | None, float | None]:
    """Read finite numeric daily P&L and the account's hard-halt size."""
    try:
        from app.services import live_safety

        if require_mtm:
            if type(unrealized_inr) not in (int, float) or not math.isfinite(unrealized_inr):
                return None, None
            state = live_safety.daily_loss_state(uid=uid, unrealized_inr=unrealized_inr)
            if state.get("mtm_known") is not True:
                return None, None
        else:
            state = live_safety.daily_loss_state(uid=uid)
        raw_pnl, raw_halt = state["pnl_inr"], state["hard_halt_inr"]
        if type(raw_pnl) not in (int, float) or type(raw_halt) not in (int, float):
            return None, None
        pnl = float(raw_pnl)
        halt = abs(float(raw_halt))
        if not math.isfinite(pnl) or not math.isfinite(halt):
            return None, None
    except Exception as exc:  # noqa: BLE001 - a failed risk read is never zero loss
        log.warning("live-minimum: daily loss unreadable: %s", exc)
        return None, None
    return max(0.0, -pnl), (halt if halt > 0 else None)


async def _fresh_daily_loss(request: Any, broker_client: Any) -> tuple[float | None, float | None]:
    """Live entry must measure loss using its own account's fresh broker book."""
    try:
        from app.services import live_safety

        account = getattr(request, "account_id", None)
        uid = getattr(request, "uid", None)
        if (not isinstance(account, str) or not account.strip()
                or not isinstance(uid, str) or not uid.strip()
                or getattr(broker_client, "_account_id", None) != account):
            return None, None
        mtm = await live_safety.refresh_open_mtm(uid, broker_client)
        return _daily_loss(uid, unrealized_inr=mtm, require_mtm=True)
    except Exception as exc:
        log.warning("live-minimum: fresh broker MTM unavailable: %s", exc)
        return None, None


async def _lot_size(request: Any, rows: list[dict] | None, broker_client: Any) -> int | None:
    """Lot size, only asked for when the operator capped lots.

    The cap exists to catch a sizing bug, so it must not take the sizing path's own
    word for the lot: the broker's instrument dump is authoritative. The caller's
    payload (and the ledger's recorded lot) are consulted only as a cross-check, or as
    the sole source when the broker client offers no lookup at all. Sources that are
    known and disagree, a lookup that fails, and a lookup that does not know the
    instrument are all UNKNOWN, which refuses the entry.
    """
    symbol = getattr(request, "symbol", None)
    exchange = getattr(request, "exchange", None)
    if not isinstance(symbol, str) or not symbol.strip() or not isinstance(exchange, str) or not exchange.strip():
        return None
    payload = getattr(request, "payload", None)
    if payload is not None and not isinstance(payload, Mapping):
        return None
    if not isinstance(rows, list) or any(not isinstance(row, Mapping) for row in rows):
        return None
    raw_declared = (payload or {}).get("lot_size")
    declared = exact_quantity(raw_declared)
    if raw_declared is not None and not declared:
        return None

    matches = [row for row in rows if row.get("symbol") == symbol]
    if len(matches) > 1:
        return None
    held_row = matches[0] if matches else None
    held = None
    if held_row is not None:
        reconciliation = held_row.get("reconciliation_required")
        if (held_row.get("exchange") != exchange
                or type(reconciliation) not in (int, bool) or reconciliation != 0):
            return None
        raw_held = held_row.get("lot_size")
        # Zero is the ledger schema's sentinel for an unrecorded lot size.
        if raw_held is not None and not (type(raw_held) is int and raw_held == 0):
            held = exact_quantity(raw_held)
            if not held:
                return None

    lookup = getattr(broker_client, "instrument_lot_sizes", None)
    if callable(lookup):
        try:
            key = f"{request.exchange}:{request.symbol}"
            found = lookup([key])
            if inspect.isawaitable(found):
                found = await found
            broker = exact_quantity((found or {}).get(key))
        except Exception as exc:  # noqa: BLE001
            log.warning("live-minimum: lot size lookup failed for %s: %s", request.symbol, exc)
            return None
        if not broker:
            return None
        if any(other is not None and other != broker for other in (declared, held)):
            log.warning(
                "live-minimum: lot size for %s disagrees (broker %s, payload %s, ledger %s)",
                request.symbol, broker, declared, held)
            return None
        return broker

    known = {size for size in (held, declared) if size is not None}
    if len(known) != 1:
        return None
    return known.pop()


def resolve_envelope(
    explicit: LiveMinimumEnvelope,
    *,
    hard_halt_inr: float | None,
    available_capital: float | None,
    open_gross: float | None,
    deployed_pct: float = DEFAULT_MAX_DEPLOYED_PCT,
) -> LiveMinimumEnvelope:
    """Explicit limits win; anything the operator left out is derived.

    A limit the operator set but got wrong is never overwritten by a derived
    one -- ``explicit.invalid`` carries through and refuses the entry.
    """
    def finite(value):
        try:
            return type(value) in (int, float) and math.isfinite(value)
        except OverflowError:
            return False

    sources = dict(explicit.sources)

    daily = explicit.daily_loss_budget
    if (daily is None and DAILY_LOSS_ENV not in explicit.invalid
            and finite(hard_halt_inr) and hard_halt_inr > 0):
        daily = float(hard_halt_inr)
        sources["daily_loss_budget"] = "derived: the account's daily-loss hard halt"

    gross = explicit.gross_exposure_limit
    if (gross is None and GROSS_EXPOSURE_ENV not in explicit.invalid
            and finite(available_capital) and available_capital > 0
            and finite(open_gross) and open_gross >= 0
            and finite(deployed_pct) and 0 < deployed_pct <= 100):
        candidate = round((float(available_capital) + float(open_gross)) * (deployed_pct / 100.0), 2)
        if math.isfinite(candidate) and candidate > 0:
            gross = candidate
            sources["gross_exposure_limit"] = (
                f"derived: {deployed_pct:g}% of broker-verified capital"
            )

    return LiveMinimumEnvelope(
        daily_loss_budget=daily,
        gross_exposure_limit=gross,
        max_lots=explicit.max_lots,
        invalid=explicit.invalid,
        sources=sources,
    )


async def evaluate_entry(
    *,
    request: Any,
    order_value: float | None,
    available_capital: float | None,
    broker_client: Any = None,
    env: Mapping[str, str] | None = None,
) -> LiveMinimumVerdict:
    """Does this exposure-increasing order fit the day-one envelope?

    Every input that cannot be read is passed on as ``None`` and refuses.
    """
    if _is_replay_of_placed_intent(request):
        return LiveMinimumVerdict(allowed=True)

    order_value = _order_value(request, order_value)
    explicit = configured_envelope(env)
    rows = _read_inventory(request)
    gross = open_gross_exposure(rows)
    loss, hard_halt = await _fresh_daily_loss(request, broker_client)
    envelope = resolve_envelope(
        explicit,
        hard_halt_inr=hard_halt,
        available_capital=available_capital,
        open_gross=gross,
        deployed_pct=configured_deployed_pct(env),
    )

    lot = None
    if envelope.max_lots is not None:
        lot = await _lot_size(request, rows, broker_client)

    verdict = check_order(
        quantity=int(request.quantity),
        minimum_executable_quantity=lot,
        order_value=order_value,
        open_gross_exposure=gross,
        realised_loss_today=loss,
        is_averaging_down=_averaging_down(rows, request, _unit_price(request, order_value)),
        envelope=envelope,
        max_lots=envelope.max_lots,
        require_system_state=False,
    )
    if not verdict.allowed:
        log.warning(
            "live-minimum refused %s %s x%s for %s: %s",
            request.side, request.symbol, request.quantity, request.strategy_id,
            verdict.message(),
        )
    return verdict


def describe_envelope(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """What an operator needs to know about the envelope without placing an order."""
    explicit = configured_envelope(env)
    hard_halt = None
    try:
        from app.services import live_safety

        hard_halt = abs(float(live_safety.daily_loss_config().hard_halt_inr)) or None
    except Exception:  # noqa: BLE001
        pass
    return {
        "explicit": explicit.as_dict(),
        "daily_loss_budget_default": hard_halt,
        "max_deployed_pct": configured_deployed_pct(env),
        "environment": {
            "daily_loss": DAILY_LOSS_ENV,
            "gross_exposure": GROSS_EXPOSURE_ENV,
            "max_deployed_pct": MAX_DEPLOYED_PCT_ENV,
            "max_lots": MAX_LOTS_ENV,
        },
    }
