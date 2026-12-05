"""Durable, operator-scoped REST chain recording. No orders or subscriptions.

The lease is a cross-worker fence, not an exchange feed sequence. Restart
reconciliation marks abandoned jobs interrupted; never backfills or resumes.
The archive and per-capture journal commit atomically. All quotes are retained
under the existing archive quotas; no automatic eviction or quota bypass.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import time

from app.services import research_workspace as store

ENV="STERLING_PCR_DURABLE_RECORDING_GRANTS"
MAX_SCOPES=32
MAX_JOBS=1024
MAX_EVENTS=20000
LEASE_MS=120000
MIN_FREE_BYTES=1024**3
MAX_DURATION_MS=6*60*60*1000
_tasks={}


def now_ms():
    return time.time_ns()//1000000


def permission(owner,account):
    raw=os.environ.get(ENV,"")
    try:
        if not raw or len(raw)>131072:raise ValueError()
        items=json.loads(raw)
        if not isinstance(items,list) or not 1<=len(items)<=8:raise ValueError()
        matches=[x for x in items if isinstance(x,dict) and (x.get("owner"),x.get("account"))==(owner,account)]
        if len(matches)!=1:raise ValueError()
        g=matches[0]
        if set(g)!={"owner","account","evidence_id","valid_until_ms","extended_allowed","retention_allowed",
                   "storage_root","min_free_bytes","max_db_bytes","duration_ms","interval_seconds","capture_limit","scopes"}:
            raise ValueError()
        if (g["extended_allowed"] is not True or g["retention_allowed"] is not True
                or not isinstance(g["evidence_id"],str) or not 1<=len(g["evidence_id"])<=128
                or not isinstance(g["storage_root"],str) or not Path(g["storage_root"]).is_absolute()
                or any(type(g[k]) is not int for k in ("valid_until_ms","min_free_bytes","max_db_bytes",
                    "duration_ms","interval_seconds","capture_limit"))
                or not now_ms()<g["valid_until_ms"]<4102444800000
                or g["min_free_bytes"]<MIN_FREE_BYTES or not 1<=g["max_db_bytes"]<=8*1024**3
                or not 35000<=g["duration_ms"]<=MAX_DURATION_MS or not 35<=g["interval_seconds"]<=60
                or not 1<=g["capture_limit"]<=512
                or not isinstance(g["scopes"],list) or not 1<=len(g["scopes"])<=MAX_SCOPES):
            raise ValueError()
        pairs=[]
        for p in g["scopes"]:
            if (not isinstance(p,dict) or set(p)!={"underlying","exchange"} or
                    not isinstance(p["underlying"],str) or not re.fullmatch(r"[A-Z0-9 .&_/-]{1,50}",p["underlying"])
                    or p["exchange"] not in ("NFO","BFO")):
                raise ValueError()
            store.symbol(p["underlying"])
            pairs.append((p["underlying"],p["exchange"]))
        if len(set(pairs))!=len(pairs) or g["capture_limit"]<len(pairs):raise ValueError()
        return g
    except (TypeError,ValueError,KeyError):
        raise store.ResearchError("Scoped Extended and durable retention/storage grant required") from None


def _digest(g):
    return hashlib.sha256(json.dumps(g,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _storage(conn,g):
    try:
        path=Path(next(row[2] for row in conn.execute("PRAGMA database_list") if row[1]=="main")).resolve(strict=True)
        root=Path(g["storage_root"]).resolve(strict=True)
        if not root.is_dir() or not path.is_file() or not path.is_relative_to(root) or path.stat().st_dev!=root.stat().st_dev:
            raise ValueError()
        if os.statvfs(path.parent).f_flag & os.ST_RDONLY:
            raise ValueError("Archive filesystem is read-only")
        free=shutil.disk_usage(path.parent).free
        size=sum(p.stat().st_size for p in (path,Path(str(path)+"-wal"),Path(str(path)+"-shm"),Path(str(path)+"-journal")) if p.exists())
        # Reserve worst supported snapshot plus SQLite/manifest overhead.
        if free<g["min_free_bytes"]+4*1024**2 or size+4*1024**2>g["max_db_bytes"]:
            raise ValueError()
        return {"database_bytes":size,"free_bytes":free}
    except (OSError,ValueError,StopIteration):
        raise store.ResearchUnavailable("Approved archive storage or physical headroom unavailable") from None


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_durable_jobs (
        owner TEXT NOT NULL, account TEXT NOT NULL, id TEXT NOT NULL, grant_digest TEXT NOT NULL,
        scopes TEXT NOT NULL, started_ms INTEGER NOT NULL, deadline_ms INTEGER NOT NULL,
        lease_until_ms INTEGER NOT NULL, updated_ms INTEGER NOT NULL, capture_limit INTEGER NOT NULL,
        state TEXT NOT NULL, reason TEXT, PRIMARY KEY(owner,account,id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_durable_events (
        owner TEXT NOT NULL, account TEXT NOT NULL, job_id TEXT NOT NULL, seq INTEGER NOT NULL,
        underlying TEXT NOT NULL, exchange TEXT NOT NULL, snapshot_id TEXT NOT NULL,
        ready_ms INTEGER NOT NULL, observed_ms INTEGER NOT NULL, deduplicated INTEGER NOT NULL,
        PRIMARY KEY(owner,account,job_id,seq))""")
    conn.execute("CREATE INDEX IF NOT EXISTS pcr_durable_jobs_scope ON pcr_durable_jobs(owner,state,started_ms)")


