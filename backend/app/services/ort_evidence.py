"""Private, content-addressed ORT replay evidence; never an order ledger.

Only closed OHLC used by the reference engine is retained. No account
credentials, holdings, positions, or user identifiers are serialized.
Capture occurs when the authenticated ORT scanner runs, not continuously.
"""
import gzip
import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from app.engines.ort_reference import IST, VERSION

MIN_FREE_BYTES = 1024**3
MAX_PAYLOAD_BYTES = 16*1024**2


def archive_root():
    configured=os.environ.get("STERLING_ORT_ARCHIVE_DIR")
    return Path(configured).expanduser() if configured else Path(__file__).resolve().parents[3]/"data"/"ort-evidence"


def _series(rows, day):
    return {"candles":[[datetime(day.year,day.month,day.day,m//60,m%60,tzinfo=IST).isoformat(),
                         b.open,b.high,b.low,b.close]
                        for m,b in sorted(rows.items())]}


def capture_payload(*,market,day,cutoff,spot_token,contracts,spot,histories,
                    gift_token=None,gift=None,prior=None,previous_spot=None,
                    previous_histories=None,previous_gift=None,coverage=()):
    """Snapshot the actual scanner input, including omitted-contract coverage."""
    payload={
        "schema":"ORT_CAPTURE_1","engine_version":VERSION,
        "market":market,"session_date":day.isoformat(),"cutoff_minute":cutoff,
        "spot_token":spot_token,"gift_token":gift_token,
        "data_provenance":"Kite authenticated historical five-minute OHLC; closed bars as normalized by scanner",
        "contract_master_provenance":"Kite instrument master observed during this session scan; nearest-expiry subset",
        "contracts":[asdict(c) for c in sorted(contracts,key=lambda c:c.token)],
        "spot":_series(spot,day),
        "histories":{str(t):_series(b,day) for t,b in sorted(histories.items())},
        "gift":_series(gift,day) if gift else None,
        "capture_coverage":sorted(set(coverage)),
        "expected_cases":[],"annotated_cases":[],
    }
    if prior:
        payload["previous_session"]={
            "session_date":prior.isoformat(),
            "data_provenance":"Kite historical OHLC retrieved during current session; current contract identities",
            "spot":_series(previous_spot or {},prior),
            "histories":{str(t):_series(b,prior) for t,b in sorted((previous_histories or {}).items())},
            "gift":_series(previous_gift,prior) if previous_gift else None,
        }
    return payload


def _bytes(payload):
    return json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def save_capture(payload,root=None):
    """Atomically publish a private gzip snapshot without overwriting evidence.

    The digest covers the uncompressed canonical JSON. A duplicate is reused
    only after verifying its contents. Failed capture must not stop scanning.
    """
    raw=_bytes(payload)
    if len(raw)>MAX_PAYLOAD_BYTES:
        raise ValueError("ORT evidence exceeds payload limit")
    digest=hashlib.sha256(raw).hexdigest()
    root=Path(root) if root is not None else archive_root()
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if root.stat().st_mode & 0o077:
        raise PermissionError("ORT evidence directory must be private (0700)")
    target=root/(digest+".json.gz")
    if target.exists():
        load_capture(target)
        return digest
    if shutil.disk_usage(root).free<MIN_FREE_BYTES+len(raw):
        raise OSError("Insufficient free storage for ORT evidence")
    fd,tmp=tempfile.mkstemp(prefix=".ort-",dir=root)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(gzip.compress(raw,mtime=0))
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp,target)
        except FileExistsError:
            load_capture(target)
        dirfd=os.open(root,os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        os.unlink(tmp)
    return digest


def load_capture(path):
    """Verify digest and size before replay; never trust filename alone."""
    path=Path(path)
    suffix=".json.gz"
    if not path.name.endswith(suffix):
        raise ValueError("Expected content-addressed ORT capture")
    digest=path.name[:-len(suffix)]
    if len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Invalid ORT capture digest")
    with gzip.open(path,"rb") as f:
        raw=f.read(MAX_PAYLOAD_BYTES+1)
    if len(raw)>MAX_PAYLOAD_BYTES or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("ORT capture integrity failure")
    payload=json.loads(raw)
    if payload.get("schema")!="ORT_CAPTURE_1":
        raise ValueError("Unsupported ORT capture schema")
    return payload
