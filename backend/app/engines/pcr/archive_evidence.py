"""Pure, fail-closed research evidence normalization; no broker or DB access."""
from math import isfinite


def positive(value):
    return type(value) in (int, float) and isfinite(value) and 0 < value <= 2**53-1


def units(value):
    return type(value) is int and 0 < value <= 2**53-1


def quote_time(value, now):
    return value if units(value) and 0 <= now-value <= 300_000 else None


def quote_ohlc(value):
    if not isinstance(value, dict):
        return None
    result = {k: value.get(k) for k in ("open", "high", "low", "close")}
    if not all(positive(v) for v in result.values()):
        return None
    return result if result["low"] <= result["open"] <= result["high"] else None


def quote_evidence(leg, now, verified):
    """Archive observed quotes, never an asserted execution price or fill."""
    stamp = quote_time(leg.get("quote_timestamp_ms"), now)
    bid, ask = leg.get("bid"), leg.get("ask")
    book_ok = stamp is not None and positive(bid) and positive(ask) and bid <= ask
    book = leg.get("depth")
    depth = None
    if book_ok and isinstance(book, dict):
        clean = {}
        for side in ("buy", "sell"):
            levels = book.get(side)
            if not isinstance(levels, list) or not 1 <= len(levels) <= 5:
                break
            good = []
            for level in levels:
                if not isinstance(level, dict):
                    break
                p, q, n = (level.get(k) for k in ("price", "quantity", "orders"))
                if not positive(p) or not units(q) or not units(n):
                    break
                if good and (p >= good[-1]["price"] if side == "buy" else p <= good[-1]["price"]):
                    break
                good.append({"price": p, "quantity": q, "orders": n})
            if len(good) != len(levels):
                break
            clean[side] = good
        if len(clean) == 2 and clean["buy"][0]["price"] == bid and clean["sell"][0]["price"] == ask:
            depth = clean
    tick = leg.get("tick_size")
    return {"bid": bid if book_ok else None, "ask": ask if book_ok else None,
            "depth": depth, "tick_size": tick if verified and positive(tick) else None,
            "ohlc": quote_ohlc(leg.get("ohlc")) if stamp is not None else None}


def archived_contract_matches(meta, *, symbol, exchange, expiry, strike, side, token):
    if not isinstance(meta, dict):
        return False
    actual = meta.get("instrument_token")
    return (meta.get("tradingsymbol") == symbol and meta.get("segment") == exchange+"-OPT"
            and str(meta.get("expiry", ""))[:10] == expiry
            and meta.get("instrument_type") == ("CE" if side == "call" else "PE")
            and positive(meta.get("strike")) and meta["strike"] == strike
            and units(token) and not isinstance(actual, bool)
            and str(actual).isdigit() and int(actual) == token)
