"""Broker-derived, editable instrument universe shared by research strategies.

No hard-coded membership or expected instrument count. Exchange-qualified keys
are the identity; derivative family matching is conservative and never guesses
ambiguous cash listings. A selectable instrument is not necessarily eligible
for an options strategy.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import hashlib
import json
from math import isfinite
import re

SEGMENTS = ("NSE", "MF", "MCX", "BCD", "NCO", "NFO", "BSE", "CDS", "BFO")
CASH = {"NFO": "NSE", "BFO": "BSE"}
# Identity aliases only; these do not control universe membership.
INDEX_ALIASES = {"NIFTY50": "NIFTY", "NIFTYBANK": "BANKNIFTY",
                 "NIFTYFINSERVICE": "FINNIFTY", "NIFTYMIDSELECT": "MIDCPNIFTY",
                 "NIFTYNEXT50": "NIFTYNXT50"}


def normalized(value):
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def family_name(value):
    n = normalized(value)
    return INDEX_ALIASES.get(n, n)


def expiry_of(row):
    try:
        return date.fromisoformat(str(row.get("expiry"))[:10])
    except ValueError:
        return None


def positive(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def token_of(row):
    token = row.get("instrument_token")
    return token if type(token) is int and token > 0 else None


def discover(master, mf_master, day):
    """Return all cash instruments, all indices, MF and derivative families.

    For non-cash families use the nearest listed non-expired futures contract
    as the quote reference; never infer a spot quote from an option premium.
    Options eligibility requires a real same-expiry CE/PE strike pair.
    """
    cash, families, seen = {}, defaultdict(list), set()
    for row in master:
        if not isinstance(row, dict):
            continue
        ex = str(row.get("exchange") or "").upper()
        typ = str(row.get("instrument_type") or "").upper()
        ts = str(row.get("tradingsymbol") or "").strip()
        seg = str(row.get("segment") or "").upper()
        if ex not in SEGMENTS or not ts or not token_of(row):
            continue
        key = ex+":"+ts
        if key in seen:
            raise ValueError("ambiguous broker instrument key: "+key)
        seen.add(key)
        if typ in ("CE", "PE", "FUT"):
            exp = expiry_of(row)
            name = str(row.get("name") or "").strip()
            if exp is not None and exp >= day and name:
                families[(ex, family_name(name))].append(row)
            continue
        if ex in ("NSE", "BSE"):
            kind = "index" if seg == "INDICES" or typ == "INDEX" else "stock" if typ == "EQ" else "other"
            cash[key] = {"key":key, "quote_key":key, "symbol":ts,
                         "name":str(row.get("name") or ts), "exchange":ex,
                         "segments":[ex], "kind":kind, "instrument_token":token_of(row),
                         "isin":str(row.get("isin") or "").strip().upper() or None,
                         "fno":False, "option_eligible":False, "option_families":[],
                         "default_selected":kind=="index", "quote_supported":True}
    by_name = defaultdict(set)
    for key, item in cash.items():
        if item["kind"] == "index":
            by_name[(item["exchange"], family_name(item["symbol"]))].add(key)
            by_name[(item["exchange"], family_name(item["name"]))].add(key)
        elif item["kind"] == "stock":
            by_name[(item["exchange"], family_name(item["symbol"]))].add(key)
    catalog = dict(cash)
    for (ex, family), rows in sorted(families.items()):
        pairs = defaultdict(set)
        for r in rows:
            exp = expiry_of(r)
            if r.get("instrument_type") in ("CE","PE") and positive(r.get("strike")) and exp > day:
                pairs[(exp, r["strike"])].add(r["instrument_type"])
        paired = any(sides == {"CE","PE"} for sides in pairs.values())
        matching = by_name.get((CASH.get(ex), family), set())
        if len(matching)==1:
            item = catalog[next(iter(matching))]
        else:
            futures = sorted((r for r in rows if r.get("instrument_type")=="FUT"),
                             key=lambda r:(expiry_of(r),r["tradingsymbol"]))
            front = futures[0] if futures else None
            key = ex+":FAMILY:"+family
            item = {"key":key, "quote_key":ex+":"+front["tradingsymbol"] if front else None,
                    "symbol":str(rows[0]["name"]), "name":str(rows[0]["name"]),
                    "exchange":ex, "segments":[ex], "kind":"derivative",
                    "instrument_token":token_of(front) if front else None, "fno":False,
                    "option_eligible":False, "option_families":[],
                    "default_selected":True, "quote_supported":front is not None}
            catalog[key] = item
        item["fno"] = True
        item["default_selected"] = True
        item["segments"] = sorted(set(item["segments"]) | {ex})
        item["option_eligible"] = item["option_eligible"] or (paired and item["quote_supported"])
        item["option_families"].append({"exchange":ex, "name":str(rows[0]["name"]),
                                       "paired_options":paired})
    for row in mf_master:
        if not isinstance(row, dict):
            continue
        code = str(row.get("tradingsymbol") or row.get("isin") or "").strip()
        if not code:
            continue
        key = "MF:"+code
        if key in catalog:
            raise ValueError("ambiguous MF instrument key")
        catalog[key] = {"key":key,"quote_key":None,"symbol":code,
                        "name":str(row.get("name") or row.get("scheme_name") or code),
                        "exchange":"MF","segments":["MF"],"kind":"mutual_fund",
                        "instrument_token":None,"fno":False,"option_eligible":False,
                        "option_families":[],"default_selected":False,"quote_supported":False}
    return catalog


def default_config():
    return {"mode":"auto","segments":["NSE","BSE","NFO","BFO"],"include":[],"exclude":[]}


def validate_config(config):
    if not isinstance(config, dict) or set(config)!={"mode","segments","include","exclude"}:
        raise ValueError("invalid universe settings")
    if config["mode"] not in ("auto","custom"):
        raise ValueError("invalid universe mode")
    out = {"mode":config["mode"]}
    for field in ("segments","include","exclude"):
        values = config[field]
        if not isinstance(values,list) or len(values)>50000 or any(not isinstance(v,str) or not v or len(v)>200 for v in values):
            raise ValueError("invalid "+field)
        out[field] = sorted(set(values))
    if not set(out["segments"]) <= set(SEGMENTS) or set(out["include"]) & set(out["exclude"]):
        raise ValueError("invalid segment or conflicting inclusion")
    return out


def selected_keys(catalog, config):
    config = validate_config(config)
    include, exclude, segments = map(set,(config["include"],config["exclude"],config["segments"]))
    return {key for key,item in catalog.items()
            if key not in exclude and set(item["segments"]) & segments
            and (key in include or (config["mode"]=="auto" and item["default_selected"]))}


def revision(config):
    return hashlib.sha256(json.dumps(validate_config(config),sort_keys=True,separators=(",",":")).encode()).hexdigest()


def fingerprint(catalog, selected):
    evidence = [catalog[k] for k in sorted(selected)]
    return hashlib.sha256(json.dumps(evidence,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def scanner_exclusion(item, segments=None):
    """Explain admission to the current equity-session research adapter.

    All catalog items remain editable; this only describes the current
    strategy's data/session capability, not execution authorization.
    """
    if not item["quote_supported"]:
        return "NO_SUPPORTED_INTRADAY_QUOTE_REFERENCE"
    if not item["option_eligible"]:
        return "NO_PAIRED_NON_EXPIRING_OPTIONS"
    if item["exchange"] not in ("NSE", "BSE"):
        return "SEGMENT_SESSION_NOT_VALIDATED"
    if segments is not None:
        enabled=set(segments)
        if item["exchange"] not in enabled or not any(
            f["paired_options"] and f["exchange"] in enabled for f in item["option_families"]
        ):
            return "EQUITY_OR_DERIVATIVE_SEGMENT_DISABLED"
    return None
