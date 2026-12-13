"""Private, bounded, non-actionable cache of completed legacy minute replays.

No broker credentials, active positions, or execution state are stored here.
A complete session is reused across requests and backend restarts. A partial
session can be extended, but already-covered instruments are never replaced.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from hashlib import sha256
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.core.state_paths import state_path
from app.engines.stepup import STEPUP_UNIVERSE_42
from app.services import stepup_next
from app.services.stepup_next_observed_history import _verify_card_path

IST=ZoneInfo("Asia/Kolkata")
SCHEMA="stepup-legacy-minute-cache-v1"
MAX_BYTES=4*1024*1024
MAX_ROWS=375
MIN_FREE=2*1024**3
RETENTION_DAYS=90
# Automatically distinguish changes to the deterministic replay/ladder logic
# from unrelated release changes. No network access and no storage writes.
_POLICY_FILES=(Path(stepup_next.__file__),
               Path(__file__).resolve().parents[1]/"engines/stepup/engine.py")
POLICY=sha256(b"".join(p.read_bytes() for p in _POLICY_FILES)).hexdigest()


def _name(day):
    if date.fromisoformat(day).isoformat()!=day:
        raise ValueError("invalid minute cache date")
    return day+".json"


def _root(scope, *, create=False):
    if not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid minute cache scope")
    # Unlike older generic state paths, this new cache never falls back
    # to root when the configured encrypted card is absent.
    marker=Path.home()/".config/sterling/storage-card.json"
    if not marker.exists():
        raise OSError("minute cache requires configured storage card")
    root=state_path("data")
    _verify_card_path(root)
    # Require the provisioned data directory; do not create it implicitly.
    if not root.is_dir():
        raise OSError("state data directory unavailable")
    for part in ("stepup-legacy-minute",scope):
        root=root/part
        _verify_card_path(root)
        if create:
            root.mkdir(mode=0o700,exist_ok=True)
        _verify_card_path(root)
        st=root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe minute cache directory")
    return root


def _validate(doc,scope,day):
    if (not isinstance(doc,dict) or doc.get("schema")!=SCHEMA
            or doc.get("scope")!=scope or doc.get("session_date")!=day
            or doc.get("policy")!=POLICY or doc.get("live_execution") is not False
            or doc.get("research_only") is not True):
        raise ValueError("minute cache identity mismatch")
    records=doc.get("records")
    if not isinstance(records,dict) or set(records)-set(STEPUP_UNIVERSE_42):
        raise ValueError("invalid minute cache coverage")
    seen=set()
    for sym,rows in records.items():
        if not isinstance(rows,list) or len(rows)>MAX_ROWS:
            raise ValueError("invalid minute cache records")
        for row in rows:
            if (not isinstance(row,dict) or row.get("symbol")!=sym
                    or row.get("status")!="HISTORICAL" or row.get("data_eligible") is not False
                    or row.get("replayed") is not True or row.get("evidence_kind")!="MINUTE_CLOSE_PROXY"
                    or row.get("watch_side") not in ("CE","PE")
                    or row.get("outcome") not in ("STOP_CLOSE_PROXY","TARGET_CLOSE_PROXY","SESSION_END_CLOSE_PROXY")):
                raise ValueError("invalid non-actionable minute record")
            ident=row.get("signal_id")
            if (not isinstance(ident,str) or not ident.startswith(day+":"+sym+":minute:")
                    or ident in seen or len(ident)>256):
                raise ValueError("invalid minute signal identity")
            seen.add(ident)
            when=datetime.fromisoformat(row["qualified_at"])
            if when.tzinfo is None or when.astimezone(IST).date().isoformat()!=day:
                raise ValueError("invalid minute signal time")
            for k in ("ltp","entry","stop","target","reward_risk"):
                v=row.get(k)
                if type(v) not in (int,float) or not math.isfinite(v) or v<=0:
                    raise ValueError("invalid minute price")
    return records


def _read(dfd,scope,day):
    try:
        fd=os.open(_name(day),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_BYTES:
            raise ValueError("unsafe minute cache file")
        data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("oversized minute cache")
    doc=json.loads(data)
    # A policy upgrade deliberately invalidates only this derived cache.
    if isinstance(doc,dict) and doc.get("schema")==SCHEMA and doc.get("scope")==scope and doc.get("session_date")==day and doc.get("policy")!=POLICY:
        return None
    return _validate(doc,scope,day)


def _open(scope,create=False):
    path=_root(scope,create=create)
    _verify_card_path(path)
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        _verify_card_path(path)
        st=os.fstat(fd)
        current=path.stat()
        if (st.st_dev,st.st_ino)!=(current.st_dev,current.st_ino):
            raise OSError("minute cache directory changed")
        return fd
    except BaseException:
        os.close(fd)
        raise


def load(scope,day):
    _name(day)
    try:
        fd=_open(scope)
    except FileNotFoundError:
        return None
    try:
        return _read(fd,scope,day)
    finally:
        os.close(fd)


def save(scope,day,records):
    name=_name(day)
    today=datetime.now(IST).date()
    if not today-timedelta(days=RETENTION_DAYS)<=date.fromisoformat(day)<today:
        raise ValueError("only completed prior sessions may be cached")
    fd=_open(scope,create=True)
    temp=".tmp-"+uuid4().hex
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        prior=_read(fd,scope,day) or {}
        merged={**records,**prior}
        doc={"schema":SCHEMA,"scope":scope,"session_date":day,"policy":POLICY,
             "research_only":True,"live_execution":False,"records":merged}
        _validate(doc,scope,day)
        if prior==merged:
            return merged
        raw=json.dumps(doc,allow_nan=False,separators=(",",":")).encode()
        if len(raw)>MAX_BYTES or os.fstatvfs(fd).f_bavail*os.fstatvfs(fd).f_frsize<MIN_FREE+len(raw):
            raise OSError("minute cache capacity unavailable")
        # Prune only this derived cache, not original evidence or other state.
        cutoff=(today-timedelta(days=RETENTION_DAYS)).isoformat()
        for entry in os.listdir(fd):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json",entry) and entry[:10]<cutoff:
                st=os.stat(entry,dir_fd=fd,follow_symlinks=False)
                if stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid():
                    os.unlink(entry,dir_fd=fd)
        out=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(out,"wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,name,src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
        return merged
    finally:
        try:
            os.unlink(temp,dir_fd=fd)
        except FileNotFoundError:
            pass
        os.close(fd)
