"""Durable isolated APEX campaign ownership, using the canonical SQLite store.

No broker operations occur here. Claim and projection transitions are CAS
transactions; a restart may observe an unresolved claim but may not resend it.
"""
import json
from dataclasses import asdict, fields
from decimal import Decimal
from hashlib import sha256
from app.services import db
from app.engines.apex.execution_lifecycle import Campaign

PREFIX = "apex_execution:"
TERMINAL = {"CLOSED", "NO_FILL"}
IDENTITY = ("uid","account_id","signal_id","generation_id","symbol","exchange",
            "product","quantity","limit_price","initial_stop","tick","target",
            "cost_points","trail_distance","entry_deadline_ms","exit_deadline_ms")


def _prefix(uid, account_id):
    if not all(isinstance(x,str) and x.strip() and x==x.strip() for x in (uid,account_id)):
        raise ValueError("owner and account required")
    digest=sha256(json.dumps([uid,account_id],separators=(",",":")).encode()).hexdigest()
    return PREFIX+digest+":"


def key(uid,account_id,signal_id):
    if not isinstance(signal_id,str) or len(signal_id)!=64 or any(c not in "0123456789abcdef" for c in signal_id):
        raise ValueError("durable signal identity required")
    return _prefix(uid,account_id)+signal_id


def _encode(c):
    return json.dumps({k:str(v) if isinstance(v,Decimal) else v
                       for k,v in asdict(c).items()},sort_keys=True,allow_nan=False)


def _decode(raw,storage_key):
    row=json.loads(raw)
    if not isinstance(row,dict) or set(row)!={f.name for f in fields(Campaign)}:
        raise RuntimeError("APEX campaign schema unreadable")
    c=Campaign(**row)
    if key(c.uid,c.account_id,c.signal_id)!=storage_key:
        raise RuntimeError("APEX campaign ownership mismatch")
    return c


def _ready():
    if not db.is_available():
        raise RuntimeError("APEX execution store unavailable")


def _begin(conn):
    conn.execute("PRAGMA synchronous=FULL")
    if conn.execute("PRAGMA synchronous").fetchone()[0]!=2:
        raise RuntimeError("APEX execution requires FULL durability")
    conn.execute("BEGIN IMMEDIATE")


def load(uid,account_id,signal_id):
    _ready()
    k=key(uid,account_id,signal_id)
    raw=db.get_config_strict(k)
    return _decode(raw,k) if raw else None


def list_owned(uid,account_id):
    _ready()
    prefix=_prefix(uid,account_id)
    with db.connection() as conn:
        rows=conn.execute("SELECT key,value FROM system_config WHERE key GLOB ? ORDER BY key",
                          (prefix+"*",)).fetchall()
        return [_decode(r["value"],r["key"]) for r in rows]


def create(c):
    """Conservative candidate: at most one nonterminal campaign per owner/account."""
    _ready()
    if not isinstance(c,Campaign) or c.state!="PREPARED" or c.revision!=0:
        raise ValueError("new prepared campaign required")
    k=key(c.uid,c.account_id,c.signal_id)
    with db.connection() as conn:
        _begin(conn)
        rows=conn.execute("SELECT key,value FROM system_config WHERE key GLOB ?",
                          (_prefix(c.uid,c.account_id)+"*",)).fetchall()
        for r in rows:
            prior=_decode(r["value"],r["key"])
            if r["key"]==k:
                if any(getattr(prior,f)!=getattr(c,f) for f in IDENTITY):
                    raise ValueError("signal identity already owns a different plan")
                return prior
            if prior.state not in TERMINAL:
                raise RuntimeError("existing unresolved APEX campaign")
        conn.execute("INSERT INTO system_config(key,value) VALUES (?,?)",(k,_encode(c)))
    return c


def change(uid,account_id,signal_id,expected_revision,transition):
    _ready()
    k=key(uid,account_id,signal_id)
    with db.connection() as conn:
        _begin(conn)
        row=conn.execute("SELECT value FROM system_config WHERE key=?",(k,)).fetchone()
        if not row:
            raise ValueError("campaign not found")
        old=_decode(row["value"],k)
        if type(expected_revision) is not int or old.revision!=expected_revision:
            raise ValueError("campaign revision changed")
        new=transition(old)
        if not isinstance(new,Campaign):
            raise TypeError("campaign transition must return Campaign")
        if new==old:
            return old
        if new.revision!=old.revision+1 or any(getattr(new,f)!=getattr(old,f) for f in IDENTITY):
            raise ValueError("campaign revision or immutable identity conflict")
        conn.execute("UPDATE system_config SET value=? WHERE key=?",(_encode(new),k))
    return new


def all_campaigns(uid=None):
    _ready()
    with db.connection() as conn:
        rows=conn.execute("SELECT key,value FROM system_config WHERE key GLOB ? ORDER BY key",
                          (PREFIX+"*",)).fetchall()
    campaigns=[_decode(r["value"],r["key"]) for r in rows]
    return [c for c in campaigns if uid is None or c.uid==uid]


def known_uids():
    return sorted({c.uid for c in all_campaigns()})


def open_positions(uid):
    """Common safety/exposure projection; a claim with unknown fill is not flat."""
    from types import SimpleNamespace
    return [SimpleNamespace(
        position_id=c.signal_id,uid=c.uid,account_id=c.account_id,
        symbol=c.symbol,exchange=c.exchange,product=c.product,vehicle="option",
        qty=c.remaining,quantity=c.remaining,status="OPEN" if c.remaining and c.state=="MANAGING" else c.state,
        campaign_state=c.state,stop_mode="broker",stop=c.protected_stop,
        protection_pending=not c.protected or not c.entry_settled or c.state!="MANAGING",
        protection_order_id=c.protection_id,protection_qty=c.protection_qty,
        order_id=c.entry_order_id,exit_order_id=c.exit_order_id,
        entry_claim=c.entry_claim,gtt_id=0)
        for c in all_campaigns(uid)
        if c.state not in TERMINAL|{"PREPARED"}]
