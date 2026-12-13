"""Account-scoped GTI contract evidence and broker premium research.

One immutable catalog per session. No simulated quotes, orders, or expired
token reuse. Catalog receipt is evidence of observation, not certification of
the exchange's full universe or executable fills.
"""
from dataclasses import asdict
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from math import isfinite
import sqlite3
from contextlib import closing
from app.core.state_paths import state_path
from app.engines.gti_approx import IST
from app.engines.gti_approx_options import Contract, PremiumBar, select_itm, replay_premium

MAX_ROWS=12000
MAX_BYTES=4*1024*1024

def scope(user, account):
    return sha256(json.dumps([str(user),str(account)],separators=(",",":")).encode()).hexdigest()

def catalog(rows, day):
    """Validate the entire returned NIFTY option subset, with no strike truncation."""
    contracts=[]
    seen=set()
    tokens=set()
    for row in rows:
        if row.get("exchange")!="NFO" or row.get("segment")!="NFO-OPT":
            continue
        if row.get("name")!="NIFTY":
            # An unidentified NIFTY-prefixed option may be part of the universe.
            if not row.get("name") and str(row.get("tradingsymbol","")).startswith("NIFTY"):
                raise ValueError("unidentified NIFTY option in broker master")
            continue
        side=row.get("instrument_type")
        symbol=row.get("tradingsymbol")
        token=row.get("instrument_token")
        lot=row.get("lot_size")
        strike=row.get("strike")
        expiry=date.fromisoformat(row["expiry"])
        if (side not in ("CE","PE") or not isinstance(symbol,str) or not symbol.startswith("NIFTY")
                or not symbol.endswith(side) or type(token) is not int or token<=0
                or type(lot) is not int or lot<=0 or type(strike) not in (int,float)
                or not isfinite(strike) or strike<=0):
            raise ValueError("malformed NIFTY option master")
        if expiry<day:
            continue
        if symbol in seen or token in tokens:
            raise ValueError("ambiguous NIFTY contract identity")
        seen.add(symbol)
        tokens.add(token)
        contracts.append(Contract("NFO:"+symbol,token,"NIFTY",expiry,strike,side,lot))
    if not 0<len(contracts)<=MAX_ROWS or {c.side for c in contracts}!={"CE","PE"}:
        raise ValueError("incomplete NIFTY option master")
    return sorted(contracts,key=lambda c:c.symbol)

def _database():
    path=state_path("data/gti-option-catalog.sqlite3")
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path,timeout=3)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS catalogs (scope TEXT NOT NULL, day TEXT NOT NULL, captured_at TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(scope,day))")
        conn.execute("CREATE TABLE IF NOT EXISTS catalog_selection (scope TEXT NOT NULL, day TEXT NOT NULL, catalog_digest TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(scope,day))")
        return conn
    except BaseException:
        conn.close()
        raise

def save(key, captured_at, contracts, *, selection=None):
    if captured_at.utcoffset() is None:
        raise ValueError("naive capture timestamp")
    captured_at=captured_at.astimezone(IST)
    payload=json.dumps([{**asdict(c),"expiry":c.expiry.isoformat()} for c in contracts],sort_keys=True,separators=(",",":"),allow_nan=False)
    if len(payload.encode())>MAX_BYTES or not 0<len(contracts)<=MAX_ROWS:
        raise ValueError("catalog exceeds bound")
    day=captured_at.date()
    digest=sha256(payload.encode()).hexdigest()
    selection_payload=None
    if selection is not None:
        selection_payload=json.dumps(selection,sort_keys=True,separators=(",",":"),allow_nan=False)
        if len(selection_payload.encode())>MAX_BYTES:
            raise ValueError("catalog selection exceeds bound")
    with closing(_database()) as conn, conn:
        inserted=conn.execute("INSERT OR IGNORE INTO catalogs VALUES (?,?,?,?,?)",(key,str(day),captured_at.isoformat(),payload,digest))
        # Never backfill selection into an existing legacy catalog.
        if inserted.rowcount==1 and selection_payload is not None:
            conn.execute("INSERT INTO catalog_selection VALUES (?,?,?,?,?)",
                         (key,str(day),digest,selection_payload,sha256(selection_payload.encode()).hexdigest()))
        old=str(day-timedelta(days=90))
        conn.execute("DELETE FROM catalogs WHERE scope=? AND day<?",(key,old))
        conn.execute("DELETE FROM catalog_selection WHERE scope=? AND day<?",(key,old))
    return load(key,day)

