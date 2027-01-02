"""Opt-in retention of exact automatic scan decisions, never an order ledger.

The existing transient permission alone is insufficient. Only compact, server-
computed decisions are saved. No chain backfill, raw tick storage, eviction or
automatic grant provisioning.
"""
import hashlib
import json
import math
import re
from pathlib import Path

MODES={"continuation":"Intraday","context_continuation":"Intraday","breakout":"Intraday",
       "reversal":"Intraday","btst":"BTST","directional":"Expiry","dual":"Dual","hero_zero":"Expiry"}
CARD_FIELDS=("underlying","exchange","expiry","mode","side","strike","symbol","spot","ltp",
             "max_entry","entry_reference","quantity","quote_ms","signal_ms","full_loss_reference")
MIN_FREE=1024**3
MAX_AUTOMATIC_RECORD=16*1024
SQLITE_RESERVE=4*1024**2

def valid_policy(value):
    return (isinstance(value,dict) and set(value)=={"retention_allowed","publish_allowed","storage_root",
            "min_free_bytes","max_db_bytes"} and value["retention_allowed"] is True and value["publish_allowed"] is True
            and isinstance(value["storage_root"],str) and 0<len(value["storage_root"])<=4096
            and Path(value["storage_root"]).is_absolute()
            and type(value["min_free_bytes"]) is int and value["min_free_bytes"]>=MIN_FREE
            and type(value["max_db_bytes"]) is int and 0<value["max_db_bytes"]<=8*1024**3)

def positive(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0

def stamp(x):
    return type(x) is int and 0<x<4102444800000

def build_payload(account,*,job_id,ordinal,plan_hash,scope,result):
    mode=scope["mode"]
    decision=result["result"]
    state,reason,card=decision["status"],decision["reason"],decision["card"]
    evaluated=result["evaluated_ms"]
    if (not isinstance(account,str) or not account or
        not isinstance(job_id,str) or not re.fullmatch(r"[a-f0-9]{32}",job_id)
        or type(ordinal) is not int or not 1<=ordinal<=1024
        or not isinstance(plan_hash,str) or not re.fullmatch(r"[a-f0-9]{64}",plan_hash)
        or mode not in MODES or scope["exchange"] not in ("NFO","BFO")
        or not isinstance(scope["underlying"],str) or not scope["underlying"]
        or not isinstance(scope["expiry"],str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",scope["expiry"])
        or result.get("account_id")!=account or any(result.get(k)!=v for k,v in scope.items())
        or result.get("observations")!=3 or result.get("qualified") is not False
        or result.get("live_entry_authorized") is not False or result.get("retention")!="transient_memory_only"
        or not stamp(evaluated) or state not in ("candidate","wait")
        or (state=="candidate")!=(card is not None)
        or (reason is not None and (not isinstance(reason,str) or len(reason)>2000))):
        raise ValueError("Invalid automatic history decision scope or chronology")
    compact=None
    if card is not None:
        if (not isinstance(card,dict) or any(card.get(k)!=v for k,v in scope.items())
            or not isinstance(card.get("symbol"),str) or not card["symbol"]
            or card.get("side") not in (("dual",) if mode=="dual" else ("call","put"))
            or not all(positive(card.get(k)) for k in ("strike","spot","ltp","max_entry","entry_reference","quantity","full_loss_reference"))
            or type(card["quantity"]) is not int or card["entry_reference"]>card["max_entry"]
            or not stamp(card.get("quote_ms")) or not stamp(card.get("signal_ms"))
            or not card["quote_ms"]<=card["signal_ms"]<=evaluated):
            raise ValueError("Invalid automatic history card")
        compact={k:card[k] for k in CARD_FIELDS}
        if mode=="btst" and card.get("overnight_coverage")=="partial":
            compact["overnight_coverage"]="partial"
        # These are the existing reviewed compact presentation projections.
        # Never copy arbitrary provider, account or broker payload fields.
        for k in ("planning","intelligence","dynamic_levels"):
            if card.get(k) is not None:compact[k]=card[k]
    req={"account_id":account,**scope,"job_id":job_id,"evaluation_ordinal":ordinal,
         "plan_sha256":plan_hash,"observations":3}
    reply={"account_id":account,"request":req,"later_snapshot_ids":[],
           "result":{"version":"pcr-automatic-history-v1","qualified":False,
                     "live_entry_authorized":False,"actual_net_pnl":None,"performance_verified":False,
                     "status":state,"reason":reason,"evaluated_ms":evaluated,"card":compact}}
    return {"strategy":MODES[mode],"subtype":"automatic_observation","instrument_class":"unknown",
            "underlying":scope["underlying"],"exchange":scope["exchange"],"expiry":scope["expiry"],
            "status":state,"qualified":False,"live":False,"reply":reply}

def preflight(owner,account,grant,current,guard,required_rows):
    from app.services import research_workspace as store,pcr_opportunity_ledger as ledger
    from app.services.pcr_durable_recorder import _storage
    policy=grant.get("signal_history")
    if not valid_policy(policy) or not callable(guard) or current()!=grant:
        raise store.ResearchError("Reviewed signal history retention permission required")
    with store.connection() as conn:
        guard(conn)
        physical=_storage(conn,policy)
        ledger._schema(conn)
        n,used=conn.execute("""SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0)
            FROM pcr_opportunity_results WHERE owner=? AND account=?""",(owner,account)).fetchone()
        total=conn.execute("SELECT COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM pcr_opportunity_results").fetchone()[0]
        if type(required_rows) is not int or not 1<=required_rows<=1024:
            raise store.ResearchError("Invalid signal history evaluation budget")
        reserve=required_rows*MAX_AUTOMATIC_RECORD
        if (n+required_rows>ledger.MAX_ROWS or used+reserve>ledger.MAX_ACCOUNT or total+reserve>ledger.MAX_TOTAL
                or physical["free_bytes"]<policy["min_free_bytes"]+reserve+SQLITE_RESERVE
                or physical["database_bytes"]+reserve+SQLITE_RESERVE>policy["max_db_bytes"]):
            raise store.ResearchError("Signal history capacity unavailable; prior evidence retained")

def publish(owner,account,grant,current,guard,*,job_id,ordinal,plan,result):
    from app.services import research_workspace as store,pcr_opportunity_ledger as ledger
    from app.services.pcr_durable_recorder import _storage
    policy=grant.get("signal_history")
    if not valid_policy(policy) or not callable(guard):
        raise store.ResearchError("Reviewed signal history retention permission required")
    try:
        scope={k:getattr(plan,k) for k in ("underlying","exchange","expiry","mode")}
        plan_hash=hashlib.sha256(plan.model_dump_json(exclude={"monitor_id"}).encode()).hexdigest()
        payload=build_payload(account,job_id=job_id,ordinal=ordinal,plan_hash=plan_hash,scope=scope,result=result)
        if (grant.get("background") is True and scope["mode"] in ("directional","dual","btst")
                and (scope["exchange"],scope["underlying"]) in (("NFO","NIFTY"),("BFO","SENSEX"))):
            payload["instrument_class"]="index"
        if len(json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode())>MAX_AUTOMATIC_RECORD:
            raise ValueError("Compact history decision exceeds record budget")
    except (ValueError,KeyError,TypeError) as exc:
        raise store.ResearchError("Automatic history evidence invalid") from exc
    with store.connection() as conn:
        if current()!=grant:raise store.ResearchError("Signal history authorization changed")
        guard(conn)
        _storage(conn,policy)
        return ledger._persist(conn,owner,account,payload)
