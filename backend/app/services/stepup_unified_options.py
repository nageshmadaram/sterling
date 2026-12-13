"""Dynamic near-ATM option quote preview for Unified research.

Uses exact broker family names, real paired strikes, and timestamped depth.
No premium target, theoretical option price, assumed fills or order routes.
A preview does not establish affordability, portfolio admission or execution.
"""
from collections import defaultdict
from datetime import date
from math import isfinite
from app.services.strategy_universe import expiry_of, positive, token_of
from app.services.stepup_dynamic_book import clock, ms
from app.services.snapback_costs_v2 import statutory_charges_v2, COST_SCHEDULE_VERSION_V2

MAX_QUOTE_AGE_MS = 15_000


def index_master(master):
    """Index the actual session master once; no fixed instrument membership."""
    indexed=defaultdict(list)
    for r in master:
        if not isinstance(r,dict):
            continue
        ex,name,typ=r.get("exchange"),r.get("name"),r.get("instrument_type")
        if ex in ("NFO","BFO") and isinstance(name,str) and typ in ("CE","PE"):
            indexed[(ex,name)].append(r)
    return dict(indexed)


def select_pair(item, spot, master, day, segments):
    """Return both observed listed contracts at a common near-ATM strike."""
    if not positive(spot):
        return {}
    families = {(f["exchange"], f["name"]) for f in item["option_families"]
                if f["paired_options"] and f["exchange"] in ("NFO", "BFO") and f["exchange"] in segments}
    pairs = defaultdict(lambda: defaultdict(list))
    indexed=master if isinstance(master,dict) else index_master(master)
    for r in (r for family in sorted(families) for r in indexed.get(family,())):
        if not isinstance(r, dict):
            continue
        ex, name, typ = r.get("exchange"), r.get("name"), r.get("instrument_type")
        if (ex, name) not in families or typ not in ("CE", "PE") or r.get("segment") != ex+"-OPT":
            continue
        expiry = expiry_of(r)
        strike, lot, token = r.get("strike"), r.get("lot_size"), token_of(r)
        symbol = r.get("tradingsymbol")
        if not expiry or expiry <= day or not positive(strike) or type(lot) is not int or lot <= 0 or not token or not isinstance(symbol, str) or not symbol:
            continue
        pairs[(ex,name,expiry,strike)][typ].append(r)
    candidates = [(k,v) for k,v in pairs.items() if len(v["CE"]) == len(v["PE"]) == 1
                  and v["CE"][0]["lot_size"] == v["PE"][0]["lot_size"]
                  and v["CE"][0]["instrument_token"] != v["PE"][0]["instrument_token"]
                  and v["CE"][0]["tradingsymbol"] != v["PE"][0]["tradingsymbol"]]
    if not candidates:
        return {}
    (ex, name, expiry, strike), pair = min(candidates,key=lambda kv:(kv[0][0]!="NFO",kv[0][2],abs(kv[0][3]-spot),kv[0][3],kv[0][1]))
    return {side:{"key":ex+":"+r["tradingsymbol"],"exchange":ex,"side":side,
                  "expiry":expiry.isoformat(),"strike":strike,"lot_size":r["lot_size"],
                  "instrument_token":r["instrument_token"],"selection_spot":spot}
            for side,legs in pair.items() for r in legs if side in ("CE","PE")}


def select_contract(item, watch, master, day, segments):
    side="CE" if watch.get("direction")=="BUY" else "PE" if watch.get("direction")=="SELL" else None
    return select_pair(item,watch.get("ltp"),master,day,segments).get(side) if side else None