def load(key, day):
    with closing(_database()) as conn:
        row=conn.execute("SELECT captured_at,payload,digest FROM catalogs WHERE scope=? AND day=?",(key,str(day))).fetchone()
    if row is None:
        return None
    stamp,payload,digest=row
    if len(payload.encode())>MAX_BYTES or sha256(payload.encode()).hexdigest()!=digest:
        raise ValueError("corrupt catalog")
    captured=datetime.fromisoformat(stamp)
    if captured.utcoffset() is None or captured.astimezone(IST).date()!=day:
        raise ValueError("invalid catalog timestamp")
    raw=json.loads(payload)
    if not isinstance(raw,list) or not 0<len(raw)<=MAX_ROWS:
        raise ValueError("invalid stored catalog")
    contracts=[Contract(**{**r,"expiry":date.fromisoformat(r["expiry"])}) for r in raw]
    return captured,contracts,digest

def selection_receipt(key,day,catalog_digest):
    """Return compact immutable selection provenance; never infer legacy evidence."""
    with closing(_database()) as conn:
        row=conn.execute("SELECT catalog_digest,payload,digest FROM catalog_selection WHERE scope=? AND day=?",(key,str(day))).fetchone()
    if row is None:
        return None
    bound,payload,digest=row
    if bound!=catalog_digest or len(payload.encode())>MAX_BYTES or sha256(payload.encode()).hexdigest()!=digest:
        raise ValueError("catalog selection evidence mismatch")
    doc=json.loads(payload)
    if not isinstance(doc,dict):
        raise ValueError("invalid selection evidence")
    return dict(selection_sha256=digest,universe_revision=doc["universe_revision"],
                universe_fingerprint=doc["universe_fingerprint"],reference_key=doc["reference_key"],
                selected_count=len(doc["selected_keys"]),observed_at=doc["observed_at"])


def minute_bars(payload,start,end,cutoff):
    if not isinstance(payload,dict) or not isinstance(payload.get("candles"),list):
        raise ValueError("missing broker premium data")
    bars=[]
    for r in payload["candles"]:
        if not isinstance(r,list) or len(r)<6:
            raise ValueError("malformed premium candle")
        t=datetime.fromisoformat(r[0])
        if t.utcoffset() is None:
            raise ValueError("missing broker candle timezone")
        t=t.astimezone(IST)
        if not start<=t<=end or t+timedelta(minutes=1)>cutoff:
            raise ValueError("unexpected or unconfirmed premium candle")
        bars.append(PremiumBar(t,*r[1:5]))
    return bars

async def evaluate(client, session, snapshot, current_contracts, *, interval, cutoff,
                   fees, slippage):
    """No results for contracts not still identifiable by exact broker metadata."""
    current={c.symbol:c for c in current_contracts}
    results=[]
    for signal in session["signals"]:
        row=dict(signal_at=signal["signal_at"],zone=signal["zone"],status="UNAVAILABLE",result=None)
        try:
            if snapshot is None:
                raise ValueError("no point-in-time catalog")
            captured,contracts,digest=snapshot
            start=datetime.fromisoformat(signal["signal_at"])
            contract=select_itm(contracts,captured_at=captured,signal_at=start,
                                spot=signal["entry"],side=signal["side"],underlying="NIFTY",
                                snapshot_complete=True)
            row["contract"]={**asdict(contract),"expiry":str(contract.expiry)}
            row["catalog_captured_at"]=captured.isoformat()
            row["catalog_sha256"]=digest
            if signal["status"]!="CLOSED":
                raise ValueError("index exit not confirmed")
            end=datetime.fromisoformat(signal["exit_bar"])+timedelta(minutes=interval)
            if current.get(contract.symbol)!=contract or contract.expiry<datetime.now(IST).date():
                raise ValueError("expired or changed contract identity; archived premiums required")
            if end+timedelta(minutes=1)>cutoff:
                raise ValueError("exit premium candle not confirmed")
            payload=await client.get_historical(contract.token,"minute",start.strftime("%Y-%m-%d %H:%M:%S"),end.strftime("%Y-%m-%d %H:%M:%S"))
            bars=minute_bars(payload,start,end,cutoff)
            result=replay_premium(contract,bars,signal_at=start,index_exit_confirmed_at=end,
                                  as_of=cutoff,slippage_points=slippage,total_round_trip_fees=fees)
            row.update(status="MODELED",result=result)
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            row["reason"]=str(exc)
        except Exception:
            row["reason"]="broker premium data unavailable"
        results.append(row)
    modeled=[r["result"] for r in results if r["status"]=="MODELED"]
    return dict(rows=results,modeled_count=len(modeled),unavailable_count=len(results)-len(modeled),
                complete_net_pnl=sum(r["net_pnl"] for r in modeled) if results and len(modeled)==len(results) else None,
                modeled_subset_net_pnl=sum(r["net_pnl"] for r in modeled) if modeled else None,
                research_only=True,live_execution=False,executable_fill_verified=False)
