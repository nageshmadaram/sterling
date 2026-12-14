"""Durable account-scoped batches from the passive Kite ingress tap.

Called off the shared reader. Separate logical stream payload quota; physical
SQLite/WAL headroom and recovery are not established by these limits.
"""
import hashlib
import json
import re
import time
from app.services import research_workspace as store
from app.engines.apex.capture import Frame

MAX_BATCH_BYTES=2*1024*1024
MAX_ACCOUNT_BYTES=16*1024*1024
MAX_TOTAL_BYTES=64*1024*1024
MAX_BATCHES=1024


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_stream_batches (
        owner TEXT NOT NULL, account TEXT NOT NULL, capture_id TEXT NOT NULL,
        first_seq INTEGER NOT NULL, last_seq INTEGER NOT NULL,
        digest TEXT NOT NULL, payload TEXT NOT NULL, persisted_ms INTEGER NOT NULL,
        PRIMARY KEY(owner,account,capture_id,first_seq))""")
    conn.execute("""CREATE INDEX IF NOT EXISTS pcr_stream_scope
        ON pcr_stream_batches(owner,account,capture_id,last_seq)""")


def persist(owner,account,capture_id,frames,*,guard=None):
    if (not all(isinstance(x,str) and 0<len(x)<=128 for x in (owner,account))
            or not isinstance(capture_id,str) or not re.fullmatch(r"[a-f0-9]{32}",capture_id)
            or not isinstance(frames,tuple) or not 1<=len(frames)<=2048):
        raise store.ResearchError("Invalid passive stream batch")
    rows=[]
    for f in frames:
        if not isinstance(f,Frame):
            raise store.ResearchError("Internal capture frames required")
        snap=f.snapshot
        if (type(f.sequence) is not int or f.sequence<=0 or type(f.received_unix_ms) is not int
                or not 0<f.received_unix_ms<4102444800000 or type(snap.received_ms) is not int
                or snap.received_ms<0 or type(snap.epoch) is not int or snap.epoch<=0
                or not isinstance(snap.tick,dict) or type(snap.tick.get("instrument_token")) is not int
                or snap.tick["instrument_token"]<=0):
            raise store.ResearchError("Malformed passive stream provenance")
        if rows and (f.sequence<=rows[-1]["sequence"] or snap.received_ms<rows[-1]["callback_monotonic_ms"]
                     or snap.epoch<rows[-1]["epoch"]):
            raise store.ResearchError("Regressing capture sequence or monotonic clock")
        # Keep decoded provider fields only, including partial packets. Do not
        # invent source timestamps, OI event timestamps or missing depth.
        tick={k:snap.tick[k] for k in ("instrument_token","mode","tradable","exchange_timestamp",
            "last_price","last_trade_time","last_traded_quantity","average_traded_price",
            "volume_traded","oi","oi_day_high","oi_day_low","depth","ohlc")
            if k in snap.tick}
        rows.append({"sequence":f.sequence,"epoch":snap.epoch,
                     "callback_monotonic_ms":snap.received_ms,
                     "callback_unix_ms":f.received_unix_ms,"tick":tick})
    try:
        raw=json.dumps(rows,sort_keys=True,separators=(",",":"),allow_nan=False)
    except (TypeError,ValueError) as exc:
        raise store.ResearchError("Nonserializable decoded tick evidence") from exc
    size=len(raw.encode("utf-8"))
    if size>MAX_BATCH_BYTES:
        raise store.ResearchError("Passive stream batch exceeds byte cap")
    store.require_storage_headroom(size)
    digest=hashlib.sha256(raw.encode("utf-8")).hexdigest()
    first,last=rows[0]["sequence"],rows[-1]["sequence"]
    with store.connection() as conn:
        if guard is not None:guard(conn)
        _schema(conn)
        existing=conn.execute("""SELECT last_seq,digest FROM pcr_stream_batches
            WHERE owner=? AND account=? AND capture_id=? AND first_seq=?""",
            (owner,account,capture_id,first)).fetchone()
        if existing:
            if tuple(existing)!=(last,digest):
                raise store.ResearchError("Conflicting passive stream batch identity")
        else:
            previous=conn.execute("""SELECT MAX(last_seq) FROM pcr_stream_batches
                WHERE owner=? AND account=? AND capture_id=?""",(owner,account,capture_id)).fetchone()[0]
            if previous is not None and first<=previous:
                raise store.ResearchError("Overlapping or out-of-order capture batch")
            count,used=conn.execute("""SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0)
                FROM pcr_stream_batches WHERE owner=? AND account=?""",(owner,account)).fetchone()
            total=conn.execute("SELECT COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM pcr_stream_batches").fetchone()[0]
            if count>=MAX_BATCHES or used+size>MAX_ACCOUNT_BYTES or total+size>MAX_TOTAL_BYTES:
                raise store.ResearchError("Passive stream quota reached; existing evidence preserved")
            conn.execute("INSERT INTO pcr_stream_batches VALUES (?,?,?,?,?,?,?,?)",
                (owner,account,capture_id,first,last,digest,raw,int(time.time()*1000)))
    return {"capture_id":capture_id,"first_sequence":first,"last_sequence":last,
            "saved":len(rows),"digest":digest,"deduplicated":bool(existing),
            "origin":"decoded_shared_kite_callback","wire_arrival_verified":False,
            "exchange_sequence_verified":False,"oi_event_time_verified":False}


def read_batch(owner,account,capture_id,first_seq):
    with store.connection() as conn:
        _schema(conn)
        row=conn.execute("""SELECT payload,digest FROM pcr_stream_batches
            WHERE owner=? AND account=? AND capture_id=? AND first_seq=?""",
            (owner,account,capture_id,first_seq)).fetchone()
        if row is None:
            raise store.ResearchError("Passive stream batch unavailable to this account")
        if hashlib.sha256(row[0].encode("utf-8")).hexdigest()!=row[1]:
            raise store.ResearchError("Passive stream archive integrity mismatch")
        return json.loads(row[0])


def read_capture(owner,account,capture_id,*,max_frames=2000):
    """A complete bounded saved slice, never silently truncate an experiment."""
    if type(max_frames) is not int or not 1<=max_frames<=2000:
        raise store.ResearchError("Invalid replay observation bound")
    with store.connection() as conn:
        _schema(conn)
        index=conn.execute("""SELECT first_seq,last_seq,digest,LENGTH(CAST(payload AS BLOB))
            FROM pcr_stream_batches WHERE owner=? AND account=? AND capture_id=?
            ORDER BY first_seq""",(owner,account,capture_id)).fetchall()
        if not index:
            return []
        # The span includes missing sequence numbers; refuse oversized or
        # discontinuous research slices instead of selecting favorable rows.
        if index[0][0]!=1 or index[-1][1]>max_frames or sum(x[3] for x in index)>2*1024*1024:
            raise store.ResearchError("Capture exceeds bounded complete replay or begins after a gap")
        result=[]
        for first,last,digest,_ in index:
            row=conn.execute("""SELECT payload FROM pcr_stream_batches
                WHERE owner=? AND account=? AND capture_id=? AND first_seq=?""",
                (owner,account,capture_id,first)).fetchone()
            if first!=len(result)+1 or hashlib.sha256(row[0].encode("utf-8")).hexdigest()!=digest:
                raise store.ResearchError("Capture sequence gap or integrity mismatch")
            rows=json.loads(row[0])
            if not isinstance(rows,list) or len(rows)!=last-first+1 or any(
                    not isinstance(r,dict) or r.get("sequence")!=first+i for i,r in enumerate(rows)):
                raise store.ResearchError("Capture payload sequence mismatch")
            result.extend(rows)
        return result
