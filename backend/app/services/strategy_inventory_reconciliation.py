"""Conservative reconciliation of exclusive *recorded ledger* cost basis.

Not an account statement, strategy trade ledger, or a promotion gate. A symbol
is eligible only when its entire retained history has a single recorded
strategy, exchange and product, terminal reconciled orders and a matching
inventory projection. Never allocate shared inventory by exit origin.
"""
from __future__ import annotations

from collections import defaultdict, Counter
from decimal import Decimal, InvalidOperation
import json
import time

from app.services import db
from app.services.kite_engine.order_journal import (
    CAPITAL_HOLD_FILTER, CAPITAL_HOLD_STATES, CAPITAL_EVIDENCE_MAX_AGE_MS,
)
from app.services.strategy_execution_attribution import (
    _classify, _group, _money, _rows, STRATEGIES,
)
from app.services.simulation.identity import is_sim_uid, is_sim_account_id, sim_account_id
from app.services.kite_engine.product_fence import _product as parse_product_evidence

TOLERANCE = Decimal("0.01")
TERMINAL = {"FILLED", "CANCELLED"}
PRODUCTS = {"MIS", "NRML", "CNC"}


def _near(a: Decimal, b: Decimal) -> bool:
    return abs(a-b) <= TOLERANCE


def _product(intent: dict) -> str:
    try:
        payload = json.loads(intent["payload_json"])
        value = payload.get("product") if isinstance(payload, dict) else None
    except (ValueError, TypeError):
        return ""
    return value if isinstance(value, str) and value in PRODUCTS else ""


def _product_evidence_matches(fill: dict, journal_product: str) -> bool:
    """Do not certify exclusive inventory from a contradictory mutable journal."""
    try:
        raw = parse_product_evidence(json.loads(fill.get("raw_json", "{}")))
        frozen = parse_product_evidence({"product": fill.get("product_identity", "")})
        return bool(journal_product) and all(
            value is None or value == journal_product for value in (raw, frozen))
    except (ValueError, TypeError):
        return False