def valid_contract_identity(contract):
    """Validate the complete immutable identity before comparing contracts."""
    if not isinstance(contract,dict):
        return False
    exchange=contract.get("exchange")
    key=contract.get("key")
    expiry=contract.get("expiry")
    lot=contract.get("lot_size")
    if (exchange not in ("NFO","BFO") or not isinstance(key,str)
            or not key.startswith(exchange+":") or not key[len(exchange)+1:].strip()
            or contract.get("side") not in ("CE","PE")
            or not positive(contract.get("strike"))
            or type(lot) is not int or lot<=0 or token_of(contract) is None
            or not isinstance(expiry,str)):
        return False
    try:
        return date.fromisoformat(expiry).isoformat()==expiry
    except ValueError:
        return False


def same_contract(previous, current):
    """Compare valid immutable listed identity, not the moving selection spot."""
    fields=("key","exchange","side","expiry","strike","lot_size","instrument_token")
    return (valid_contract_identity(previous) and valid_contract_identity(current)
            and all(previous[k]==current[k] for k in fields))


def add_required_contract(required, contract):
    """Merge a listed option into a quote request without masking conflicts."""
    if not valid_contract_identity(contract):
        raise ValueError("invalid required option contract identity")
    key=contract["key"]
    if key in required and not same_contract(required[key],contract):
        raise ValueError("contract key identity conflict")
    token=contract["instrument_token"]
    if type(token) is not int or token<=0:
        raise ValueError("invalid required option token")
    if any(k!=key and c["instrument_token"]==token for k,c in required.items()):
        raise ValueError("option token identifies multiple contract keys")
    required[key]=contract


def quote_matches_contract(contract, quote):
    """Strict broker identity, without numeric coercion or invented depth."""
    if not isinstance(contract,dict) or not isinstance(quote,dict):
        return False
    token=contract.get("instrument_token")
    lot=contract.get("lot_size")
    observed=quote.get("instrument_token")
    return (type(token) is int and token>0 and type(lot) is int and lot>0
            and type(observed) is int and observed==token)


def preview(contract, quote, receipt, *, slippage_bps=25):
    result = {"contract": contract, "status": "WAIT", "reason": "MISSING_OR_INVALID_DEPTH",
              "live_execution": False, "cost_schedule": COST_SCHEDULE_VERSION_V2}
    if not quote_matches_contract(contract,quote):
        return result
    try:
        stamp = clock(quote.get("exchange_timestamp") or quote.get("timestamp"))
        bid, ask = quote["depth"]["buy"][0], quote["depth"]["sell"][0]
        b, a = bid["price"], ask["price"]
        bq, aq = bid["quantity"], ask["quantity"]
        if not (stamp.date() == receipt.date() and 0 <= ms(receipt)-ms(stamp) <= MAX_QUOTE_AGE_MS
                and positive(b) and positive(a) and b <= a
                and type(bq) is int and type(aq) is int and min(bq,aq) >= contract["lot_size"]):
            return result
    except (KeyError, TypeError, IndexError, ValueError, AttributeError, OverflowError):
        return result
    if not (type(slippage_bps) in (float,int) and isfinite(slippage_bps) and 0 <= slippage_bps <= 100):
        raise ValueError("invalid research friction assumption")
    qty = contract["lot_size"]
    buy, sell = a*(1+slippage_bps/10000), b*(1-slippage_bps/10000)
    fees = lambda side, price: statutory_charges_v2(exchange=contract["exchange"],segment="OPTIONS",side=side,price=price,quantity=qty)["total"]
    buy_fee, sell_fee = fees("BUY",buy),fees("SELL",sell)
    return {**result, "status": "OBSERVED_DEPTH", "reason": "PORTFOLIO_AND_EXECUTION_NOT_VALIDATED",
            "bid": b, "ask": a, "bid_quantity": bq, "ask_quantity": aq,
            "quote_time": stamp.isoformat(), "received_at": receipt.isoformat(),
            "spread_fraction": (a-b)/a, "one_lot_cash_inr": buy*qty+buy_fee,
            "round_trip_friction_inr": (buy-sell)*qty+buy_fee+sell_fee,
            "slippage_bps_per_side": slippage_bps, "modeled_charges": True}
