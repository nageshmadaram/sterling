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
MAX_BYTES=4*1024*1024
MAX_ROWS=4096
RETENTION_DAYS=90
MIN_FREE=2*1024*1024*1024
MODES=("unified","sectoral")
MAX_AUDIT=3000



def _day(value):
    if date.fromisoformat(value).isoformat()!=value:
        raise ValueError("invalid history session")
    return value


def _verify_card_path(path):
    # The installed card guard verifies the backing image and UUID at service
    # startup. Refuse runtime history writes if its configured mount is lost
    # or the state location resolves outside that filesystem.
    marker=Path.home()/".config/sterling/storage-card.json"
    if not marker.exists() and not marker.is_symlink():
        return
    st=marker.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("unsafe card configuration")
    mount=Path(json.loads(marker.read_text())["mountpoint"])
    if not mount.is_absolute() or not mount.is_mount() or mount.resolve()!=mount:
        raise ValueError("Sterling card unavailable")
    target=path.resolve()
    if not target.is_relative_to(mount):
        raise ValueError("history outside Sterling card")
    parent=target
    while not parent.exists():
        parent=parent.parent
    if parent.stat().st_dev!=mount.stat().st_dev:
        raise ValueError("history on wrong filesystem")


def _directory(scope, *, create=False):
    if not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid history scope")
    root=state_path("data")
    _verify_card_path(root)
    if create:
        root.mkdir(parents=True,exist_ok=True)
    for part in ("stepup-next-observed",scope):
        root=root/part
        if create:
            root.mkdir(mode=0o700,exist_ok=True)
        _verify_card_path(root)
        st=root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe observed history directory")
    return root


