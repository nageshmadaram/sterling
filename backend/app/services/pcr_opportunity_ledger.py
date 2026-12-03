"""Immutable historical opportunity results, never an execution ledger.

Only trusted server evaluators may publish. No browser payload save endpoint,
live market claims, or cross-account reads. Unknown instrument class remains
unknown rather than inferring stock/index from an incomplete symbol list.
"""
import hashlib
import json
import time
from app.services import research_workspace as store

MAX_RECORD=256*1024
MAX_ACCOUNT=8*1024*1024
MAX_TOTAL=32*1024*1024
MAX_ROWS=256


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_opportunity_results (
      owner TEXT NOT NULL,account TEXT NOT NULL,id TEXT NOT NULL,
      created_ms INTEGER NOT NULL,payload TEXT NOT NULL,
      PRIMARY KEY(owner,account,id))""")
    conn.execute("""CREATE INDEX IF NOT EXISTS pcr_opportunity_results_scope
        ON pcr_opportunity_results(owner,account,created_ms,id)""")


def _decode(row):
    if hashlib.sha256(row["payload"].encode("utf-8")).hexdigest()!=row["id"]:
        raise store.ResearchError("Opportunity result integrity mismatch")
    return {"id":row["id"],"created_ms":row["created_ms"],**json.loads(row["payload"])}


def publish_continuation(owner,account,reply):
    """Store the exact server-computed lifecycle response, not a real fill."""
    r=reply["result"]
    req=reply["request"]
    if (reply["account_id"]!=account or req["account_id"]!=account
            or any(req[k]!=reply[k] for k in ("underlying","exchange"))
            or r["version"]!="pcr-continuation-lifecycle-v1" or r["qualified"] is not False
            or r["live_entry_authorized"] is not False or r["actual_net_pnl"] is not None):
        raise store.ResearchError("Invalid research-only opportunity result")
    payload={"strategy":"Intraday","subtype":"continuation","instrument_class":"unknown",
             "underlying":reply["underlying"],"exchange":reply["exchange"],"expiry":req["expiry"],
             "status":"candidate" if r["decision"]["status"]=="candidate" else "wait",
             "qualified":False,"live":False,"reply":reply}
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False)
    size=len(raw.encode("utf-8"))
    identity=hashlib.sha256(raw.encode("utf-8")).hexdigest()
    with store.connection() as conn:
        _schema(conn)
        args=(owner,account,identity)
        existing=conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND id=?",args).fetchone()
        if existing:
            return _decode(existing)
        n,used=conn.execute("""SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0)
            FROM pcr_opportunity_results WHERE owner=? AND account=?""",(owner,account)).fetchone()
        total=conn.execute("SELECT COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM pcr_opportunity_results").fetchone()[0]
        if n>=MAX_ROWS or size>MAX_RECORD or used+size>MAX_ACCOUNT or total+size>MAX_TOTAL:
            raise store.ResearchError("Opportunity archive quota reached; prior results retained")
        conn.execute("INSERT INTO pcr_opportunity_results VALUES (?,?,?,?,?)",
                     (owner,account,identity,time.time_ns()//1000000,raw))
        return _decode(conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND id=?",args).fetchone())


def index(owner,account):
    """Bounded metadata and compact card results; full evidence via detail read."""
    with store.connection() as conn:
        _schema(conn)
        rows=conn.execute("""SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=?
             ORDER BY created_ms DESC,id DESC LIMIT 51""",(owner,account)).fetchall()
        output=[]
        for row in rows[:50]:
            item=_decode(row)
            reply=item.pop("reply")
            result={k:v for k,v in reply["result"].items() if k!="decision"}
            output.append({**item,"result":result,"request":reply["request"],
                           "later_snapshot_ids":reply["later_snapshot_ids"]})
        return {"account_id":account,"rows":output,"truncated":len(rows)>50,
                "coverage":"saved_historical_results_only","qualified_count":0,
                "connected_strategies":["Intraday"],"market_wide":False}


def get(owner,account,identity):
    with store.connection() as conn:
        _schema(conn)
        row=conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND id=?",
                         (owner,account,identity)).fetchone()
        if row is None:
            raise store.ResearchError("Opportunity result unavailable to this account")
        return {"account_id":account,**_decode(row)}
