"""Durable research-only signal journal. No broker or publication authority."""
from contextlib import closing
from dataclasses import dataclass, asdict
from datetime import datetime
from hashlib import sha256
import json
import sqlite3
from pathlib import Path
from . import _aware, _positive


def _id(*parts):
    return sha256(json.dumps(parts,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def scope_key(owner: str, account: str) -> str:
    if not all(isinstance(x,str) and x.strip() for x in (owner,account)):
        raise ValueError("scope required")
    return _id("vector",owner,account)


def _text(x):
    return isinstance(x,str) and bool(x.strip()) and len(x)<=256


def _ms(x):
    return type(x) is int and x>0


@dataclass(frozen=True)
class Entry:
    episode: str
    underlying: str
    asset: str
    setup: str
    horizon: str
    side: str
    token: int
    contract: str
    strike: float
    expiry: str
    timestamp_ms: int
    entry_deadline_ms: int
    entry_ask: float
    entry_bid: float
    underlying_at_signal: float
    underlying_stop: float
    units: int
    revision: str
    lot_size: int | None = None
    underlying_token: int | None = None
    last_holding_date: str | None = None
    trigger_level: float | None = None
    source_revision: str | None = None
    source_evidence: dict | None = None

    def validate(self):
        from datetime import date
        from zoneinfo import ZoneInfo
        try:
            expiry=date.fromisoformat(self.expiry)
            if expiry.isoformat()!=self.expiry:
                raise ValueError()
        except (TypeError,ValueError):
            raise ValueError("invalid expiry") from None
        if not (all(_text(x) for x in (self.episode,self.underlying,self.setup,self.contract,self.revision))
                and self.asset in ("STOCK","INDEX") and self.side in ("CE","PE")
                and self.horizon in ("INTRADAY","BURST","SWING","BTST")
                and type(self.token) is int and self.token>0 and type(self.units) is int and self.units>0
                and (self.lot_size is None or (type(self.lot_size) is int and self.lot_size>0 and self.units%self.lot_size==0))
                and (self.underlying_token is None or (type(self.underlying_token) is int and self.underlying_token>0))
                and _ms(self.timestamp_ms) and _ms(self.entry_deadline_ms)
                and self.entry_deadline_ms>self.timestamp_ms
                and all(_positive(x) for x in (self.strike,self.entry_ask,self.entry_bid,
                        self.underlying_at_signal,self.underlying_stop))
                and self.entry_bid<self.entry_ask
                and ((self.side=="CE" and self.underlying_stop<self.underlying_at_signal)
                     or (self.side=="PE" and self.underlying_stop>self.underlying_at_signal))):
            raise ValueError("invalid research entry")
        if self.trigger_level is not None and (not _positive(self.trigger_level)
                or not (self.underlying_stop<self.trigger_level<self.underlying_at_signal
                        if self.side=="CE" else self.underlying_at_signal<self.trigger_level<self.underlying_stop)):
            raise ValueError("invalid frozen trigger")
        if self.source_revision is not None and not _text(self.source_revision):
            raise ValueError("invalid source revision")
        if self.source_evidence is not None and not isinstance(self.source_evidence,dict):
            raise ValueError("invalid source evidence")
        if self.last_holding_date is not None:
            try:
                holding=date.fromisoformat(self.last_holding_date)
                session=datetime.fromtimestamp(self.timestamp_ms/1000,ZoneInfo("Asia/Kolkata")).date()
            except (ValueError,TypeError,OverflowError,OSError):
                raise ValueError("invalid holding date") from None
            if (holding.isoformat()!=self.last_holding_date or not session<=holding<=expiry
                    or (self.asset=="STOCK" and holding>=expiry)
                    or (self.horizon=="INTRADAY" and holding!=session)
                    or (self.horizon!="INTRADAY" and holding<=session)):
                raise ValueError("invalid holding horizon")


@dataclass(frozen=True)
class Progress:
    sequence: int
    timestamp_ms: int
    kind: str  # TRACKING / EXIT / UNCONFIRMED / PROTECTION
    reason: str
    option_bid: float | None = None
    underlying: float | None = None
    management: dict | None = None

    def validate(self):
        if not (type(self.sequence) is int and self.sequence>0 and _ms(self.timestamp_ms)
                and self.kind in ("TRACKING","EXIT","UNCONFIRMED","PROTECTION","PARTIAL")
                and _text(self.reason)
                and (self.option_bid is None or _positive(self.option_bid))
                and (self.underlying is None or _positive(self.underlying))):
            raise ValueError("invalid progress")
        if self.management is not None and not isinstance(self.management,dict):
            raise ValueError("invalid management snapshot")
        if self.kind=="PARTIAL" and (self.management is None or self.option_bid is None):
            raise ValueError("partial requires management snapshot and observed bid")
        if self.kind=="TRACKING" and (self.option_bid is None or self.underlying is None):
            raise ValueError("tracking requires paired observations")


def _json(value):
    return json.dumps(asdict(value),sort_keys=True,separators=(",",":"),allow_nan=False)


class Journal:
    """Server-owned path only. No API for external inserts or order actions."""

    def __init__(self,path: Path):
        self.path=Path(path)

    def _connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=3,isolation_level=None)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    @staticmethod
    def _schema(db):
        db.execute("""CREATE TABLE IF NOT EXISTS vector_entries(
            scope TEXT NOT NULL, signal_id TEXT NOT NULL, episode TEXT NOT NULL,
            timestamp_ms INTEGER NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(scope,signal_id), UNIQUE(scope,episode))""")
        db.execute("""CREATE TABLE IF NOT EXISTS vector_events(
            scope TEXT NOT NULL, signal_id TEXT NOT NULL, sequence INTEGER NOT NULL,
            timestamp_ms INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(scope,signal_id,sequence),
            FOREIGN KEY(scope,signal_id) REFERENCES vector_entries(scope,signal_id))""")
        db.execute("""CREATE INDEX IF NOT EXISTS vector_recent
            ON vector_entries(scope,timestamp_ms DESC,signal_id DESC)""")

    def admit(self,owner: str,account: str,entry: Entry) -> tuple[str,bool]:
        """Atomic episode dedup; conflicting retries rejected, not overwritten."""
        entry.validate()
        scope=scope_key(owner,account)
        sid=_id(scope,entry.episode)
        payload=_json(entry)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._schema(db)
            row=db.execute("SELECT payload FROM vector_entries WHERE scope=? AND signal_id=?",
                           (scope,sid)).fetchone()
            if row:
                if row[0]!=payload:
                    raise ValueError("conflicting episode")
                db.commit()
                return sid,False
            db.execute("INSERT INTO vector_entries VALUES(?,?,?,?,?)",
                       (scope,sid,entry.episode,entry.timestamp_ms,payload))
            db.commit()
        return sid,True

    def append(self,owner: str,account: str,sid: str,event: Progress) -> bool:
        """Only the original scoped signal can advance. EXIT is terminal."""
        event.validate()
        scope=scope_key(owner,account)
        payload=_json(event)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._schema(db)
            entry=db.execute("SELECT timestamp_ms FROM vector_entries WHERE scope=? AND signal_id=?",
                             (scope,sid)).fetchone()
            if not entry:
                raise ValueError("signal unavailable")
            existing=db.execute("SELECT payload FROM vector_events WHERE scope=? AND signal_id=? AND sequence=?",
                                (scope,sid,event.sequence)).fetchone()
            if existing:
                if existing[0]!=payload:
                    raise ValueError("conflicting event")
                db.commit()
                return False
            last=db.execute("""SELECT sequence,timestamp_ms,kind,payload FROM vector_events
                WHERE scope=? AND signal_id=? ORDER BY sequence DESC LIMIT 1""",(scope,sid)).fetchone()
            previous_seq,previous_time,previous_kind,previous_payload=last or (0,entry[0],"ENTRY",None)
            if previous_payload is not None:
                was_managed=json.loads(previous_payload).get("management") is not None
                if was_managed!=(event.management is not None):
                    raise ValueError("cannot mix legacy and managed lifecycle")
            if (event.sequence!=previous_seq+1 or event.timestamp_ms<previous_time
                    or previous_kind=="EXIT"):
                raise ValueError("invalid transition")
            db.execute("INSERT INTO vector_events VALUES(?,?,?,?,?,?)",
                       (scope,sid,event.sequence,event.timestamp_ms,event.kind,payload))
            db.commit()
            return True

    def read_entry(self,owner: str,account: str,sid: str) -> Entry:
        scope=scope_key(owner,account)
        with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",
                                     uri=True,timeout=3)) as db:
            row=db.execute("SELECT payload FROM vector_entries WHERE scope=? AND signal_id=?",
                           (scope,sid)).fetchone()
        if not row:
            raise ValueError("signal unavailable")
        entry=Entry(**json.loads(row[0]))
        entry.validate()
        return entry

    def latest(self,owner: str,account: str,sid: str) -> Progress | None:
        scope=scope_key(owner,account)
        with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",
                                     uri=True,timeout=3)) as db:
            if not db.execute("SELECT 1 FROM vector_entries WHERE scope=? AND signal_id=?",
                              (scope,sid)).fetchone():
                raise ValueError("signal unavailable")
            row=db.execute("""SELECT payload FROM vector_events WHERE scope=? AND signal_id=?
                ORDER BY sequence DESC LIMIT 1""",(scope,sid)).fetchone()
        if not row:
            return None
        p=Progress(**json.loads(row[0]))
        p.validate()
        return p

    def open_entries(self,owner: str,account: str,*,limit: int=100):
        """Never silently omit active references beyond the supervision budget."""
        scope=scope_key(owner,account)
        if type(limit) is not int or not 1<=limit<=512:
            raise ValueError("invalid supervision budget")
        with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",
                                     uri=True,timeout=3)) as db:
            rows=db.execute("""SELECT e.signal_id,e.payload FROM vector_entries e
                WHERE e.scope=? AND NOT EXISTS(
                    SELECT 1 FROM vector_events v WHERE v.scope=e.scope
                    AND v.signal_id=e.signal_id AND v.kind='EXIT')
                ORDER BY e.timestamp_ms,e.signal_id LIMIT ?""",(scope,limit+1)).fetchall()
        if len(rows)>limit:
            raise ValueError("active reference supervision budget exceeded")
        result=[]
        for sid,payload in rows:
            e=Entry(**json.loads(payload))
            e.validate()
            result.append((sid,e))
        return tuple(result)

    def recent(self,owner: str,account: str,*,limit: int=100) -> list[dict]:
        """Read only. Missing journal is distinguishable from recorded emptiness."""
        scope=scope_key(owner,account)
        if type(limit) is not int or not 1<=limit<=100:
            raise ValueError("invalid limit")
        with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",
                                     uri=True,timeout=3)) as db:
            db.execute("BEGIN")
            rows=db.execute("""SELECT e.signal_id,e.payload,
                (SELECT v.payload FROM vector_events v WHERE v.scope=e.scope AND
                 v.signal_id=e.signal_id ORDER BY v.sequence DESC LIMIT 1)
                FROM vector_entries e WHERE e.scope=?
                ORDER BY e.timestamp_ms DESC,e.signal_id DESC LIMIT ?""",(scope,limit)).fetchall()
        return [{"signal_id":sid,"entry":json.loads(entry),
                 "latest":json.loads(last) if last else None,"research_only":True}
                for sid,entry,last in rows]