def _empty(day,scope):
    return {"schema":SCHEMA,"session_date":day,"scope":scope,"rows":[],
            "capacity_reached":False,"audit":[],"audit_capacity_reached":False,"research_only":True,"live_execution":False,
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
    audit=doc.get("audit",[])
    if not isinstance(audit,list) or len(audit)>MAX_AUDIT or type(doc.get("audit_capacity_reached",False)) is not bool:
        raise ValueError("invalid audit ledger")
    for row in audit:
        _validate_audit(row,day)
    if len({r["key"] for r in audit})!=len(audit):
        raise ValueError("duplicate audit listing")
    return doc


def _validate_row(row,day):
    if "rank" in row:
        rank=row["rank"]
        if type(rank) is not int or not 1<=rank<=MAX_AUDIT or type(row.get("highlighted")) is not bool:
            raise ValueError("invalid observed rank")
        if row["mode"]=="unified" and row["highlighted"]!=(rank<=5):
            raise ValueError("invalid unified highlight")
        if row["mode"]=="sectoral":
            sr=row.get("sector_rank")
            if type(sr) is not int or not 1<=sr<=rank or row["highlighted"]!=(sr<=2):
                raise ValueError("invalid sector highlight")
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
    at=result.get("qualification_observed_at",result["evaluated_at"])
    if datetime.fromisoformat(at).astimezone(IST).hour*60+datetime.fromisoformat(at).astimezone(IST).minute>=900:
        return []
    rows=[]
    for mode in MODES:
        for source in result["unified"].get("qualified_all",result["unified"])[mode]:
            if source.get("data_eligible") is not True or source.get("status")!="WATCH":
                continue
            if source.get("watch_side") not in ("CE","PE"):
                continue
            row={k:source.get(k) for k in ("key","symbol","economic_id","broker_token","sector","watch_side",
                 "ltp","entry","stop","target","reward_risk","received_at","transitions",
                 "trigger_time","market_state","sector_state","qualification_reason")}
            row.update(mode=mode,qualified_at=at,actionable=False,outcome="NOT_TRACKED")
            for field in ("rank","highlighted","sector_rank"):
                if field in source:
                    row[field]=source[field]
            try:
                _validate_row(row,day)
            except (ValueError,TypeError,KeyError):
                continue
            # The login generation is used only in the deduplication digest.
            row["observation_id"]=hashlib.sha256(json.dumps([day,stamp,mode,row["key"],
                row["economic_id"],row["broker_token"],row["transitions"],row["watch_side"]],separators=(",",":")).encode()).hexdigest()
            rows.append(row)
    return rows


def _validate_audit(row,day):
    if not isinstance(row,dict) or not isinstance(row.get("key"),str) or not row["key"].startswith(("NSE:","BSE:")) or len(row["key"])>256:
        raise ValueError("invalid audit identity")
    if not isinstance(row.get("symbol"),str) or not row["symbol"] or len(row["symbol"])>256:
        raise ValueError("invalid audit symbol")
    if row.get("sector") is not None and (not isinstance(row["sector"],str) or len(row["sector"])>256):
        raise ValueError("invalid audit sector")
    for mode in MODES:
        d=row.get(mode)
        if not isinstance(d,dict) or d.get("state") not in ("WAIT","NOT_QUALIFIED","UNAVAILABLE","QUALIFIED") or d.get("stage") not in (None,0,1,2,3,4,5,6):
            raise ValueError("invalid gate evidence")
        if not isinstance(d.get("reason"),str) or len(d["reason"])>512:
            raise ValueError("invalid audit reason")
        at=datetime.fromisoformat(d["observed_at"])
        if at.tzinfo is None or at.astimezone(IST).date().isoformat()!=day:
            raise ValueError("invalid audit clock")
        for field in ("rank","provisional_rank"):
            v=d.get(field)
            if v is not None and (type(v) is not int or not 1<=v<=MAX_AUDIT):
                raise ValueError("invalid audit rank")
        if d["state"]=="QUALIFIED":
            if d["stage"] not in (5,6) or d.get("rank") is None:
                raise ValueError("qualified audit lacks rank")
        elif d.get("rank") is not None:
            raise ValueError("unqualified audit has qualified rank")
        if d.get("direction") not in (None,"BUY","SELL"):
            raise ValueError("invalid audit direction")
        rr=d.get("reward_risk")
        if rr is not None and (type(rr) not in (int,float) or not isfinite(rr)):
            raise ValueError("invalid audit reward/risk")


def audit_rows(result):
    """Best observed gate progress, not a fabricated final session verdict."""
    if result.get("signal_source")!="original" or result.get("live_execution") is not False or not result.get("market_open"):
        return []
    at=result.get("qualification_observed_at",result["evaluated_at"])
    clock=datetime.fromisoformat(at).astimezone(IST)
    if not datetime.strptime("09:15","%H:%M").time()<=clock.time()<datetime.strptime("15:00","%H:%M").time():
        return []
    rows=[]
    for source in result.get("unified",{}).get("audit",[]):
        row={k:source.get(k) for k in ("key","symbol","sector")}
        for mode in MODES:
            row[mode]={**source[mode],"observed_at":at,
                       "rank":source.get(mode+"_rank"),"provisional_rank":source.get("provisional_rank"),
                       "direction":source.get("direction"),"reward_risk":source.get("reward_risk"),
                       "market_state":source.get("market_state"),"sector_state":source.get("sector_state")}
        try:
            _validate_audit(row,result["session_date"])
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
        rows.append(row)
    return rows


def _progress(d):
    stage=d.get("stage")
    return (d["state"]=="QUALIFIED", stage if stage is not None else -1,
            d["state"]!="UNAVAILABLE",
            -(d.get("rank") or d.get("provisional_rank") or MAX_AUDIT+1))


def save(scope,day,rows,*,audit=None):
    _day(day)
    if not rows and not audit:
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
        def size(value):
            return len(json.dumps(value,separators=(",",":"),allow_nan=False).encode())
        doc.setdefault("audit",[])
        doc.setdefault("audit_capacity_reached",False)
        used=size(doc)
        for row in rows:
            if row["observation_id"] in seen:
                continue
            if len(doc["rows"])>=MAX_ROWS:
                changed=changed or not doc["capacity_reached"]
                doc["capacity_reached"]=True
                break
            increment=size(row)+int(bool(doc["rows"]))
            if used+increment>MAX_BYTES-1024:
                doc["capacity_reached"]=True
                changed=True
                break
            doc["rows"].append(row)
            used+=increment
            seen.add(row["observation_id"])
            changed=True
        existing={r["key"]:r for r in doc.get("audit",[])}
        for row in audit or []:
            _validate_audit(row,day)
            previous=existing.get(row["key"])
            if previous is None and len(existing)>=MAX_AUDIT:
                if not doc.get("audit_capacity_reached"):
                    doc["audit_capacity_reached"]=True
                    changed=True
                continue
            candidate=dict(previous or row)
            if previous is not None:
                for mode in MODES:
                    if _progress(row[mode])>_progress(previous[mode]):
                        candidate[mode]=row[mode]
            if previous!=candidate:
                increment=size(candidate)-(size(previous) if previous is not None else 0)
                if previous is None:
                    increment+=int(bool(existing))
                if used+increment>MAX_BYTES-1024:
                    if not doc.get("audit_capacity_reached"):
                        doc["audit_capacity_reached"]=True
                        changed=True
                else:
                    existing[row["key"]]=candidate
                    used+=increment
                    changed=True
        doc["audit"]=list(existing.values())
        if not changed:
            return "CAPACITY_REACHED" if (doc["capacity_reached"] or doc.get("audit_capacity_reached")) else "UNCHANGED"
        _verify_card_path(directory)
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
            _verify_card_path(directory)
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
        return "CAPACITY_REACHED" if (doc["capacity_reached"] or doc.get("audit_capacity_reached")) else "SAVED"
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
    except (ValueError,TypeError):
        return {**empty,"reason":"HISTORY_RETENTION_WINDOW"}
    scope=scope_digest(user.user_id,account_id)
    underlying_error=None
    try:
        doc=await asyncio.to_thread(load,scope,day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        doc=_empty(day,scope)
        underlying_error="OBSERVED_HISTORY_UNAVAILABLE"
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    from app.services import stepup_unified_signal_history as lifecycle
    try:
        manual=await asyncio.to_thread(lifecycle.load,scope_digest(user.user_id,account_id),day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        manual={"events":[],"reason":"ADOPTED_HISTORY_UNAVAILABLE","capacity_reached":False}
    from app.services import stepup_unified_reconstructed_history as reconstructed
    replay=None
    replay_reason=None
    try:
        replay=await asyncio.to_thread(reconstructed.load,scope,day)
    except FileNotFoundError:
        replay_reason="UNIFIED_CAPTURE_RECONSTRUCTION_NOT_RETAINED"
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        replay_reason="UNIFIED_CAPTURE_RECONSTRUCTION_UNAVAILABLE"
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    return {**empty,"reconstructed_history":replay,"reconstruction_reason":replay_reason,"rows":doc["rows"],"capacity_reached":doc["capacity_reached"],
            "audit":doc.get("audit",[]),"audit_capacity_reached":doc.get("audit_capacity_reached",False),
            "adopted_history":manual,
            "reason":underlying_error or (None if doc["rows"] else "NO_RECORDED_QUALIFICATIONS" if doc.get("audit") else "NO_RECORDED_EVIDENCE")}


async def get_range(user,start,end,account_id,offset=0,mode="unified"):
    from app.services import stepup_signals,stepup_unified_signal_history as lifecycle
    from app.services import stepup_unified_reconstructed_history as reconstructed, stepup_minute_history_cache as minute_cache
    import asyncio
    empty={"from_date":start,"to_date":end,"offset":offset,"days":[],"total_days":0,
           "next_offset":None,"mode":mode,"reason":None,"live_execution":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id:
        return {**empty,"reason":reason or "ACCOUNT_CHANGED"}
    try:
        first,last=date.fromisoformat(_day(start)),date.fromisoformat(_day(end))
        today=datetime.now(IST).date()
        if mode not in MODES or not today-timedelta(days=RETENTION_DAYS-1)<=first<=last<=today:
            raise ValueError("invalid range")
        total=(last-first).days+1
        if type(offset) is not int or not 0<=offset<total:
            raise ValueError("invalid range offset")
    except (ValueError,TypeError):
        return {**empty,"reason":"HISTORY_RETENTION_WINDOW"}
    scope=scope_digest(user.user_id,account_id)
    def page():
        days=[]
        for i in range(offset,min(total,offset+7)):
            day=(last-timedelta(days=i)).isoformat()
            count,audit,capacity,why=None,0,False,None
            try:
                doc=load(scope,day)
                audit=len(doc.get("audit",[]))
                if doc["rows"] or audit:
                    count=sum(r["mode"]==mode for r in doc["rows"])
                else:
                    why="NO_RECORDED_EVIDENCE"
                capacity=doc["capacity_reached"] or doc.get("audit_capacity_reached",False)
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                why="OBSERVED_HISTORY_UNAVAILABLE"
            manual_count=None
            if mode=="unified":
                try:
                    manual=lifecycle.load(scope,day)
                    if manual["reason"] is None:
                        manual_count=sum(e["kind"]=="PAPER_OPEN" for e in manual["events"])
                    capacity=capacity or manual["capacity_reached"]
                except (OSError,ValueError,TypeError,KeyError,AttributeError):
                    pass
            replay_count=None
            try:
                replay=reconstructed.load(scope,day)
                replay_count=sum(r["mode"]==mode for r in replay["rows"])
                capacity=capacity or replay["capacity_reached"]
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                pass
            regular_prior=None
            minute_symbols=None
            minute_count=None
            if mode=="unified":
                try:
                    from app.core.exchange_calendar import special_session
                    regular_prior=date.fromisoformat(day)<today and stepup_signals.is_trading_day(date.fromisoformat(day),"NSE") and special_session(date.fromisoformat(day)) is None
                except LookupError:
                    pass
                if regular_prior:
                    try:
                        retained=minute_cache.load(scope,day)
                        if retained is not None:
                            minute_symbols=len(retained['records'])
                            minute_count=sum(map(len,retained['records'].values()))
                    except (OSError,ValueError,TypeError,KeyError,AttributeError):
                        pass
            days.append({"day":day,"qualified_count":count,"audit_count":audit,"adopted_entries":manual_count,
                         "reconstructed_count":replay_count,"prior_trading_session":regular_prior,
                         "minute_proxy_symbols":minute_symbols,"minute_proxy_count":minute_count,
                         "capacity_reached":capacity,"reason":why})
        return days
    days=await asyncio.to_thread(page)
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    return {**empty,"days":days,"total_days":total,"next_offset":offset+7 if offset+7<total else None}


def _legacy_records(scope,day):
    """Read previously emitted original-source signals only, not a Unified replay."""
    root=state_path("data/stepup")
    _verify_card_path(root)
    path=root/(day+"_"+scope+".jsonl")
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return [],"LEGACY_TAPE_NOT_RETAINED",False
    rows={}
    partial=False
    with os.fdopen(fd,"rb") as handle:
        st=os.fstat(handle.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():
            raise ValueError("unsafe retained tape")
        # Explicit bounded inspection, never a full ticker tape in RAM.
        remaining=min(st.st_size,128*1024*1024)
        while remaining:
            raw=handle.readline(min(remaining,256*1024)+1)
            if not raw:
                break
            remaining-=len(raw)
            if remaining<0 or not raw.endswith(b"\n") or len(raw)>256*1024:
                partial=True
                break
            if b'next_signal' not in raw:
                continue
            try:
                obj=json.loads(raw)
                if obj.get("kind")!="next_signal" or obj.get("policy")!="stepup-next-v1":
                    continue
                row=obj["row"]
                ident=row["signal_id"]
                at=datetime.fromisoformat(row["qualified_at"])
                if (not isinstance(ident,str) or not ident.startswith(day+":") or len(ident)>256
                    or at.tzinfo is None or at.astimezone(IST).date().isoformat()!=day
                    or row["watch_side"] not in ("CE","PE") or row["status"]!="HISTORICAL"
                    or row["evidence_kind"]!="TICKER_QUALIFICATION"
                    or not isinstance(row["symbol"],str) or not 0<len(row["symbol"])<=256
                    or any(type(row.get(k)) not in (int,float) or not isfinite(row[k]) or row[k]<=0
                           for k in ("ltp","entry","stop","target"))):
                    continue
                rows[ident]={k:row[k] for k in ("signal_id","symbol","qualified_at","watch_side","ltp","entry","stop","target")}
                if len(rows)>=MAX_ROWS:
                    partial=True
                    break
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
                continue
        partial=partial or handle.tell()<st.st_size
    return sorted(rows.values(),key=lambda r:r["qualified_at"],reverse=True),None if rows else "NO_RETAINED_LEGACY_SIGNAL_RECORDS",partial


async def get_legacy_records(user,day,account_id):
    import asyncio
    from app.services import stepup_signals
    empty={"session_date":day,"rows":[],"reason":None,"partial":False,
           "source":"legacy_original_ticker_qualification","unified_qualified":False,"live_execution":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id:
        return {**empty,"reason":reason or "ACCOUNT_CHANGED"}
    try:
        d=date.fromisoformat(_day(day))
        now=datetime.now(IST).date()
        if not now-timedelta(days=RETENTION_DAYS-1)<=d<now:
            return {**empty,"reason":"COMPLETED_PRIOR_DATE_REQUIRED"}
        rows,why,partial=await asyncio.to_thread(_legacy_records,scope_digest(user.user_id,account_id),day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {**empty,"reason":"LEGACY_TAPE_UNAVAILABLE"}
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    return {**empty,"rows":rows,"reason":why,"partial":partial}
