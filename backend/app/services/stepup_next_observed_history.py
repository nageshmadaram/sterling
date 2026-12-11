"""Bounded durable history of actually observed original qualification.

This is NOT a tick tape, a paper fill ledger or a restorable active ladder.
History can survive a backend restart; missing intraday observations cannot.
Only the scanner's genuine qualified underlying rows are persisted.
"""
from datetime import date, datetime, timedelta
from math import isfinite
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
from zoneinfo import ZoneInfo

from app.core.state_paths import state_path
from app.services.stepup_tape import scope_digest

IST=ZoneInfo("Asia/Kolkata")
SCHEMA="stepup-next-observed-history-v1"
MAX_BYTES=2*1024*1024
MAX_ROWS=2048
RETENTION_DAYS=7
MIN_FREE=512*1024*1024
MODES=("unified","sectoral")


def _day(value):
    if date.fromisoformat(value).isoformat()!=value:
        raise ValueError("invalid history session")
    return value


def _directory(scope, *, create=False):
    if not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid history scope")
    root=state_path("data")
    if create:
        root.mkdir(parents=True,exist_ok=True)
    for part in ("stepup-next-observed",scope):
        root=root/part
        if create:
            root.mkdir(mode=0o700,exist_ok=True)
        st=root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe observed history directory")
    return root


def _empty(day,scope):
    return {"schema":SCHEMA,"session_date":day,"scope":scope,"rows":[],
            "capacity_reached":False,"research_only":True,"live_execution":False,
            "active_state_restorable":False}


def _read(path,day,scope):
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return _empty(day,scope)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_BYTES:
            raise ValueError("unsafe observed history file")
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("oversized history")
    doc=json.loads(raw)
    if (doc.get("schema")!=SCHEMA or doc.get("session_date")!=day or doc.get("scope")!=scope
            or doc.get("live_execution") is not False or doc.get("research_only") is not True
            or doc.get("active_state_restorable") is not False
            or type(doc.get("capacity_reached")) is not bool
            or not isinstance(doc.get("rows"),list) or len(doc["rows"])>MAX_ROWS):
        raise ValueError("invalid observed history identity")
    seen=set()
    for row in doc["rows"]:
        if not isinstance(row,dict) or row.get("mode") not in MODES or row.get("watch_side") not in ("CE","PE"):
            raise ValueError("invalid history row")
        ident=row.get("observation_id")
        if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{64}",ident) or ident in seen:
            raise ValueError("invalid observation identity")
        seen.add(ident)
        if row.get("actionable") is not False or row.get("outcome")!="NOT_TRACKED":
            raise ValueError("history cannot be actionable")
        _validate_row(row,day)
    return doc


def _validate_row(row,day):
    for field in ("key","symbol","economic_id"):
        if not isinstance(row.get(field),str) or not row[field] or len(row[field])>256:
            raise ValueError("invalid listing identity")
    if not row["key"].startswith(("NSE:","BSE:")):
        raise ValueError("invalid listing venue")
    if type(row.get("broker_token")) is not int or row["broker_token"]<=0:
        raise ValueError("invalid broker token")
    if type(row.get("transitions")) is not int or row["transitions"]<=0:
        raise ValueError("invalid transition")
    for field in ("ltp","entry","stop","target","reward_risk"):
        v=row.get(field)
        if type(v) not in (int,float) or not isfinite(v) or v<=0:
            raise ValueError("invalid observed level")
    sign=1 if row["watch_side"]=="CE" else -1
    if not (sign*(row["ltp"]-row["stop"])>0 and sign*(row["target"]-row["ltp"])>0
            and sign*(row["entry"]-row["stop"])>0 and sign*(row["target"]-row["entry"])>0):
        raise ValueError("invalid observed geometry")
    clocks=[]
    for field in ("received_at","qualified_at"):
        dt=datetime.fromisoformat(row[field])
        if dt.tzinfo is None or dt.astimezone(IST).date().isoformat()!=day:
            raise ValueError("invalid observed clock")
        clocks.append(dt)
    if not 0<=(clocks[1]-clocks[0]).total_seconds()<=10:
        raise ValueError("stale observed history")
    if not (datetime.strptime("09:15","%H:%M").time()<=clocks[1].astimezone(IST).time()<datetime.strptime("15:00","%H:%M").time()):
        raise ValueError("outside qualification window")