def _recover(conn,now):
    conn.execute("""UPDATE pcr_durable_jobs SET state='interrupted',
        reason='Writer lease expired; unobserved interval unknown',updated_ms=?
        WHERE state='running' AND (lease_until_ms<=? OR updated_ms>?)""",(now,now,now))


def _assert(conn,owner,account,jid,g,now):
    row=conn.execute("""SELECT grant_digest,started_ms,deadline_ms,lease_until_ms,updated_ms,capture_limit
        FROM pcr_durable_jobs WHERE owner=? AND account=? AND id=? AND state='running'""",
        (owner,account,jid)).fetchone()
    if not row or row[0]!=_digest(g) or not row[1]<=row[4]<=now<min(row[2],row[3]) or permission(owner,account)!=g:
        raise store.ResearchError("Durable recorder writer fence or authorization changed")
    count=conn.execute("SELECT COUNT(*) FROM pcr_durable_events WHERE owner=? AND account=? AND job_id=?",
        (owner,account,jid)).fetchone()[0]
    if count>=row[5] or conn.execute("SELECT COUNT(*) FROM pcr_durable_events").fetchone()[0]>=MAX_EVENTS:
        raise store.ResearchError("Recording journal quota reached; existing evidence preserved")
    _storage(conn,g)
    return count


def _status(conn,owner,account,jid=None):
    query="""SELECT id,scopes,started_ms,deadline_ms,updated_ms,capture_limit,state,reason
        FROM pcr_durable_jobs WHERE owner=? AND account=?"""
    args=[owner,account]
    if jid is not None:query+=" AND id=?";args.append(jid)
    row=conn.execute(query+" ORDER BY started_ms DESC,id DESC LIMIT 1",args).fetchone()
    if row is None:return None
    jid=row[0]
    scopes=json.loads(row[1])
    counts=conn.execute("""SELECT underlying,exchange,COUNT(*),SUM(deduplicated),MAX(observed_ms)
        FROM pcr_durable_events WHERE owner=? AND account=? AND job_id=? GROUP BY underlying,exchange""",
        (owner,account,jid)).fetchall()
    by={(a,b):(n,d,t) for a,b,n,d,t in counts}
    coverage=[]
    for p in scopes:
        n,d,t=by.get((p["underlying"],p["exchange"]),(0,0,None))
        coverage.append({**p,"attempts_saved":n,"unique_snapshots":n-d,"duplicates":d,"last_saved_ms":t})
    return {"version":"pcr-durable-recorder-v1","account_id":account,"job_id":jid,"started_ms":row[2],
            "deadline_ms":row[3],"updated_ms":row[4],"capture_limit":row[5],"state":row[6],"reason":row[7],
            "captured":sum(r["attempts_saved"] for r in coverage),"coverage":coverage,
            "retention":"preserve_all_refuse_at_quota","automatic_restart":False,
            "provider_capacity_verified":False,"wire_receipt_verified":False,"market_wide":False,
            "qualified":False,"live_entry_authorized":False}


def status(owner,account):
    permission(owner,account)
    with store.connection() as conn:
        _schema(conn)
        _recover(conn,now_ms())
        return _status(conn,owner,account)


def _open(owner,account,g,*,write_check=None):
    now=now_ms()
    if permission(owner,account)!=g:raise store.ResearchError("Recording grant changed")
    deadline=min(g["valid_until_ms"],now+g["duration_ms"])
    if deadline-now<35000:raise store.ResearchError("Recording grant has insufficient remaining validity")
    jid=secrets.token_hex(16)
    with store.connection() as conn:
        _schema(conn)
        _recover(conn,now)
        if write_check is not None:write_check(conn)
        _storage(conn,g)
        if (conn.execute("SELECT 1 FROM pcr_durable_jobs WHERE owner=? AND state='running'",(owner,)).fetchone()
                or conn.execute("SELECT COUNT(*) FROM pcr_durable_jobs WHERE state='running'").fetchone()[0]>=4):
            raise store.ResearchError("Durable recorder already running or capacity reached")
        if conn.execute("SELECT COUNT(*) FROM pcr_durable_jobs").fetchone()[0]>=MAX_JOBS:
            raise store.ResearchError("Recording manifest quota reached; existing evidence preserved")
        conn.execute("""INSERT INTO pcr_durable_jobs VALUES (?,?,?,?,?,?,?,?,?,?,'running',NULL)""",
            (owner,account,jid,_digest(g),json.dumps(g["scopes"],separators=(",",":")),now,deadline,
             min(deadline,now+LEASE_MS),now,g["capture_limit"]))
        return _status(conn,owner,account,jid)


