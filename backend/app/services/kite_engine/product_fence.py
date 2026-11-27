"""Compatibility fence for the legacy symbol-keyed signed ledger.

This does not migrate its primary key. Positive contradictory product evidence
must be quarantined rather than netted. Historical rows without product remain
unknown; no product may be imputed from a current instrument master.
"""
import json

PRODUCTS = {"MIS", "NRML", "CNC"}


def _product(raw):
    if not isinstance(raw,dict):
        raise ValueError("invalid_product_payload")
    value=raw.get("product")
    if value is None or value=="":
        return None
    if not isinstance(value,str) or value not in PRODUCTS:
        raise ValueError("invalid_product_identity")
    return value


def resolve_product(conn, *, account_id, uid, exchange, symbol, order_id, side, raw):
    """Exact canonical order link plus optional explicit broker evidence."""
    explicit=_product(raw)
    rows=conn.execute("""SELECT uid,exchange,symbol,side,payload_json
        FROM kite_order_intents WHERE account_id=? AND order_id=? LIMIT 2""",
        (account_id,order_id)).fetchall()
    if len(rows)>1:
        raise ValueError("ambiguous_product_order_link")
    if not rows:
        return explicit
    row=rows[0]
    if (row["uid"],row["exchange"],row["symbol"],row["side"])!=(uid,exchange,symbol,side):
        raise ValueError("product_order_identity_conflict")
    journal=_product(json.loads(row["payload_json"]))
    if explicit and journal and explicit!=journal:
        raise ValueError("broker_journal_product_conflict")
    return explicit or journal


def product_conflict(conn, *, account_id, uid, exchange, symbol, order_id, side, raw):
    """Return a refusal code on proven contradiction under the caller's lock.

    Flat independently identified product books may be reused; unknown legacy
    fills cannot prove an active cost basis or certify product isolation.
    """
    try:
        incoming=resolve_product(conn,account_id=account_id,uid=uid,exchange=exchange,
                                 symbol=symbol,order_id=order_id,side=side,raw=raw)
        rows=conn.execute("""SELECT order_id,side,signed_quantity,raw_json
            FROM kite_execution_increments WHERE account_id=? AND uid=? AND symbol=?
            AND exchange=? ORDER BY id""",(account_id,uid,symbol,exchange))
        balances={}
        same_order=set()
        cache={}
        for row in rows:
            saved=json.loads(row["raw_json"])
            explicit=_product(saved)
            key=(row["order_id"],row["side"],explicit)
            if key not in cache:
                cache[key]=resolve_product(conn,account_id=account_id,uid=uid,exchange=exchange,
                    symbol=symbol,order_id=row["order_id"],side=row["side"],raw=saved)
            product=cache[key]
            if row["order_id"]==order_id and product:
                same_order.add(product)
            if product:
                balances[product]=balances.get(product,0)+row["signed_quantity"]
        if len(same_order)>1 or (incoming and same_order and incoming not in same_order):
            return "order_product_conflict"
        active={product for product,qty in balances.items() if qty}
        if len(active)>1 or (incoming and active and incoming not in active):
            return "inventory_product_conflict"
    except (ValueError,TypeError,KeyError):
        return "inventory_product_evidence_invalid"
    return ""
