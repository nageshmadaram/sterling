"""Atomic cumulative Gamma fee settlement in the existing additive P&L ledger."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from math import isclose, isfinite
import json
from hashlib import sha256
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
    if not all(isinstance(v,str) and v and v==v.strip() for v in (uid,account,oid)) or ":" in account or ":" in oid:
        raise ValueError("invalid_gamma_fee_identity")
    prefix=f"broker-fees:{account}:{oid}:"
    gross_key=f"gamma-unwind:{account}:{oid}"
    if conn.execute("""SELECT 1 FROM kite_realized_pnl_events
        WHERE uid<>? AND event_key=? LIMIT 1""",(uid,gross_key)).fetchone():
        raise ValueError("gamma_fee_owner_conflict")
    prior = conn.execute("""SELECT uid,event_key,pnl,source,account_id,day_iso
        FROM kite_realized_pnl_events WHERE substr(event_key,1,?)=?""",
        (len(prefix),prefix)).fetchall()
    chain = {}
    for row in prior:
        suffix = row["event_key"][len(prefix):]
        mark = exact_quantity(suffix)
        pnl = _decimal(row["pnl"])
        if row["uid"]!=uid:
            raise ValueError("gamma_fee_owner_conflict")
        if (not mark or str(mark) != suffix or mark in chain or pnl > 0
                or row["source"] != SOURCE or row["account_id"] != account
                or row["day_iso"] != day):
            raise ValueError("gamma_fee_watermark_history_invalid")
        chain[mark] = -pnl
    return chain


def _terminal_key(uid,account,oid):
    identity=json.dumps([uid,account,oid],separators=(",",":"),ensure_ascii=True)
    return "gamma_fee_terminal:"+sha256(identity.encode()).hexdigest()


def _exit_receipt(conn,uid,account,oid,day):
    receipts=conn.execute("""SELECT uid,account_id,day_iso,source FROM kite_realized_pnl_events
        WHERE event_key=? LIMIT 2""",(f"gamma-unwind:{account}:{oid}",)).fetchall()
    if len(receipts)!=1:
        raise ValueError("gamma_fee_exit_receipt_unverified")
    receipt=receipts[0]
    if (receipt["uid"]!=uid or receipt["account_id"]!=account or receipt["day_iso"]!=day
            or not isinstance(receipt["source"],str)
            or not receipt["source"].startswith("gamma_unwind:")):
        raise ValueError("gamma_fee_exit_receipt_unverified")


def _terminal_receipt(conn,uid,account,oid,day,chain):
    """Read and verify an existing terminal receipt; never repair it in place."""
    row=conn.execute("SELECT value FROM system_config WHERE key=?",
                     (_terminal_key(uid,account,oid),)).fetchone()
    if row is None:
        return None
    _exit_receipt(conn,uid,account,oid,day)
    try:
        data=json.loads(row["value"])
        qty=exact_quantity(data["quantity"])
        total=Decimal(data["total"])
        status=data["status"]
        if (not qty or not chain or qty!=max(chain) or data["day"]!=day
                or status not in {"COMPLETE","CANCELLED"}
                or not total.is_finite() or total<0
                or abs(total-sum(chain.values(),Decimal(0)))>TOL):
            raise ValueError("invalid terminal receipt")
    except (ValueError,TypeError,KeyError,InvalidOperation) as exc:
        raise ValueError("gamma_fee_terminal_receipt_invalid") from exc
    return qty,total,status


def _terminal_replay(conn,uid,account,oid,day,chain,qty,total,status):
    """A certified terminal watermark cannot subsequently grow or change."""
    receipt=_terminal_receipt(conn,uid,account,oid,day,chain)
    if receipt is None:
        return False
    prior_qty,prior_total,prior_status=receipt
    if qty!=prior_qty or abs(total-prior_total)>TOL or status!=prior_status:
        raise ValueError("gamma_fee_terminal_receipt_conflict")
    return True


def terminal_exit_costed(conn,uid,account,oid,day):
    """A prior partial fee event is not proof of a terminal exit."""
    _exit_receipt(conn,uid,account,oid,day)
    chain=fee_watermarks(conn,uid,account,oid,day)
    return _terminal_receipt(conn,uid,account,oid,day,chain) is not None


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
        # No journal watermark: only an exact account-scoped Gamma exit receipt
        # plus terminal SELL evidence may certify the fallback's final charge.
        _exit_receipt(conn,uid,account,oid,day)
        if order.get("transaction_type")!="SELL" or order.get("broker_status") not in {"COMPLETE","CANCELLED"}:
            raise ValueError("gamma_fee_terminal_exit_unverified")
    def mark_terminal():
        if not intents:
            receipt=json.dumps({"quantity":qty,"day":day,"total":str(total),
                                "status":order["broker_status"]},sort_keys=True)
            conn.execute("INSERT INTO system_config(key,value) VALUES (?,?)",
                         (_terminal_key(uid,account,oid),receipt))
    chain = fee_watermarks(conn,uid,account,oid,day)
    if _terminal_replay(conn,uid,account,oid,day,chain,qty,total,order.get("broker_status")):
        return False
    if chain and max(chain)>qty:
        raise ValueError("gamma_fee_stale_watermark")
    previous = sum(chain.values(), Decimal(0))
    if qty in chain:
        if abs(previous-total)<=TOL:
            mark_terminal()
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
    mark_terminal()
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
