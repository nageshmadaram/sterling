"""Authorized durable stock stream capture -> fixed-window research -> saved cards.

One explicit bounded cycle, using existing subscriptions only. Every enrolled
contract has a frozen hypothesis. No auto-start, order admission or retry.
"""
from dataclasses import fields
from datetime import date
import asyncio
import json
import os
from pathlib import Path
import re

from app.engines.pcr.scalp_research import Rules, validate_rules
from app.engines.pcr.execution_economics import EconomicsError
from app.engines.pcr.sampled_replay import day
from app.services import pcr_recording as rec, pcr_opportunity_scan as scan
from app.services import pcr_durable_recorder as storage, research_workspace as store
from app.services.pcr_transient_scalp import resolve_contract

ENV="STERLING_PCR_DURABLE_STREAM_GRANTS"
MAX_CONTRACTS=32


def permission(owner,account):
    try:
        raw=os.environ.get(ENV,"")
        if not raw or len(raw)>131072:raise ValueError()
        items=json.loads(raw)
        if not isinstance(items,list) or not 1<=len(items)<=8:raise ValueError()
        matches=[g for g in items if isinstance(g,dict) and (g.get("owner"),g.get("account"))==(owner,account)]
        if len(matches)!=1:raise ValueError()
        g=matches[0]
        if (set(g)-{"repeat","retain_job_metadata"}!={"owner","account","evidence_id","valid_until_ms","extended_allowed","retention_allowed",
                     "publish_allowed","storage_root","min_free_bytes","max_db_bytes","duration_ms","contracts"}
                or type(g.get("retain_job_metadata",False)) is not bool
                or any(g[k] is not True for k in ("extended_allowed","retention_allowed","publish_allowed"))
                or not all(isinstance(g[k],str) and 0<len(g[k])<=128 for k in ("owner","account","evidence_id"))
                or not isinstance(g["storage_root"],str) or not Path(g["storage_root"]).is_absolute()
                or any(type(g[k]) is not int for k in ("valid_until_ms","min_free_bytes","max_db_bytes","duration_ms"))
                or not rec.now_ms()<g["valid_until_ms"]<4102444800000
                or g["min_free_bytes"]<storage.MIN_FREE_BYTES or not 1<=g["max_db_bytes"]<=8*1024**3
                or not 3000<=g["duration_ms"]<=15000
                or not isinstance(g["contracts"],list) or not 1<=len(g["contracts"])<=MAX_CONTRACTS):
            raise ValueError()
        if "repeat" in g:
            repeat=g["repeat"]
            if (not isinstance(repeat,dict) or set(repeat)!={"cycles","interval_seconds"}
                    or type(repeat["cycles"]) is not int or not 2<=repeat["cycles"]<=32
                    or type(repeat["interval_seconds"]) is not int or not 35<=repeat["interval_seconds"]<=60):
                raise ValueError()
        names=set()
        for p in g["contracts"]:
            if (not isinstance(p,dict) or set(p)!={"underlying","expiry","symbol","rules"}
                    or not all(isinstance(p[k],str) and re.fullmatch(r"[A-Z0-9&._-]{1,100}",p[k]) for k in ("underlying","symbol"))
                    or date.fromisoformat(p["expiry"]).isoformat()!=p["expiry"]
                    or p["symbol"] in names or not isinstance(p["rules"],dict)
                    or set(p["rules"])!={f.name for f in fields(Rules)}):
                raise ValueError()
            names.add(p["symbol"])
            validate_rules(Rules(**p["rules"]))
        return g
    except (TypeError,ValueError,KeyError,EconomicsError):
        raise store.ResearchError("Reviewed scoped Extended, stream retention, publication and storage grant required") from None


async def enroll(client,g):
    """One master acquisition per venue; exact, non-expiry contract mapping."""
    cash=await client.get_apex_instrument_master("NSE")
    deriv=await client.get_apex_instrument_master("NFO")
    contracts=[]
    cash_tokens={}
    rules={}
    for p in g["contracts"]:
        c,token,_=resolve_contract(cash,deriv,g["account"],p["underlying"],p["expiry"],p["symbol"])
        if c.expiry<=day(rec.now_ms()) or (c.underlying in cash_tokens and cash_tokens[c.underlying]!=token):
            raise store.ResearchError("Stock expiry or ambiguous cash identity")
        contracts.append(c)
        cash_tokens[c.underlying]=token
        rules[c.token]=Rules(**p["rules"])
    grant=rec.Grant(g["owner"],g["account"],g["evidence_id"],g["valid_until_ms"],True,True,True,
                    tuple(contracts),tuple(sorted(cash_tokens.items())))
    rec.validate_grant(grant,g["owner"],g["account"],rec.now_ms()+g["duration_ms"]+5000)
    return grant,rules


