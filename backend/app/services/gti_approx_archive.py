"""Immutable, account-scoped session evidence before option expiry.

Archive the exact index replay and complete premium minute windows together.
Do not reconstruct expired token history or re-run an old index proxy using
a different currently-listed future. Archive only the first successful capture.
"""
from app.services import scanner_reads
from contextlib import closing
from datetime import date, datetime, time, timedelta
from dataclasses import asdict
from hashlib import sha256
import json
from math import isfinite
import shutil
from app.engines.gti_approx import IST
from app.engines.gti_approx_options import select_itm, replay_premium
from app.services import gti_approx_research as research
from app.core.state_paths import state_path

MAX_BYTES=512*1024
MIN_FREE=512*1024*1024
SCHEMA="gti-session-evidence-v1"

def require_space():
    root=state_path("data")
    while not root.exists():
        root=root.parent
    if shutil.disk_usage(root).free<MIN_FREE:
        raise ValueError("GTI storage reserve exhausted")

def _conn():
    conn=research._database()
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS session_evidence (scope TEXT NOT NULL, day TEXT NOT NULL, interval INTEGER NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(scope,day,interval))")
        return conn
    except BaseException:
        conn.close()
        raise

def save(key,doc):
    require_space()
    day=doc["base"]["session"]["date"]
    interval=doc["interval"]
    encoded=json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False)
    if len(encoded.encode())>MAX_BYTES:
        raise ValueError("GTI archive exceeds size limit")
    digest=sha256(encoded.encode()).hexdigest()
    with closing(_conn()) as conn, conn:
        conn.execute("INSERT OR IGNORE INTO session_evidence VALUES (?,?,?,?,?)",(key,day,interval,encoded,digest))
        conn.execute("DELETE FROM session_evidence WHERE scope=? AND day<?",(key,str(date.fromisoformat(day)-timedelta(days=90))))
    return load(key,date.fromisoformat(day),interval)

def load(key,day,interval):
    with closing(_conn()) as conn:
        row=conn.execute("SELECT payload,digest FROM session_evidence WHERE scope=? AND day=? AND interval=?",(key,str(day),interval)).fetchone()
    if row is None:
        return None
    encoded,digest=row
    if len(encoded.encode())>MAX_BYTES or sha256(encoded.encode()).hexdigest()!=digest:
        raise ValueError("GTI archive checksum mismatch")
    doc=json.loads(encoded)
    if (doc.get("schema")!=SCHEMA or doc.get("interval")!=interval
            or doc["base"]["session"]["date"]!=str(day)
            or doc["base"]["research_only"] is not True or doc["base"]["live_execution"] is not False):
        raise ValueError("GTI archive identity mismatch")
    return doc

def _windows(base,snapshot,interval):
    captured,contracts,digest=snapshot
    cutoff=datetime.fromisoformat(base["as_of"])
    if cutoff.astimezone(IST).time()<time(15,21) or len(base["session"]["signals"])>2:
        raise ValueError("GTI session entry/exit window not complete")
    for s in base["session"]["signals"]:
        if s["status"]!="CLOSED":
            raise ValueError("GTI index position unresolved")
        start=datetime.fromisoformat(s["signal_at"])
        end=datetime.fromisoformat(s["exit_bar"])+timedelta(minutes=interval)
        if end+timedelta(minutes=1)>cutoff or start.date()!=end.date() or not start<end:
            raise ValueError("GTI premium window incomplete")
        c=select_itm(contracts,captured_at=captured,signal_at=start,spot=s["entry"],
                     side=s["side"],underlying="NIFTY",snapshot_complete=True)
        yield s,c,start,end,cutoff

def _complete_bars(payload,start,end,cutoff):
    bars=research.minute_bars(payload,start,end,cutoff)
    expected={start+timedelta(minutes=i) for i in range(int((end-start).total_seconds()/60)+1)}
    if len(bars)!=len(expected) or {b.time for b in bars}!=expected:
        raise ValueError("GTI archive missing or duplicate premium minutes")
    for b in bars:
        if not all(type(v) in (int,float) and isfinite(v) and v>0 for v in (b.open,b.high,b.low,b.close)) or not b.low<=min(b.open,b.close)<=max(b.open,b.close)<=b.high:
            raise ValueError("invalid GTI archive premium OHLC")
    return bars

async def collect(client,base,snapshot,current_contracts,interval):
    if snapshot is None:
        raise ValueError("GTI catalog missing")
    if date.fromisoformat(base["session"]["date"])!=datetime.now(IST).date():
        raise ValueError("GTI archive capture is same-day only")
    current={c.symbol:c for c in current_contracts}
    windows=[]
    for s,c,start,end,cutoff in _windows(base,snapshot,interval):
        if current.get(c.symbol)!=c:
            raise ValueError("GTI contract no longer identifiable")
        payload=await scanner_reads.history(client, c.token,"minute",start.strftime("%Y-%m-%d %H:%M:%S"),end.strftime("%Y-%m-%d %H:%M:%S"))
        _complete_bars(payload,start,end,cutoff)
        windows.append(dict(signal_at=s["signal_at"],zone=s["zone"],contract_symbol=c.symbol,payload=payload))
    return dict(schema=SCHEMA,interval=interval,base=base,catalog_sha256=snapshot[2],
                captured_at=datetime.now(IST).isoformat(),windows=windows)

def evaluate(doc,snapshot,fees,slippage):
    if snapshot is None or doc["catalog_sha256"]!=snapshot[2]:
        raise ValueError("GTI archive catalog mismatch")
    windows=list(_windows(doc["base"],snapshot,doc["interval"]))
    if len(windows)!=len(doc["windows"]):
        raise ValueError("GTI archive window count mismatch")
    rows=[]
    for (s,c,start,end,cutoff),w in zip(windows,doc["windows"]):
        if (s["signal_at"],s["zone"],c.symbol)!=(w["signal_at"],w["zone"],w["contract_symbol"]):
            raise ValueError("GTI archive signal identity mismatch")
        bars=_complete_bars(w["payload"],start,end,cutoff)
        row=dict(signal_at=s["signal_at"],zone=s["zone"],
                 contract={**asdict(c),"expiry":str(c.expiry)},
                 catalog_captured_at=snapshot[0].isoformat(),catalog_sha256=snapshot[2],
                 status="UNAVAILABLE",result=None)
        try:
            row["result"]=replay_premium(c,bars,signal_at=start,index_exit_confirmed_at=end,
                 as_of=cutoff,slippage_points=slippage,total_round_trip_fees=fees)
            row["status"]="MODELED"
        except ValueError as exc:
            row["reason"]=str(exc)
        rows.append(row)
    modeled=[r["result"] for r in rows if r["status"]=="MODELED"]
    return dict(rows=rows,modeled_count=len(modeled),unavailable_count=len(rows)-len(modeled),
                complete_net_pnl=sum(r["net_pnl"] for r in modeled) if len(modeled)==len(rows) else None,
                modeled_subset_net_pnl=sum(r["net_pnl"] for r in modeled) if modeled else None,
                research_only=True,live_execution=False,executable_fill_verified=False,
                source="immutable_same_session_archive",archive_captured_at=doc["captured_at"])
