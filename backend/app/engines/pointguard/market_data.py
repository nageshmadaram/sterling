"""Read-only preparation of an Apex watchlist from the authenticated Kite feed.

No order or session mutation. Missing/stale spot quotes refuse preparation;
the selected watchlist is bounded and is not a full-market coverage claim.
"""
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def quote_spot(row, expected_token, now, max_age_s):
    if not isinstance(row,dict) or row.get("instrument_token") != expected_token:
        raise ValueError("missing or mismatched Apex spot quote")
    stamp = row.get("timestamp")
    if isinstance(stamp,str):
        stamp = datetime.fromisoformat(stamp)
    if not isinstance(stamp,datetime):
        raise ValueError("missing Apex spot exchange timestamp")
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=IST)
    if not 0 <= (now-stamp).total_seconds() <= max_age_s:
        raise ValueError("stale or future Apex spot quote")
    price = Decimal(str(row.get("last_price")))
    if not price.is_finite() or price <= 0:
        raise ValueError("invalid Apex spot price")
    return str(price),stamp


async def prepare(client, *, session_date, min_lot, stocks=None, max_age_s=30,
                  clock=lambda: datetime.now(IST)):
    if type(max_age_s) is not int or not 1 <= max_age_s <= 60:
        raise ValueError("invalid quote age")
    if type(min_lot) is not int or min_lot <= 0:
        raise ValueError("invalid lot size")
    if stocks is not None and (not isinstance(stocks,list) or not stocks or
            any(not isinstance(x,str) or not x for x in stocks)):
        raise ValueError("invalid stock filter")
    if clock().astimezone(IST).date() != session_date:
        raise ValueError("Apex session date changed")
    nse = await client.get_apex_instrument_master("NSE")
    nfo = await client.get_apex_instrument_master("NFO")
    cash = {}
    for r in nse:
        if (r.get("exchange"),r.get("segment"),r.get("instrument_type")) == ("NSE","NSE","EQ"):
            name,token = r.get("tradingsymbol"),r.get("instrument_token")
            if not isinstance(name,str) or not name or type(token) is not int or token <= 0:
                continue
            if name in cash and cash[name] != token:
                raise ValueError("ambiguous cash instrument")
            cash[name] = token
    names = {r.get("name") for r in nfo if r.get("exchange") == "NFO"
             and r.get("segment") == "NFO-OPT"
             and r.get("instrument_type") in {"CE","PE"}
             and type(r.get("lot_size")) is int and r["lot_size"] >= min_lot}
    names &= cash.keys()
    if stocks is not None:
        if set(stocks)-names:
            raise ValueError("requested stock not in eligible broker master")
        names &= set(stocks)
    if not 1 <= len(names) <= 400:
        raise ValueError("Apex reference quote universe requires 1–400 stocks")
    keys = ["NSE:"+name for name in sorted(names)]
    quotes = await client.get_quote(keys)
    now = clock().astimezone(IST)
    if now.date() != session_date:
        raise ValueError("Apex session date changed during preparation")
    spots, stamps = {}, []
    for name in sorted(names):
        spots[name],stamp = quote_spot(quotes.get("NSE:"+name),cash[name],now,max_age_s)
        stamps.append(stamp)
    # Oldest exchange quote time is the conservative freshness boundary.
    return {"master_date":session_date.isoformat(),
            "spot_observed_at":min(stamps).isoformat(),
            "nse_rows":nse,"nfo_rows":nfo,"spots":spots,
            "source":"authenticated_kite_master_and_quote",
            "reference_stocks":len(spots)}
