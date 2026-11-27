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
    # A previously accepted product is durable order identity, even when
    # the journal or the broker's next response omits product metadata.
    frozen=conn.execute("""SELECT DISTINCT uid,exchange,symbol,side,product_identity
        FROM kite_execution_increments
        WHERE account_id=? AND order_id=? AND product_identity<>'' LIMIT 2""",
        (account_id,order_id)).fetchall()
    if len(frozen)>1:
        raise ValueError("frozen_order_product_conflict")
    recorded=None
    if frozen:
        row=frozen[0]
        if (row["uid"],row["exchange"],row["symbol"],row["side"])!=(uid,exchange,symbol,side):
            raise ValueError("frozen_product_identity_conflict")
        recorded=_product({"product":row["product_identity"]})
        if explicit and explicit!=recorded:
            raise ValueError("frozen_order_product_conflict")
    rows=conn.execute("""SELECT uid,exchange,symbol,side,payload_json
        FROM kite_order_intents WHERE account_id=? AND order_id=? LIMIT 2""",
        (account_id,order_id)).fetchall()
    if len(rows)>1:
        raise ValueError("ambiguous_product_order_link")
    if not rows:
        return recorded or explicit
    row=rows[0]
    if (row["uid"],row["exchange"],row["symbol"],row["side"])!=(uid,exchange,symbol,side):
        raise ValueError("product_order_identity_conflict")
    journal=_product(json.loads(row["payload_json"]))
    if explicit and journal and explicit!=journal:
        raise ValueError("broker_journal_product_conflict")
    if recorded and journal and recorded!=journal:
        raise ValueError("frozen_order_product_conflict")
    return recorded or explicit or journal


def product_conflict(conn, *, account_id, uid, exchange, symbol, order_id, side, raw,
                     signed_delta=0, exchange_ts_ms=0, received_ts_ms=0, reduce_only=False):
    """Check identity on every observation; replay candidate on the ledger grid.

    A duplicate of a closed product must not be compared to a newer active
    product as if it were a new fill. Late actual increments must be checked
    at their canonical ledger position, not just against today's net balance.
    Unknown legacy product rows are not assigned to a guessed product.
    """
    try:
        incoming=resolve_product(conn,account_id=account_id,uid=uid,exchange=exchange,
                                 symbol=symbol,order_id=order_id,side=side,raw=raw)
        rows=conn.execute("""SELECT id,order_id,side,signed_quantity,raw_json,
            exchange_ts_ms,received_ts_ms FROM kite_execution_increments
            WHERE account_id=? AND uid=? AND symbol=? AND exchange=?""",
            (account_id,uid,symbol,exchange))
        evidence={}
        cache={}
        history=[]
        for row in rows:
            saved=json.loads(row["raw_json"])
            explicit=_product(saved)
            oid=row["order_id"]
            key=(oid,row["side"],explicit)
            if key not in cache:
                cache[key]=resolve_product(conn,account_id=account_id,uid=uid,exchange=exchange,
                    symbol=symbol,order_id=oid,side=row["side"],raw=saved)
            product=cache[key]
            if product:
                evidence.setdefault(oid,set()).add(product)
            history.append((row["exchange_ts_ms"] or row["received_ts_ms"],
                row["received_ts_ms"],row["id"],oid,row["signed_quantity"]))
        if incoming:
            evidence.setdefault(order_id,set()).add(incoming)
        if any(len(products)>1 for products in evidence.values()):
            return "order_product_conflict"
        # An exact repeated or older cumulative report cannot create exposure.
        # Identity conflicts above still quarantine it.
        if not signed_delta:
            return ""
        candidate_id=max((row[2] for row in history),default=0)+1
        history.append((exchange_ts_ms or received_ts_ms,received_ts_ms,
                        candidate_id,order_id,signed_delta))
        balances={}
        for _,_,event_id,oid,qty in sorted(history):
            if type(qty) is not int or not qty:
                return "inventory_product_evidence_invalid"
            product=next(iter(evidence.get(oid,set())),None)
            active={key for key,balance in balances.items() if balance}
            if active and product not in active:
                # Known and unknown active products cannot be assumed equal.
                return ("inventory_product_conflict" if product is not None and None not in active
                        else "inventory_product_evidence_unresolved")
            balance=balances.get(product,0)
            if event_id==candidate_id and reduce_only and (
                    balance*qty>=0 or abs(qty)>abs(balance)):
                return "historical_reduce_only_conflict"
            balances[product]=balance+qty
    except (ValueError,TypeError,KeyError):
        return "inventory_product_evidence_invalid"
    return ""
