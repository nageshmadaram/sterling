"""Atomic cumulative Gamma fee settlement in the existing additive P&L ledger."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from math import isclose, isfinite
import json
import time

from app.core.quantities import exact_quantity
from app.services import db

SOURCE = "broker_calculated_fees"
TOL = Decimal("0.00000001")


def _decimal(value):
    if type(value) not in (int, float, Decimal):
        raise ValueError("invalid_gamma_fee_amount")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid_gamma_fee_amount") from exc
    if not result.is_finite():
        raise ValueError("invalid_gamma_fee_amount")
    return result


def fee_watermarks(conn,uid,account,oid,day):
    prefix=f"broker-fees:{account}:{oid}:"
    prior = conn.execute("""SELECT event_key,pnl,source,account_id,day_iso
        FROM kite_realized_pnl_events WHERE uid=? AND substr(event_key,1,?)=?""",
        (uid,len(prefix),prefix)).fetchall()
    chain = {}
    for row in prior:
        suffix = row["event_key"][len(prefix):]
        mark = exact_quantity(suffix)
        pnl = _decimal(row["pnl"])
        if (not mark or str(mark) != suffix or mark in chain or pnl > 0
                or row["source"] != SOURCE or row["account_id"] != account
                or row["day_iso"] != day):
            raise ValueError("gamma_fee_watermark_history_invalid")
        chain[mark] = -pnl
    return chain


def settle_in_transaction(conn, uid, account, order, day, total, *, now_ms):
    """Caller holds BEGIN IMMEDIATE on the canonical database.

    Re-read the current fill watermark, verify prior additive events, then
    calculate and insert the incremental charge under the same writer lock.
    No synthetic fee adjustment on a conflicting same-quantity calculation.
    """
    oid = order["order_id"]
    qty = exact_quantity(order["quantity"])
    value = _decimal(order["average_price"]) * (qty or 0)
    total = _decimal(total)
    if not all(isinstance(x, str) and x and x == x.strip() for x in (uid, account, oid)) or ":" in account or ":" in oid:
        raise ValueError("invalid_gamma_fee_identity")
    if not qty or value <= 0 or total < 0 or date.fromisoformat(day).isoformat() != day:
        raise ValueError("invalid_gamma_fee_evidence")
    prefix = f"broker-fees:{account}:{oid}:"
    key = f"{prefix}{qty}"
    if len(key) > 240:
        raise ValueError("gamma_fee_event_key_too_long")
    if conn.execute("""SELECT 1 FROM kite_execution_increments
        WHERE account_id=? AND order_id=? LIMIT 1""", (account, oid)).fetchone():
        raise ValueError("fee_accounting_path_overlap")
    intents = conn.execute("""SELECT uid,strategy_id,exchange,symbol,side,observed_quantity,
        observed_value,quantity,reconciliation_required,payload_json,created_ms FROM kite_order_intents
        WHERE account_id=? AND order_id=?""", (account, oid)).fetchall()
    if len(intents)>1:
        raise ValueError("ambiguous_gamma_fee_order")
    if intents:
        intent = intents[0]
        payload = json.loads(intent["payload_json"])
        if datetime.fromtimestamp(intent["created_ms"]/1000,timezone(timedelta(hours=5,minutes=30))).date().isoformat()!=day:
            raise ValueError("cross_day_gamma_fee_requires_dated_evidence")
        if (intent["uid"] != uid or intent["strategy_id"] != "gamma_move"
                or intent["reconciliation_required"] or intent["exchange"] != order["exchange"]
                or intent["symbol"] != order["tradingsymbol"] or intent["side"] != order["transaction_type"]
                or not isinstance(payload, dict) or payload.get("product") != order["product"]
                or intent["observed_quantity"] != qty or qty > intent["quantity"]
                or not isclose(float(intent["observed_value"]), float(value), rel_tol=1e-12, abs_tol=1e-8)):
            raise ValueError("gamma_fee_order_watermark_changed")
    else:
        # Existing legacy Gamma exit receipt (some historical rows lack an
        # account column). The exact account-bearing key is mandatory.
        receipt = conn.execute("""SELECT account_id,day_iso FROM kite_realized_pnl_events
            WHERE uid=? AND event_key=?""", (uid,f"gamma-unwind:{account}:{oid}")).fetchone()
        if receipt is None or receipt["account_id"] not in ("",account) or receipt["day_iso"] != day:
            raise ValueError("gamma_fee_exit_receipt_missing")
    chain = fee_watermarks(conn,uid,account,oid,day)
    if chain and max(chain)>qty:
        raise ValueError("gamma_fee_stale_watermark")
    previous = sum(chain.values(), Decimal(0))
    if qty in chain:
        if abs(previous-total)<=TOL:
            return False
        raise ValueError("gamma_fee_same_watermark_conflict")
    if total < previous:
        raise ValueError("broker_fee_cumulative_regression")
    delta = float(total-previous)
    if not isfinite(delta):
        raise ValueError("invalid_gamma_fee_amount")
    conn.execute("""INSERT INTO kite_realized_pnl_events
        (uid,event_key,day_iso,pnl,source,created_ms,account_id)
        VALUES (?,?,?,?,?,?,?)""", (uid,key,day,-delta,SOURCE,now_ms,account))
    return True


def settle(uid, account, order, day, total):
    if not db.is_available():
        raise RuntimeError("gamma_fee_store_unavailable")
    with db.connection() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA synchronous").fetchone()[0] != 2:
            raise RuntimeError("gamma_fee_full_sync_unavailable")
        conn.execute("BEGIN IMMEDIATE")
        if datetime.now(timezone(timedelta(hours=5,minutes=30))).date().isoformat()!=day:
            raise ValueError("fee_session_changed")
        return settle_in_transaction(conn,uid,account,order,day,total,now_ms=int(time.time()*1000))