def _finish(owner,account,jid,state,reason):
    with store.connection() as conn:
        _schema(conn)
        conn.execute("""UPDATE pcr_durable_jobs SET state=?,reason=?,updated_ms=?
            WHERE owner=? AND account=? AND id=? AND state='running'""",
            (state,reason,now_ms(),owner,account,jid))


def stop(owner,account,jid):
    with store.connection() as conn:
        _schema(conn)
        changed=conn.execute("""UPDATE pcr_durable_jobs SET state='stopped',reason='Explicit stop',updated_ms=?
            WHERE owner=? AND account=? AND id=? AND state='running'""",(now_ms(),owner,account,jid)).rowcount
        if changed!=1:raise store.ResearchError("Active recording unavailable to this account")
    return {"account_id":account,"job_id":jid,"stopped":True}


def _renew(owner,account,jid,g,*,write_check=None):
    now=now_ms()
    with store.connection() as conn:
        _assert(conn,owner,account,jid,g,now)
        if write_check is not None:write_check(conn)
        conn.execute("""UPDATE pcr_durable_jobs SET lease_until_ms=MIN(deadline_ms,?),updated_ms=?
            WHERE owner=? AND account=? AND id=?""",(now+LEASE_MS,now,owner,account,jid))


def _save(owner,account,jid,g,p,snapshot,receipt,lease,*,write_check=None):
    if receipt is None or (snapshot.get("kind"),snapshot.get("underlying"),snapshot.get("exchange"))!=("chain",p["underlying"],p["exchange"]):
        raise store.ResearchError("Recorder snapshot scope or receipt unavailable")
    def guard(conn):
        _assert(conn,owner,account,jid,g,now_ms())
        if write_check is not None:write_check(conn)
    def on_saved(conn,result,now):
        count=_assert(conn,owner,account,jid,g,now)
        if write_check is not None:write_check(conn)
        conn.execute("""INSERT INTO pcr_durable_events VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (owner,account,jid,count+1,p["underlying"],p["exchange"],result["id"],
             receipt.ready_ms,now,int(result["deduplicated"])))
        conn.execute("""UPDATE pcr_durable_jobs SET updated_ms=?,lease_until_ms=MIN(deadline_ms,?)
            WHERE owner=? AND account=? AND id=?""",(now,now+LEASE_MS,owner,account,jid))
    return store.archive(owner,account,snapshot,receipt=receipt,lease=lease,guard=guard,on_saved=on_saved)


async def _run(owner,account,jid,g,deadline,read,check,allowed,write_check=None):
    state,reason="completed","Capture budget reached"
    try:
        for i in range(g["capture_limit"]):
            p=g["scopes"][i%len(g["scopes"])]
            if now_ms()+25000>=deadline:
                reason="Recording time budget reached";break
            if not allowed(now_ms(),p["exchange"]):
                reason="Regular session ended or unavailable";break
            await check()
            await asyncio.to_thread(_renew,owner,account,jid,g,write_check=write_check)
            lease=await asyncio.to_thread(store.begin_record,owner,account)
            try:
                async with asyncio.timeout(25):
                    snapshot,receipt=await read(p)
                    await check()
                    if not allowed(now_ms(),p["exchange"]):
                        raise store.ResearchError("Session changed during acquisition")
                    await asyncio.to_thread(_save,owner,account,jid,g,p,snapshot,receipt,lease,write_check=write_check)
            finally:
                await asyncio.to_thread(store.cancel_record,owner,account,lease)
            if i+1<g["capture_limit"]:
                if now_ms()+g["interval_seconds"]*1000+25000>=deadline:
                    reason="Recording time budget reached";break
                await asyncio.sleep(g["interval_seconds"])
    except asyncio.CancelledError:
        state,reason="interrupted","Process cancellation; unobserved interval unknown"
        raise
    except Exception:
        state,reason="interrupted","Acquisition, quota, storage, account or authorization failure; no retry"
    finally:
        try:
            await asyncio.to_thread(_finish,owner,account,jid,state,reason)
        finally:
            _tasks.pop(jid,None)


async def start(owner,account,g,read,check,allowed,*,write_check=None):
    await check()
    job=await asyncio.to_thread(_open,owner,account,g,write_check=write_check)
    jid=job["job_id"]
    _tasks[jid]=asyncio.create_task(_run(owner,account,jid,g,job["deadline_ms"],read,check,allowed,write_check))
    return job