def evaluate_holding(fills: list[dict], orders: dict[str, list[dict]],
                     inventory: dict | None, related_intents: list[dict],
                     has_conflict: bool) -> dict:
    """Independently recompute average cost; refuse incomplete ownership.

    Entire symbol history is deliberately conservative: even disjoint epochs
    with different strategy owners are refused until flat checkpoints and
    product-aware inventory are available.
    """
    reasons = set()
    if not fills:
        reasons.add("NO_RETAINED_FILL_HISTORY")
    if has_conflict:
        reasons.add("HISTORICAL_LEDGER_CONFLICT")
    if inventory is None:
        reasons.add("INVENTORY_PROJECTION_MISSING")
    elif inventory["reconciliation_required"]:
        reasons.add("INVENTORY_RECONCILIATION_REQUIRED")
    groups, products, exchanges = set(), set(), set()
    by_order = defaultdict(list)
    fee_sources = set()
    net = 0
    avg = Decimal(0)
    gross = Decimal(0)
    fees = Decimal(0)
    recorded = Decimal(0)
    stamps = {}
    # Ledger arrival order is not evidence of exchange order. A missing stamp
    # or a same-time cross-order tie is explicitly ambiguous.
    for fill in fills:
        try:
            qty = fill["signed_quantity"]
            price, fee = _money(fill["price"]), _money(fill["fees"])
            if (type(qty) is not int or not qty or price <= 0 or fee < 0
                    or fill["side"] != ("BUY" if qty > 0 else "SELL")):
                raise ValueError("invalid fill")
            stamp = fill["exchange_ts_ms"]
            if type(stamp) is not int or stamp <= 0:
                reasons.add("EXCHANGE_TIME_UNAVAILABLE")
            elif stamp in stamps and stamps[stamp] != fill["order_id"]:
                reasons.add("CROSS_ORDER_TIMESTAMP_TIE")
            stamps[stamp] = fill["order_id"]
            group, link, intent = _classify(fill, orders.get(fill["order_id"], []))
            if intent is None or group not in set(STRATEGIES.values()):
                reasons.add("UNATTRIBUTED_OR_OTHER_STRATEGY_FILL")
            else:
                groups.add(group)
                journal_product = _product(intent)
                products.add(journal_product)
                if not _product_evidence_matches(fill,journal_product):
                    reasons.add("PRODUCT_EVIDENCE_CONFLICT_OR_MISSING")
                if (intent["state"] not in TERMINAL or intent["reconciliation_required"]
                        or intent["projection_pending"]):
                    reasons.add("ORDER_NOT_TERMINAL_RECONCILED")
            exchanges.add(fill["exchange"])
            by_order[fill["order_id"]].append(fill)
            fee_sources.add(fill["fees_source"] or "MISSING")
            row_gross = Decimal(0)
            if net == 0 or (net > 0) == (qty > 0):
                avg = (avg*abs(net)+price*abs(qty))/(abs(net)+abs(qty))
            else:
                closed = min(abs(net), abs(qty))
                row_gross = (price-avg)*closed*(1 if net > 0 else -1)
                gross += row_gross
                if abs(qty) > abs(net):
                    # No explicit opening/closing split for a reversal.
                    reasons.add("POSITION_REVERSAL_UNALLOCATED")
                    avg = price
                elif abs(qty) == abs(net):
                    avg = Decimal(0)
            net += qty
            fees += fee
            row_recorded = _money(fill["realized_delta"])
            recorded += row_recorded
            if not _near(row_recorded, row_gross-fee):
                reasons.add("INCREMENT_REALIZED_DELTA_MISMATCH")
        except (ValueError, TypeError, InvalidOperation, KeyError, ArithmeticError):
            reasons.add("INVALID_LEDGER_VALUE")

    if len(groups) != 1:
        reasons.add("STRATEGY_OWNERSHIP_NOT_EXCLUSIVE")
    if len(products) != 1 or "" in products:
        reasons.add("PRODUCT_IDENTITY_NOT_EXCLUSIVE")
    if len(exchanges) != 1 or (inventory and inventory["exchange"] not in exchanges):
        reasons.add("EXCHANGE_IDENTITY_NOT_EXCLUSIVE")
    for intent in related_intents:
        if (intent["reconciliation_required"] or intent["projection_pending"]
                or intent["state"] not in {"FILLED", "CANCELLED", "REJECTED"}):
            reasons.add("UNSETTLED_SYMBOL_INTENT")
        if intent["observed_quantity"] and intent["order_id"] not in by_order:
            reasons.add("OBSERVED_ORDER_MISSING_LEDGER_FILLS")
    for order_id, increments in by_order.items():
        matches = orders.get(order_id, [])
        if len(matches) != 1:
            continue
        intent = matches[0]
        try:
            prior_qty = 0
            prior_value = Decimal(0)
            prior_stamp = 0
            for fill in sorted(increments, key=lambda row: row["cumulative_quantity"]):
                cq = fill["cumulative_quantity"]
                cv = _money(fill["cumulative_value"])
                if (type(cq) is not int or cq <= prior_qty
                        or cq-prior_qty != abs(fill["signed_quantity"]) or cv <= prior_value
                        or not _near(cv-prior_value, abs(fill["signed_quantity"])*_money(fill["price"]))
                        or fill["exchange_ts_ms"] < prior_stamp):
                    reasons.add("ORDER_INCREMENT_CHAIN_MISMATCH")
                prior_qty, prior_value, prior_stamp = cq, cv, fill["exchange_ts_ms"]
            if (prior_qty != intent["observed_quantity"]
                    or not _near(prior_value,_money(intent["observed_value"]))
                    or prior_qty > intent["quantity"]
                    or (intent["state"] == "FILLED" and prior_qty != intent["quantity"])):
                reasons.add("JOURNAL_LEDGER_TOTAL_MISMATCH")
        except (ValueError, TypeError, InvalidOperation, KeyError, ArithmeticError):
            reasons.add("INVALID_ORDER_TOTAL")
    calculated = gross-fees
    if not _near(recorded, calculated):
        reasons.add("REALIZED_DELTA_MISMATCH")
    if inventory:
        try:
            if (inventory["net_quantity"] != net
                    or (net == 0 and _money(inventory["average_cost"]) != 0)
                    or not _near(_money(inventory["average_cost"])*abs(net),avg*abs(net))
                    or not _near(_money(inventory["realized_pnl"]),calculated)
                    or not _near(_money(inventory["fees"]),fees)):
                reasons.add("INVENTORY_PROJECTION_MISMATCH")
        except (ValueError, TypeError, InvalidOperation, KeyError, ArithmeticError):
            reasons.add("INVALID_INVENTORY_VALUE")
    owner = next(iter(groups)) if not reasons and len(groups)==1 else None
    costs_complete = bool(fills) and "MISSING" not in fee_sources and bool(inventory and inventory["fees_complete"])
    return {
        "status":"EXCLUSIVE_RECORDED_LEDGER" if owner else "UNALLOCATED",
        "strategy_group":owner,"reasons":sorted(reasons),"fill_increment_count":len(fills),
        "exclusive_product":next(iter(products)) if owner else None,
        "exclusive_exchange":next(iter(exchanges)) if owner else None,
        "recomputed_net_quantity":net if fills and "INVALID_LEDGER_VALUE" not in reasons else None,
        "recorded_fee_sources":sorted(fee_sources),"recorded_cost_coverage_complete":costs_complete,
        "exclusive_open_cost_basis_inr":str(avg*abs(net)) if owner else None,
        "exclusive_recorded_gross_realized_inr":str(gross) if owner else None,
        "exclusive_recorded_net_realized_inr":str(calculated) if owner and costs_complete else None,
        "contract_note_reconciled":False,"strategy_pnl_authoritative":False,
    }