def observation_rows(result,stamp):
    """Extract the genuine final original snapshot; never read experimental rows."""
    if (result.get("signal_source")!="original" or result.get("live_execution") is not False
            or result.get("market_open") is not True):
        return []
    coverage=result.get("original_ticker")
    if not isinstance(coverage,dict) or coverage.get("feed_blocked") is not False:
        return []
    day=_day(result["session_date"])
    at=result["evaluated_at"]
    if datetime.fromisoformat(at).astimezone(IST).hour*60+datetime.fromisoformat(at).astimezone(IST).minute>=900:
        return []
    rows=[]
    for mode in MODES:
        for source in result["unified"][mode]:
            if source.get("data_eligible") is not True or source.get("status")!="WATCH":
                continue
            if source.get("watch_side") not in ("CE","PE"):
                continue
            row={k:source.get(k) for k in ("key","symbol","economic_id","broker_token","sector","watch_side",
                 "ltp","entry","stop","target","reward_risk","received_at","transitions",
                 "trigger_time","market_state","sector_state","qualification_reason")}
            row.update(mode=mode,qualified_at=at,actionable=False,outcome="NOT_TRACKED")
            try:
                _validate_row(row,day)
            except (ValueError,TypeError,KeyError):
                continue
            # The login generation is used only in the deduplication digest.
            row["observation_id"]=hashlib.sha256(json.dumps([day,stamp,mode,row["key"],
                row["economic_id"],row["broker_token"],row["transitions"],row["watch_side"]],separators=(",",":")).encode()).hexdigest()
            rows.append(row)
    return rows


def save(scope,day,rows):
    _day(day)
    if not rows:
        return "NO_QUALIFIED_OBSERVATIONS"
    directory=_directory(scope,create=True)
    fd=os.open(directory/".history.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe history lock")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        target=directory/(day+".json")
        doc=_read(target,day,scope)
        seen={r["observation_id"] for r in doc["rows"]}
        changed=False
        for row in rows:
            if row["observation_id"] in seen:
                continue
            if len(doc["rows"])>=MAX_ROWS:
                changed=changed or not doc["capacity_reached"]
                doc["capacity_reached"]=True
                break
            doc["rows"].append(row)
            encoded=json.dumps(doc,separators=(",",":"),allow_nan=False).encode()
            if len(encoded)>MAX_BYTES-1024:
                doc["rows"].pop()
                doc["capacity_reached"]=True
                changed=True
                break
            seen.add(row["observation_id"])
            changed=True
        if not changed:
            return "CAPACITY_REACHED" if doc["capacity_reached"] else "UNCHANGED"
        if shutil.disk_usage(directory).free<MIN_FREE+MAX_BYTES:
            return "HISTORY_STORAGE_RESERVE"
        data=json.dumps(doc,separators=(",",":"),allow_nan=False).encode()
        if len(data)>MAX_BYTES:
            raise ValueError("history exceeds byte cap")
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=directory,prefix=".history-",delete=False) as f:
                temp=Path(f.name)
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp,target)
            dfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        cutoff=date.fromisoformat(day)-timedelta(days=RETENTION_DAYS-1)
        for file in directory.iterdir():
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json",file.name) and file.is_file() and not file.is_symlink():
                try:
                    old=date.fromisoformat(file.stem)
                except ValueError:
                    continue
                if old<cutoff:
                    file.unlink()
        return "CAPACITY_REACHED" if doc["capacity_reached"] else "SAVED"
    finally:
        os.close(fd)


def load(scope,day):
    _day(day)
    try:
        directory=_directory(scope)
    except FileNotFoundError:
        return _empty(day,scope)
    return _read(directory/(day+".json"),day,scope)


async def get_history(user,day,account_id):
    import asyncio
    from app.services import stepup_signals
    empty={"session_date":day,"rows":[],"reason":None,"live_execution":False,
           "research_only":True,"active_state_restorable":False,"capacity_reached":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id:
        return {**empty,"reason":reason or "ACCOUNT_CHANGED"}
    try:
        d=date.fromisoformat(day)
        now=datetime.now(IST).date()
        if d.isoformat()!=day or not now-timedelta(days=RETENTION_DAYS-1)<=d<=now:
            return {**empty,"reason":"HISTORY_RETENTION_WINDOW"}
        doc=await asyncio.to_thread(load,scope_digest(user.user_id,account_id),day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {**empty,"reason":"OBSERVED_HISTORY_UNAVAILABLE"}
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    return {**empty,"rows":doc["rows"],"capacity_reached":doc["capacity_reached"],
            "reason":None if doc["rows"] else "NO_RECORDED_QUALIFICATIONS"}