async def preflight(owner,account,g,*,cycles,check,write_check):
    """Check necessary archive headroom without promising future payload capacity."""
    from app.services import pcr_opportunity_ledger as ledger, pcr_stream_archive as archive
    from app.services.pcr_capture_capacity import Capacity, blocker
    await check()
    def inspect():
        with store.connection() as conn:
            if permission(owner,account)!=g:
                raise store.ResearchError("Durable stream authorization changed")
            write_check(conn)
            storage._storage(conn,g)
            ledger._schema(conn)
            archive._schema(conn)
            rec._schema(conn)
            def usage(table):
                # Table names are fixed internal constants, never user input.
                n,used=conn.execute(f"""SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0)
                    FROM {table} WHERE owner=? AND account=?""",(owner,account)).fetchone()
                total=conn.execute(f"SELECT COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM {table}").fetchone()[0]
                return n,used,total
            n,u,t=usage("pcr_opportunity_results")
            batches,bu,bt=usage("pcr_stream_batches")
            sessions=conn.execute("SELECT COUNT(*) FROM pcr_recording_sessions").fetchone()[0]
            cap=Capacity(ledger.MAX_ROWS-n,rec.MAX_SESSIONS-sessions,archive.MAX_BATCHES-batches,
                         ledger.MAX_ACCOUNT-u,ledger.MAX_TOTAL-t,
                         archive.MAX_ACCOUNT_BYTES-bu,archive.MAX_TOTAL_BYTES-bt)
            reason=blocker(cap,len(g["contracts"]),cycles)
            if reason is not None:
                raise store.ResearchError(reason+"; existing evidence retained")
    await asyncio.to_thread(inspect)
    await check()


async def run(owner,account,g,grant,rules,*,check,write_check,session_allowed):
    """Evaluate and publish all enrolled results once, including WAIT."""
    if (permission(owner,account)!=g or not callable(check) or not callable(write_check)
            or not callable(session_allowed)):
        raise store.ResearchError("Durable stream authorization changed")
    rec.validate_grant(grant,owner,account,rec.now_ms()+g["duration_ms"]+5000)
    if (grant.evidence_id!=g["evidence_id"] or grant.valid_until_ms!=g["valid_until_ms"]
            or [(c.underlying,c.expiry,c.symbol) for c in grant.contracts]!=
                [(p["underlying"],p["expiry"],p["symbol"]) for p in g["contracts"]]
            or rules!={c.token:Rules(**p["rules"]) for c,p in zip(grant.contracts,g["contracts"])}):
        raise store.ResearchError("Frozen stream enrollment or hypothesis changed")
    def guard(conn):
        if permission(owner,account)!=g:
            raise store.ResearchError("Durable stream authorization changed")
        write_check(conn)
        storage._storage(conn,g)
    def check_storage():
        with store.connection() as conn:guard(conn)
    async def authorize(o,a):
        if (o,a)!=(owner,account) or not session_allowed(rec.now_ms(),"NFO"):
            raise store.ResearchError("Regular stock session or account unavailable")
        await check()
        await asyncio.to_thread(check_storage)
        return grant
    await preflight(owner,account,g,cycles=1,check=check,write_check=write_check)
    from app.services import pcr_scalp_progress as progress
    binding=None
    def started(cid):
        nonlocal binding
        binding=progress.bind(owner,account,cid,g,grant,rules)
    try:
        result=await rec.record(owner,account,authorize=authorize,duration_ms=g["duration_ms"],
                                flush_interval_ms=500,storage_guard=guard,on_started=started)
    finally:
        if binding is not None:
            progress.unbind(owner,binding)
    cid=result["capture_id"]
    if result["state"]!="stopped":
        raise store.ResearchError("Capture interrupted; no automatic publication")
    async def authorized(o,a,capture_id):
        if (o,a,capture_id)!=(owner,account,cid):return False
        await authorize(o,a)
        return True
    def publication_guard(conn):
        guard(conn)
        row=conn.execute("SELECT state FROM pcr_recording_sessions WHERE owner=? AND account=? AND capture_id=?",
                         (owner,account,cid)).fetchone()
        if row is None or row[0]!="stopped":
            raise store.ResearchError("Completed recording identity unavailable")
    published=await scan.evaluate_and_publish(owner,account,cid,authorize_read=authorized,
        authorize_publish=authorized,rules_by_token=rules,session_allowed=session_allowed,publication_guard=publication_guard)
    return {"version":"pcr-durable-stream-cycle-v1","account_id":account,"capture_id":cid,
            "state":"completed","enrolled":len(grant.contracts),"saved":len(published["saved"]),
            "results":[{"id":x["id"],"underlying":x["underlying"],"expiry":x["expiry"],
                        "status":x["status"]} for x in published["saved"]],
            "qualified":False,"live_entry_authorized":False,"actual_net_pnl":None,
            "provider_entitlement_verified":False,"market_wide":False,"new_subscriptions":0,
            "exchange_sequence_verified":False,"automatic_restart":False}
