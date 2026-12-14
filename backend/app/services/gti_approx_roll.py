"""Point-in-time near-expiry NIFTY futures volume evidence.

The roll convention is nearest listed expiry including expiry day, then next
session's nearest listing. This is NOT a claim of TradingView NIFTY1! parity.
Missing days cannot be reconstructed using today's master.
"""
import asyncio
from contextlib import closing
from datetime import date,datetime,time,timedelta
from hashlib import sha256
import json
from math import isfinite
from app.engines.gti_approx import IST
from app.services import gti_approx_research as research, gti_approx_archive as archive

BASIS="observed_nearest_expiry_per_session"
LIMIT=128*1024

def front(rows,day):
    found=[]
    for r in rows:
        if r.get("exchange")!="NFO" or r.get("segment")!="NFO-FUT" or r.get("name")!="NIFTY":
            continue
        expiry=date.fromisoformat(r["expiry"])
        token=r.get("instrument_token")
        symbol=r.get("tradingsymbol")
        if r.get("instrument_type")!="FUT" or type(token) is not int or token<=0 or not isinstance(symbol,str) or not symbol.startswith("NIFTY") or not symbol.endswith("FUT"):
            raise ValueError("invalid NIFTY futures identity")
        if expiry>=day:
            found.append(dict(symbol="NFO:"+symbol,token=token,expiry=str(expiry)))
    found.sort(key=lambda x:x["expiry"])
    if not found or len({r["expiry"] for r in found})!=len(found) or len({r["token"] for r in found})!=len(found) or len({r["symbol"] for r in found})!=len(found):
        raise ValueError("missing or ambiguous futures master")
    return found[0]

def _db():
    c=research._database()
    try:
        c.execute("CREATE TABLE IF NOT EXISTS gti_roll (scope TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(scope,day,kind))")
        return c
    except BaseException:
        c.close()
        raise

def put(key,day,kind,doc):
    archive.require_space()
    encoded=json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False)
    if len(encoded.encode())>LIMIT:
        raise ValueError("roll evidence too large")
    with closing(_db()) as conn,conn:
        conn.execute("INSERT OR IGNORE INTO gti_roll VALUES (?,?,?,?,?)",(key,str(day),kind,encoded,sha256(encoded.encode()).hexdigest()))
        conn.execute("DELETE FROM gti_roll WHERE scope=? AND day<?",(key,str(day-timedelta(days=90))))
    return get(key,day,kind)

def get(key,day,kind):
    with closing(_db()) as conn:
        row=conn.execute("SELECT payload,digest FROM gti_roll WHERE scope=? AND day=? AND kind=?",(key,str(day),kind)).fetchone()
    if row is None:
        return None
    p,d=row
    if len(p.encode())>LIMIT or sha256(p.encode()).hexdigest()!=d:
        raise ValueError("roll evidence checksum mismatch")
    return json.loads(p)

def parse(payload,expected,*,volume):
    result={}
    for r in payload["candles"]:
        if not isinstance(r,list) or len(r)<6:
            raise ValueError("malformed roll candle")
        t=datetime.fromisoformat(r[0])
        if t.utcoffset() is None:
            raise ValueError("missing roll candle timezone")
        t=t.astimezone(IST)
        if t not in expected or t in result:
            raise ValueError("unexpected or duplicate roll candle")
        vals=r[1:6]
        if not all(type(v) in (int,float) and isfinite(v) for v in vals):
            raise ValueError("invalid roll OHLCV")
        o,h,l,c,v=vals
        if not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
            raise ValueError("invalid roll OHLCV")
        result[t]=vals
    if set(result)!=expected or (volume and sum(r[4] for r in result.values())<=0):
        raise ValueError("incomplete roll evidence")
    return result

def slots(day,interval):
    start=datetime.combine(day,time(9,15),IST)
    return {start+timedelta(minutes=i) for i in range(0,375,interval)}

async def fetch_day(client,contract,spot,expected,interval):
    if spot<=0 or spot==contract["token"]:
        raise ValueError("invalid index token")
    args=(f"{interval}minute",min(expected).strftime("%Y-%m-%d %H:%M:%S"),max(expected).strftime("%Y-%m-%d %H:%M:%S"))
    sp=parse(await client.get_historical(spot,*args),expected,volume=False)
    fu=parse(await client.get_historical(contract["token"],*args),expected,volume=True)
    return [[t.isoformat(),*sp[t][:4],fu[t][4]] for t in sorted(expected)]

def bind(key,rows,now):
    if now.utcoffset() is None or not time(8,55)<=now.astimezone(IST).time()<time(9,15):
        raise ValueError("front contract requires premarket observation")
    now=now.astimezone(IST)
    return put(key,now.date(),"binding",dict(captured_at=now.isoformat(),contract=front(rows,now.date())))

async def capture_day(key,client,rows,day,interval):
    now=datetime.now(IST)
    if now.date()!=day or now.time()<time(15,31):
        raise ValueError("full session capture requires same-day close")
    binding=await asyncio.to_thread(get,key,day,"binding")
    if binding is None or front(rows,day)!=binding["contract"]:
        raise ValueError("observed front contract unavailable or changed")
    spot=await client.resolve_token("NIFTY 50","NSE")
    data=await fetch_day(client,binding["contract"],spot,slots(day,interval),interval)
    return dict(binding=binding,rows=data)

async def assemble(key,client,expected,interval,rows,now):
    """All warmup days must have immutable full-day evidence, or return None."""
    days=sorted({t.date() for t in expected})
    output=[]
    lineage=[]
    for day in days:
        wanted={t for t in expected if t.date()==day}
        binding=await asyncio.to_thread(get,key,day,"binding")
        if binding is None:
            return None
        if day==now.date():
            if front(rows,day)!=binding["contract"]:
                raise ValueError("current front differs from premarket binding")
            data=await fetch_day(client,binding["contract"],await client.resolve_token("NIFTY 50","NSE"),wanted,interval)
        else:
            doc=await asyncio.to_thread(get,key,day,str(interval))
            if doc is None:
                return None
            if doc["binding"]!=binding:
                raise ValueError("roll archive binding mismatch")
            raw=doc["rows"]
            full={datetime.fromisoformat(r[0]) for r in raw}
            if len(raw)!=len(full) or full!=slots(day,interval):
                raise ValueError("incomplete archived roll day")
            data=[r for r in raw if datetime.fromisoformat(r[0]) in wanted]
        if {datetime.fromisoformat(r[0]) for r in data}!=wanted or len(data)!=len(wanted):
            raise ValueError("roll coverage mismatch")
        output.extend(data)
        lineage.append(dict(day=str(day),**binding["contract"]))
    return output,lineage
