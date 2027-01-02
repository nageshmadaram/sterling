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
MAX_ACCOUNT=64*1024*1024
MAX_TOTAL=256*1024*1024
MAX_ROWS=4096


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
    with store.connection() as conn:
        _schema(conn)
        return _persist(conn,owner,account,payload)


def _persist(conn,owner,account,payload):
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False)
    size=len(raw.encode("utf-8"))
    identity=hashlib.sha256(raw.encode("utf-8")).hexdigest()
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
    from app.services import pcr_hits
    pcr_hits.register(conn,owner,account,identity,payload)
    return _decode(conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND id=?",args).fetchone())


def publish_scalp_batch(owner,account,results,*,guard=None):
    """Internal only. Atomic publication of all enrolled results, including WAIT."""
    if not isinstance(results,list) or not 1<=len(results)<=32:
        raise store.ResearchError("Bounded enrolled scalp results required")
    payloads=[]
    tokens=set()
    capture_id=None
    for reply in results:
        req,r=reply["request"],reply["result"]
        c=req["contract"]
        if (reply["account_id"]!=account or req["account_id"]!=account or c["account"]!=account
                or c["provider"]!="kite" or c["venue"]!="NFO" or c["instrument_kind"]!="stock_option"
                or c["token"] in tokens or c["underlying"]!=reply["underlying"]
                or reply["exchange"]!="NFO" or req["expiry"]!=c["expiry"]
                or r["version"]!="pcr-scalp-archive-outcome-v1" or r["qualified"] is not False
                or r["live_entry_authorized"] is not False or r["actual_net_pnl"] is not None
                or r["status"] not in ("candidate","wait")):
            raise store.ResearchError("Invalid scoped scalp result")
        if capture_id is not None and req["capture_id"]!=capture_id:
            raise store.ResearchError("Mixed scalp capture batch")
        capture_id=req["capture_id"]
        tokens.add(c["token"])
        payloads.append({"strategy":"Scalp","subtype":"stock_stream","instrument_class":"stock",
                         "underlying":c["underlying"],"exchange":"NFO","expiry":c["expiry"],
                         "status":r["status"],"qualified":False,"live":False,"reply":reply})
    with store.connection() as conn:
        if guard is not None:guard(conn)
        _schema(conn)
        return [_persist(conn,owner,account,p) for p in payloads]


CONTEXT_MODES={"continuation":"Intraday","breakout":"Intraday","reversal":"Intraday",
               "btst":"BTST","directional":"Expiry","dual":"Dual","hero_zero":"Expiry"}


def publish_contextual(owner,account,reply):
    """Internal only, called after trusted context adapter evaluation."""
    req,r=reply["request"],reply["result"]
    mode=req["mode"]
    if (mode not in CONTEXT_MODES or reply["account_id"]!=account or req["account_id"]!=account
            or any(req[k]!=reply[k] for k in ("underlying","exchange"))
            or r["version"]!="pcr-contextual-archive-outcome-v1" or r["qualified"] is not False
            or r["live_entry_authorized"] is not False or r["actual_net_pnl"] is not None
            or r["status"] not in ("candidate","wait")):
        raise store.ResearchError("Invalid contextual research publication")
    payload={"strategy":CONTEXT_MODES[mode],"subtype":"context_"+mode,
             "instrument_class":"unknown","underlying":reply["underlying"],
             "exchange":reply["exchange"],"expiry":req["expiry"],"status":r["status"],
             "qualified":False,"live":False,"reply":reply}
    with store.connection() as conn:
        _schema(conn)
        return _persist(conn,owner,account,payload)


def _index_reply(account,rows,truncated):
    return {"account_id":account,"rows":rows,"truncated":truncated,
            "coverage":"saved_historical_results_only","qualified_count":0,
            "connected_strategies":["Intraday","Scalp","BTST","Expiry","Dual"],"market_wide":False}


def _compact(item):
    reply=item.pop("reply")
    result={k:v for k,v in reply["result"].items() if k!="decision"}
    if item["subtype"].startswith("context_"):
        # Display only the selected strike/side from the decision.
        d=reply["result"]["decision"] or {}
        result["selection"]={k:d.get(k) for k in ("strike","side")}
    return {**item,"result":result,"request":reply["request"],
            "later_snapshot_ids":reply["later_snapshot_ids"]}


def index(owner,account):
    with store.connection() as conn:
        _schema(conn)
        rows=conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? ORDER BY created_ms DESC,id DESC LIMIT 51",(owner,account)).fetchall()
        from app.services import pcr_hits
        return _index_reply(account,pcr_hits.attach(conn,owner,account,[_compact(_decode(r)) for r in rows[:50]]),len(rows)>50)


def _history_time(item):
    r=item["result"];req=item["request"]
    if item["subtype"]=="historical_reconstruction":
        t=r.get("evaluated_ms")
        if type(t) is not int or not 0<t<=item["created_ms"]:raise store.ResearchError("Invalid reconstructed decision clock")
        return t,"reconstructed_decision_time"
    decision=r.get("card") or r.get("signal") or {}
    stamps=[decision.get("signal_ms"),decision.get("callback_ms"),r.get("evaluated_ms")]
    receipts=req.get("receipt_evidence",[])
    if len(receipts)>=3 and isinstance(receipts[2],dict):
        stamps.append((receipts[2].get("receipt") or {}).get("ready_ms"))
    for t in stamps:
        if type(t) is int and 0<t<=item["created_ms"]:return t,"signal_observation"
    # Older records lack an explicit decision clock. Label saved time rather
    # than inventing a signal timestamp or discarding preserved evidence.
    return item["created_ms"],"saved_at_only"


def history(owner,account,*,until_ms=None,cursor='',strategy='All',days=7,as_of_ms=None):
    from app.services import pcr_history_window as policy
    try:
        w=policy.window(time.time_ns()//1000000,until_ms=until_ms,as_of_ms=as_of_ms,days=days,cursor=cursor)
    except ValueError as exc:
        raise store.ResearchError(str(exc)) from None
    with store.connection() as conn:
        _schema(conn)
        raw=conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND created_ms<=? LIMIT ?",
                         (owner,account,w.snapshot,MAX_ROWS+1))
        # These are present archive inputs, not completeness/causality proof.
        # Legacy chain rows do not have a guaranteed save clock, so these
        # descriptive counts are deliberately not part of the frozen cursor.
        chain_count=conn.execute("""SELECT COUNT(*) FROM research_snapshots
            WHERE owner=? AND account=? AND kind='chain' AND asof>=? AND asof<? AND asof<=?""",
            (owner,account,w.start,w.end,w.snapshot)).fetchone()[0]
        stream_count=0
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pcr_recording_sessions'").fetchone():
            stream_count=conn.execute("""SELECT COUNT(*) FROM pcr_recording_sessions
                WHERE owner=? AND account=? AND started_ms>=? AND started_ms<? AND started_ms<=?""",
                (owner,account,w.start,w.end,w.snapshot)).fetchone()[0]
        # Count stored receipt metadata separately from raw observations. A
        # valid chronology is a necessary input for replay, not a replay verdict.
        receipt_count=conn.execute("""SELECT COUNT(*) FROM research_snapshots s
            JOIN pcr_capture_receipts r ON r.owner=s.owner AND r.account=s.account AND r.id=s.id
            WHERE s.owner=? AND s.account=? AND s.kind='chain' AND s.asof>=? AND s.asof<? AND s.asof<=?
              AND r.requested_ms>0 AND r.requested_ms<=r.payload_available_ms
              AND r.payload_available_ms<=r.ready_ms AND s.asof<=r.ready_ms
              AND r.ready_ms<=r.persisted_ms AND r.persisted_ms<=?""",
            (owner,account,w.start,w.end,w.snapshot,w.snapshot)).fetchone()[0]
        # Stream payloads, retain only small descriptors; fetch the at-most-50
        # selected full records again in the same transaction. The integrity
        # check still covers every owned record, not merely the visible page.
        rows=[]
        for record in raw:
            if len(rows)>=MAX_ROWS:raise store.ResearchError("Archive exceeds bounded history capacity; no records silently omitted")
            item=_compact(_decode(record));t,basis=_history_time(item)
            rows.append({k:item[k] for k in ("id","created_ms","strategy","status")}|{"history_ms":t,"history_time_basis":basis})
        try:
            descriptors,meta=policy.page(rows,w,strategy)
        except ValueError as exc:
            raise store.ResearchError(str(exc)) from None
        selected=[]
        for d in descriptors:
            record=conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND id=?",
                                (owner,account,d["id"])).fetchone()
            if record is None:raise store.ResearchError("Archive changed during history read")
            item=_compact(_decode(record));t,basis=_history_time(item)
            if (t,basis)!=(d["history_ms"],d["history_time_basis"]):raise store.ResearchError("Archive time changed during history read")
            selected.append({**item,"history_ms":t,"history_time_basis":basis})
        from app.services import pcr_hits
        pcr_hits.attach(conn,owner,account,selected)
    return {**_index_reply(account,selected,meta["next_cursor"] is not None),**meta,
            "stored_chain_captures":chain_count,"stored_stream_sessions":stream_count,
            "stored_chain_receipt_count":receipt_count,
            "recovery_status":"no_chain_or_stream_inputs" if chain_count==0 and stream_count==0 else
                "stored_inputs_require_replay_validation" if receipt_count or stream_count else "chain_receipt_evidence_missing",
            "archive_record_limit":MAX_ROWS}


def get(owner,account,identity):
    with store.connection() as conn:
        _schema(conn)
        row=conn.execute("SELECT * FROM pcr_opportunity_results WHERE owner=? AND account=? AND id=?",
                         (owner,account,identity)).fetchone()
        if row is None:
            raise store.ResearchError("Opportunity result unavailable to this account")
        return {"account_id":account,**_decode(row)}