def _capital_evidence_status(row: dict, now_ms: int) -> str:
    """A recorded reservation snapshot is not a fresh broker margin query."""
    if _money(row["capital_required"]) == 0:
        return "NO_RECORDED_CAPITAL_COMMITMENT"
    stamp, available = row["capital_evidence_ms"], row["capital_evidence_available"]
    if stamp is None or available is None:
        return "RESERVATION_CAPITAL_EVIDENCE_MISSING"
    try:
        if (type(stamp) is not int or not 0 < stamp <= now_ms
                or _money(available) < _money(row["capital_required"])):
            return "RESERVATION_CAPITAL_EVIDENCE_INVALID"
    except (TypeError, ValueError, InvalidOperation, ArithmeticError):
        return "RESERVATION_CAPITAL_EVIDENCE_INVALID"
    if now_ms-stamp > CAPITAL_EVIDENCE_MAX_AGE_MS:
        return "RESERVATION_CAPITAL_EVIDENCE_AGED"
    return "RECENT_RECORDED_SNAPSHOT_NOT_CURRENT_MARGIN"


def build_inventory_report(uid: str, account_id: str) -> dict:
    if not isinstance(uid,str) or not uid.strip() or uid != uid.strip():
        raise ValueError("ATTRIBUTION_OWNER_REQUIRED")
    if not isinstance(account_id,str) or not account_id.strip() or account_id != account_id.strip():
        raise ValueError("ATTRIBUTION_ACCOUNT_REQUIRED")
    if ((is_sim_uid(uid) and account_id != sim_account_id(uid))
            or (not is_sim_uid(uid) and is_sim_account_id(account_id))):
        raise ValueError("ATTRIBUTION_ACCOUNT_SCOPE_MISMATCH")
    if not db.is_available():
        raise RuntimeError("ATTRIBUTION_STORE_UNAVAILABLE")
    with db.connection() as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        now_ms = int(time.time()*1000)
        fills = _rows(conn, """SELECT id,uid,account_id,exchange,symbol,side,order_id,
            signed_quantity,price,fees,fees_source,realized_delta,exchange_ts_ms,
            cumulative_quantity,cumulative_value,raw_json,product_identity FROM kite_execution_increments
            WHERE uid=? AND account_id=? ORDER BY COALESCE(NULLIF(exchange_ts_ms,0),received_ts_ms),
            received_ts_ms,id""",(uid,account_id))
        intents = _rows(conn, """SELECT intent_key,uid,account_id,exchange,symbol,side,order_id,
            strategy_id,signal_id,generation_id,state,quantity,observed_quantity,observed_value,
            reconciliation_required,projection_pending,payload_json,capital_required
            FROM kite_order_intents WHERE uid=? AND account_id=? ORDER BY intent_key""",(uid,account_id))
        # Account/order collisions are evaluated without exposing foreign identities.
        foreign = _rows(conn, """SELECT DISTINCT j.order_id FROM kite_order_intents j
            WHERE j.account_id=? AND j.uid<>? AND j.order_id<>''
            AND EXISTS(SELECT 1 FROM kite_execution_increments f WHERE f.uid=?
                AND f.account_id=j.account_id AND f.order_id=j.order_id)
            ORDER BY j.order_id""",(account_id,uid,uid))
        inventory = _rows(conn, """SELECT symbol,exchange,net_quantity,average_cost,realized_pnl,
            fees,fees_complete,reconciliation_required FROM kite_inventory
            WHERE uid=? AND account_id=? ORDER BY symbol""",(uid,account_id))
        conflicts = _rows(conn, """SELECT DISTINCT symbol FROM kite_execution_conflicts
            WHERE uid=? AND account_id=? ORDER BY symbol""",(uid,account_id))
        held = _rows(conn, f"""SELECT strategy_id,capital_required,state,reconciliation_required,
            projection_pending,observed_quantity,capital_evidence_ms,capital_evidence_available
            FROM kite_order_intents
            WHERE uid=? AND account_id=? AND {CAPITAL_HOLD_FILTER} ORDER BY intent_key""",
            (uid,account_id,*CAPITAL_HOLD_STATES))
        separate = conn.execute("""SELECT COUNT(*) FROM kite_realized_pnl_events
            WHERE uid=? AND (account_id=? OR account_id='')""",(uid,account_id)).fetchone()[0]
    by_order, by_symbol, symbol_intents = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in intents:
        by_order[row["order_id"]].append(row)
        symbol_intents[row["symbol"]].append(row)
    for row in foreign:
        # A sentinel causes _classify to reject ambiguous matches. If the only
        # match is foreign, leave it unlinked rather than reading its fields.
        if by_order[row["order_id"]]:
            by_order[row["order_id"]].append({})
    for fill in fills:
        by_symbol[fill["symbol"]].append(fill)
    projected = {row["symbol"]:row for row in inventory}
    conflicted = {row["symbol"] for row in conflicts}
    symbols = sorted(set(by_symbol)|set(projected)|conflicted|
                     {row["symbol"] for row in intents if row["observed_quantity"]})
    holdings = [{"symbol":symbol, **evaluate_holding(by_symbol[symbol],by_order,
                 projected.get(symbol),symbol_intents[symbol],symbol in conflicted)} for symbol in symbols]
    held_by_strategy = defaultdict(Decimal)
    held_evidence = Counter()
    for row in held:
        amount = _money(row["capital_required"])
        if amount < 0:
            raise ValueError("INVALID_RESERVED_CAPITAL")
        held_by_strategy[_group(row["strategy_id"])] += amount
        held_evidence[_capital_evidence_status(row,now_ms)] += 1
    return {
        "schema_version":1,"read_only":True,"promotion_eligible":False,
        "tenant_kind":"SIMULATION" if is_sim_uid(uid) else "LIVE_TENANT",
        "account_id":account_id,"history_scope":"ALL_RETAINED_LEDGER_HISTORY",
        "report_observed_ms":now_ms,
        "holdings":holdings,"holding_status_counts":dict(Counter(row["status"] for row in holdings)),
        "owner_scoped_reservations":{"intent_count":len(held),
            "recorded_held_capital_inr":str(sum(held_by_strategy.values(),Decimal(0))),
            "by_order_origin":{key:str(value) for key,value in held_by_strategy.items()},
            "reservation_evidence_status_counts":dict(held_evidence)},
        "separate_or_unscoped_pnl_event_count":separate,
        "broker_available_capital_inr":None,"broker_reconciled_free_capital_inr":None,
        "economic_status":"INCONCLUSIVE",
        "limitations":["Entire retained symbol history is not proof of complete broker history.",
          "Mixed strategy/product history, reversals, timestamp uncertainty and conflicts are unallocated.",
          "Recorded fees may be estimates or virtual fees; contract notes are not reconciled.",
          "Reservation values are owner-scoped commitments, not account-wide broker cash or margin.",
          "Separate P&L events and unrecorded holdings are excluded; no strategy total is established."],
    }
