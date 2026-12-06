"""Recover normally stopped owned stream captures under current scoped rules.

Historical callback research, not original live signal recovery. Never opens a
broker connection or records new ticks. No search for favorable windows.
"""
import asyncio
import json
import re

from app.engines.pcr.scalp_research import Contract, Rules, validate_contract, validate_rules
from app.engines.pcr.execution_economics import EconomicsError
from app.services import research_workspace as store, pcr_recording as rec
from app.services import pcr_stream_pipeline as pipeline, pcr_opportunity_scan as scan
from app.services import pcr_opportunity_ledger as ledger, pcr_durable_recorder as storage

MAX_RECOVERY_SESSIONS=8
POLICY="owned_stopped_stream_current_rules_v1"


def approved_rules(manifest,owner,account,grant):
    if (not isinstance(manifest,dict) or (manifest.get("owner"),manifest.get("account"))!=(owner,account)
            or any(manifest.get(k) is not True for k in ("extended_allowed","retention_allowed","storage_allowed"))):
        return None
    try:
        contracts=[Contract(**c) for c in manifest["contracts"]]
        approved={(p["underlying"],p["expiry"],p["symbol"]):p["rules"] for p in grant["contracts"]}
        if not 1<=len(contracts)<=32 or len({c.token for c in contracts})!=len(contracts):
            return None
        rules={}
        for c in contracts:
            validate_contract(c)
            key=(c.underlying,c.expiry,c.symbol)
            if c.account!=account or key not in approved:return None
            rule=Rules(**approved[key])
            validate_rules(rule)
            rules[c.token]=rule
        return rules
    except (TypeError,ValueError,KeyError,EconomicsError):
        return None


def _published(conn,owner,account):
    ledger._schema(conn)
    rows=conn.execute("""SELECT payload FROM pcr_opportunity_results
        WHERE owner=? AND account=? AND json_extract(payload,'$.subtype')='stock_stream'""",(owner,account))
    ids=set()
    for row in rows:
        payload=json.loads(row[0])
        capture=payload["reply"]["request"]["capture_id"]
        if not isinstance(capture,str) or not re.fullmatch(r"[a-f0-9]{32}",capture):
            raise store.ResearchError("Saved scalp capture identity invalid")
        ids.add(capture)
    return ids


def inventory(owner,account,grant,start,end,now,guard):
    with store.connection() as conn:
        guard(conn)
        rec._schema(conn)
        existing=_published(conn,owner,account)
        rows=conn.execute("""SELECT capture_id,manifest,state,updated_ms FROM pcr_recording_sessions
            WHERE owner=? AND account=? AND started_ms>=? AND started_ms<? AND started_ms<=?
            ORDER BY started_ms,capture_id LIMIT ?""",(owner,account,start,end,now,rec.MAX_SESSIONS+1)).fetchall()
        if len(rows)>rec.MAX_SESSIONS:raise store.ResearchError("Recording inventory exceeds supported bound")
        eligible=[];skipped=prior=0
        for row in rows:
            cid=row["capture_id"]
            if cid in existing:prior+=1;continue
            if row["state"]!="stopped" or row["updated_ms"]>now or not isinstance(cid,str) or not re.fullmatch(r"[a-f0-9]{32}",cid):
                skipped+=1;continue
            try:manifest=json.loads(row["manifest"])
            except (TypeError,ValueError):skipped+=1;continue
            rules=approved_rules(manifest,owner,account,grant)
            if rules is None:skipped+=1;continue
            eligible.append((cid,manifest,rules))
    return eligible[:MAX_RECOVERY_SESSIONS],len(eligible),len(rows),prior,skipped


async def recover(owner,account,grant,*,start,end,now,check,guard,session_allowed):
    if (not all(type(x) is int for x in (start,end,now)) or not 0<start<end
            or end-start>15*86400000 or start>now
            or end>((now+19800000)//86400000+1)*86400000-19800000
            or not callable(guard) or not callable(session_allowed)
            or pipeline.permission(owner,account)!=grant):
        raise store.ResearchError("Explicit bounded stream recovery scope required")
    await check()
    def write_guard(conn):
        if pipeline.permission(owner,account)!=grant:
            raise store.ResearchError("Historical stream publication authorization changed")
        guard(conn)
        storage._storage(conn,grant)
    batch,eligible,total,prior,skipped=await asyncio.to_thread(inventory,owner,account,grant,start,end,now,write_guard)
    retained=candidates=completed=0
    for cid,manifest,rules in batch:
        await check()
        async def authorize(o,a,capture):
            if (o,a,capture)!=(owner,account,cid):return False
            await check()
            if pipeline.permission(owner,account)!=grant:return False
            session=await asyncio.to_thread(rec.session,owner,account,cid)
            return session["state"]=="stopped" and session["manifest"]==manifest and approved_rules(manifest,owner,account,grant)==rules
        def publication_guard(conn):
            write_guard(conn)
            row=conn.execute("""SELECT manifest,state FROM pcr_recording_sessions
                WHERE owner=? AND account=? AND capture_id=?""",(owner,account,cid)).fetchone()
            if (row is None or row["state"]!="stopped" or json.loads(row["manifest"])!=manifest
                    or cid in _published(conn,owner,account)):
                raise store.ResearchError("Recording changed or has already been published; refresh inventory")
        result=await scan.evaluate_and_publish(owner,account,cid,authorize_read=authorize,authorize_publish=authorize,
            rules_by_token=rules,session_allowed=session_allowed,publication_guard=publication_guard)
        saved=result["saved"]
        if len(saved)!=len(rules):
            raise store.ResearchError("Recovered stream result coverage mismatch")
        completed+=1;retained+=len(saved);candidates+=sum(r["status"]=="candidate" for r in saved)
    return {"account_id":account,"policy":POLICY,"from_ms":start,"until_ms":end,
            "input_sessions":total,"previously_published":prior,"skipped_sessions":skipped,
            "eligible_sessions":eligible,"completed_sessions":completed,"remaining_sessions":eligible-completed,
            "retained_decisions":retained,"candidates":candidates,"wait":retained-candidates,
            "live_entry_authorized":False,"performance_verified":False}
