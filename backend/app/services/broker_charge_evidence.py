"""Strict broker order-charge quote validation; not contract-note evidence."""
from math import isfinite
from app.core.quantities import exact_quantity


def positive_price(value):
    if isinstance(value, bool):
        raise ValueError("invalid_fee_price")
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("invalid_fee_price") from exc
    if not isfinite(number) or number <= 0:
        raise ValueError("invalid_fee_price")
    return number


def charge_quote_total(rows, request):
    """A single response may omit echoes; any present echo must match."""
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    row = rows[0]
    for key in ("order_id", "exchange", "tradingsymbol", "transaction_type", "product", "variety", "order_type"):
        if key in row and (key not in request or str(row[key]) != str(request[key])):
            raise ValueError("fee_quote_identity_conflict")
    if "quantity" in row and exact_quantity(row["quantity"]) != request["quantity"]:
        raise ValueError("fee_quote_quantity_conflict")
    if "average_price" in row and positive_price(row["average_price"]) != request["average_price"]:
        raise ValueError("fee_quote_price_conflict")
    charges = row.get("charges")
    if not isinstance(charges, dict) or charges.get("total") is None:
        return None
    total = charges["total"]
    if type(total) not in (int, float) or not isfinite(total) or total < 0:
        raise ValueError("invalid_broker_fee_total")
    return float(total)


def binding(client):
    return (getattr(client, "_is_paper", None), str(getattr(client, "_account_id", "") or ""),
            str(getattr(client, "_account_generation", "") or ""))


def order_day_matches(order, day, *, require_timestamp=False):
    """Current orderbook is session scoped; historical fallback needs a date.

    An explicitly provided order timestamp cannot contradict the quote day.
    Kite's naive order timestamp is exchange-local IST.
    """
    from datetime import datetime, timezone, timedelta
    ist = timezone(timedelta(hours=5,minutes=30))
    raw = order.get("order_timestamp")
    if raw is None or raw == "":
        return not require_timestamp
    try:
        parsed = raw if isinstance(raw,datetime) else datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ist)
        return parsed.astimezone(ist).date().isoformat()==day
    except (ValueError,TypeError,OverflowError,OSError):
        return False


def charge_order_parameters(order):
    """Use observed order type/variety rather than overwrite known evidence.

    Legacy receipts without either field retain the previous estimator
    defaults; explicit invalid metadata cannot be silently defaulted.
    """
    order_type=order.get("order_type","MARKET")
    variety=order.get("variety","regular")
    for value in (order_type,variety):
        if not isinstance(value,str) or not value or value!=value.strip():
            raise ValueError("invalid_fee_order_parameters")
    return {"order_type":order_type,"variety":variety}


def validate_signed_charge_identity(conn,rows,*,account_id,uid,symbol,order_id,expected_order):
    """Recheck charge-request identity against all durable increments.

    A missing historical product does not acquire a guessed product. If known
    order evidence contradicts the quote, never attach it.
    """
    import json
    from app.services.kite_engine.product_fence import PRODUCTS, resolve_product
    if (expected_order.get("order_id")!=order_id or expected_order.get("tradingsymbol")!=symbol
            or expected_order.get("transaction_type") not in {"BUY","SELL"}
            or expected_order.get("product") not in PRODUCTS
            or not isinstance(expected_order.get("exchange"),str)
            or not expected_order["exchange"]):
        raise ValueError("fee_order_identity_conflict")
    for row in rows:
        if (row["exchange"]!=expected_order["exchange"]
                or row["side"]!=expected_order["transaction_type"]):
            raise ValueError("fee_order_identity_conflict")
        product=resolve_product(conn,account_id=account_id,uid=uid,exchange=row["exchange"],
            symbol=symbol,order_id=order_id,side=row["side"],raw=json.loads(row["raw_json"]))
        if product and product!=expected_order["product"]:
            raise ValueError("fee_order_product_conflict")
