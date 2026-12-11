"""Authenticated strategy universe configuration and discovery.

Preferences are scoped to the active real account and owner; no order route.
The catalog is discovered afresh on broker-cache refresh, never a static list.
"""
from datetime import datetime
import hashlib
import json
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.services import db, stepup_signals, stepup_classification
from app.services.exchanges.kite import accounts
from app.services.strategy_universe import (
    SEGMENTS, discover, default_config, validate_config, selected_keys, revision, fingerprint, scanner_exclusion,
)

IST = ZoneInfo("Asia/Kolkata")


def config_key(user_id, account_id):
    return "strategy_universe_v1:" + hashlib.sha256(
        json.dumps([user_id, account_id], separators=(",",":")).encode()).hexdigest()


def load_config(key):
    raw = db.get_config_strict(key, "")
    return validate_config(json.loads(raw)) if raw else default_config()


async def context(user, account_id):
    acct, reason = stepup_signals._connection_reason(user)
    if reason or acct is None:
        raise HTTPException(409, reason or "MARKET_DATA_ACCOUNT_REQUIRED")
    aid = str(acct.id)
    if account_id != aid:
        raise HTTPException(409, "ACCOUNT_CHANGED")
    stamp = acct.last_login_at_ms
    client = await accounts.acquire_client(acct)
    if not stepup_signals._account_matches(user.user_id, aid, stamp, client):
        raise HTTPException(409, "ACCOUNT_CHANGED")
    master, mf, mf_ok = await client.get_strategy_instrument_catalog()
    day = datetime.now(IST).date()
    catalog = discover(master, mf, day)
    if not stepup_signals._account_matches(user.user_id, aid, stamp, client):
        raise HTTPException(409, "ACCOUNT_CHANGED")
    coverage = {seg: {"master_rows": sum(isinstance(r,dict) and r.get("exchange")==seg for r in master),
                      "available": any(isinstance(r,dict) and r.get("exchange")==seg for r in master)}
                for seg in SEGMENTS if seg!="MF"}
    coverage["MF"] = {"master_rows":len(mf), "available":mf_ok}
    return config_key(user.user_id, aid), catalog, coverage, client, stamp


def payload(catalog, coverage, config, *, search="", segment="", offset=0, limit=100):
    selected = selected_keys(catalog, config)
    needle = search.strip().casefold()
    def match(item):
        return ((not segment or segment in item["segments"])
                and (not needle or needle in (item["key"]+" "+item["name"]+" "+item["symbol"]).casefold()))
    rows = sorted((v for v in catalog.values() if match(v)),
                  key=lambda v:(v["key"] not in selected, v["kind"]!="index", v["key"]))
    return {"config":config,"revision":revision(config),"universe_fingerprint":fingerprint(catalog,selected),
            "coverage":coverage,"catalog_count":len(catalog),"selected_count":len(selected),
            "option_eligible_count":sum(catalog[k]["option_eligible"] for k in selected),
            "quote_supported_count":sum(catalog[k]["quote_supported"] for k in selected),
            "unavailable_saved_keys":sorted((set(config["include"])|set(config["exclude"]))-catalog.keys()),
            "match_count":len(rows),"offset":offset,"limit":limit,
            "items":[{**v,"selected":v["key"] in selected,"scanner_exclusion":scanner_exclusion(v,config['segments'])} for v in rows[offset:offset+limit]],
            "live_execution":False,"strategy_eligibility_verified":False}


async def get_universe(user, account_id, **filters):
    key, catalog, coverage, _, _ = await context(user, account_id)
    return payload(catalog, coverage, load_config(key), **filters)


async def save_universe(user, account_id, config, expected_revision):
    key, catalog, coverage, client, stamp = await context(user, account_id)
    try:
        config = validate_config(config)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not db.is_available():
        raise HTTPException(503, "UNIVERSE_STORAGE_UNAVAILABLE")
    # Serialize revision comparison and write across workers/processes.
    # The SQLite transaction, not the event-loop scheduling, is the guard.
    with db.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
            raise HTTPException(409,"ACCOUNT_CHANGED")
        row=conn.execute("SELECT value FROM system_config WHERE key=?",(key,)).fetchone()
        old=validate_config(json.loads(row["value"])) if row and row["value"] else default_config()
        if revision(old) != expected_revision:
            raise HTTPException(409, "UNIVERSE_CHANGED_RELOAD")
        new_keys=(set(config["include"])|set(config["exclude"]))-(set(old["include"])|set(old["exclude"]))
        if not new_keys <= catalog.keys():
            raise HTTPException(422, "UNKNOWN_INSTRUMENT_KEY")
        conn.execute("INSERT OR REPLACE INTO system_config (key,value) VALUES (?,?)",
                     (key,json.dumps(config,sort_keys=True,separators=(",",":"))))
    return payload(catalog, coverage, config)


def load_classification(key, now):
    raw=db.get_config_strict(key+":classification","")
    if not raw:
        return None, "CLASSIFICATION_NOT_IMPORTED"
    try:
        return stepup_classification.validate_document(json.loads(raw),now), None
    except (ValueError, TypeError, KeyError):
        return None, "CLASSIFICATION_EXPIRED_OR_INVALID"


async def save_classification(user, account_id, document):
    key,catalog,_,client,stamp=await context(user,account_id)
    try:
        doc=stepup_classification.validate_document(document,datetime.now(IST))
        if any(r["key"] not in catalog or catalog[r["key"]]["kind"]!="stock" for r in doc["rows"]):
            raise ValueError("classification contains unknown/nonstock listing")
        stepup_classification.enrich(catalog,doc)
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(422,str(exc)) from exc
    if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
        raise HTTPException(409,"ACCOUNT_CHANGED")
    db.set_config_strict(key+":classification",json.dumps(doc,separators=(",",":")))
    return {"source":doc["source"],"known_at":doc["known_at"],"valid_until":doc["valid_until"],
            "row_count":len(doc["rows"]),"fingerprint":stepup_classification.digest(doc),
            "source_independently_verified":False,"live_execution":False}
