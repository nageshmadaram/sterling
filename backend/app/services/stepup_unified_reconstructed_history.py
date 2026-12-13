"""Separate, non-actionable archive of original-source Unified capture replay.

No current catalog, minute proxies, quote-to-ticker synthesis or legacy fallback.
A replay never writes into the live observed or adopted signal histories.
"""
import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

from app.services import stepup_next_observed_history as history

SCHEMA="stepup-unified-reconstructed-history-v1"
SOURCE="original_unified_capture_replay"
MAX_BYTES=history.MAX_BYTES
MAX_ROWS=history.MAX_ROWS


def directory(root,scope,*,create=False):
    if not isinstance(scope,str) or not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid replay scope")
    root=Path(root)/"data"
    history._verify_card_path(root)
    if create:
        root.mkdir(parents=True,exist_ok=True)
    for part in ("stepup-unified-reconstructed",scope):
        root=root/part
        if create:
            root.mkdir(mode=0o700,exist_ok=True)
        history._verify_card_path(root)
        st=root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe replay directory")
    return root


def validate(doc,day,scope):
    history._day(day)
    if (not isinstance(doc,dict) or doc.get("schema")!=SCHEMA
            or doc.get("source")!=SOURCE or doc.get("session_date")!=day
            or doc.get("scope")!=scope or doc.get("live_execution") is not False
            or doc.get("actionable") is not False or doc.get("research_only") is not True
            or type(doc.get("capacity_reached")) is not bool
            or not re.fullmatch(r"[0-9a-f]{40}",doc.get("source_commit") or "")
            or any(not re.fullmatch(r"[0-9a-f]{64}",doc.get(k) or "") for k in ("frames_sha256","manifest_sha256"))
            or not isinstance(doc.get("rows"),list) or len(doc["rows"])>MAX_ROWS
            or not isinstance(doc.get("capture_issues"),list)
            or any(not isinstance(v,str) or len(v)>512 for v in doc["capture_issues"])):
        raise ValueError("invalid reconstructed history identity")
    for k in ("candidate_count","ticker_supported","ticker_seeded","frames"):
        if type(doc.get(k)) is not int or doc[k]<0:
            raise ValueError("invalid reconstructed history coverage")
    if not 0<=doc["ticker_seeded"]<=doc["ticker_supported"]<=doc["candidate_count"] or doc["frames"]<=0:
        raise ValueError("inconsistent reconstructed history coverage")
    seen=set()
    for row in doc["rows"]:
        if (not isinstance(row,dict) or row.get("mode") not in history.MODES
                or row.get("watch_side") not in ("CE","PE")
                or row.get("actionable") is not False or row.get("outcome")!="NOT_TRACKED"):
            raise ValueError("invalid reconstructed row")
        ident=row.get("observation_id")
        if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{64}",ident) or ident in seen:
            raise ValueError("duplicate or invalid reconstructed identity")
        seen.add(ident)
        history._validate_row(row,day)
    return doc


def load(scope,day):
    history._day(day)
    root=directory(history.state_path("data").parent,scope)
    fd=os.open(root/(day+".json"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as handle:
        st=os.fstat(handle.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_BYTES:
            raise ValueError("unsafe reconstructed history file")
        raw=handle.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("oversized reconstructed history")
    doc=validate(json.loads(raw),day,scope)
    return {k:v for k,v in doc.items() if k!="scope"}


def publish(root,doc,reserve):
    """Explicit operator-authorized destination, atomic exclusive publication."""
    day,scope=doc["session_date"],doc["scope"]
    validate(doc,day,scope)
    data=(json.dumps(doc,separators=(",",":"),allow_nan=False)+"\n").encode()
    dest=directory(root,scope,create=True)
    if type(reserve) is not int or reserve<history.MIN_FREE:
        raise ValueError("invalid replay publication reserve")
    if len(data)>MAX_BYTES or shutil.disk_usage(dest).free<reserve+len(data):
        raise ValueError("reconstructed history storage reserve")
    target=dest/(day+".json")
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest,prefix=".replay-",delete=False) as handle:
            temp=Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        history._verify_card_path(dest)
        os.link(temp,target)
        dfd=os.open(dest,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return target
