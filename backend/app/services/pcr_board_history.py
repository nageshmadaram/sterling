"""Account-scoped Extended PCR decisions. Never store chains, quotes or broker payloads."""
from datetime import datetime
import sqlite3
import logging
import time

from app.services import db, pcr_market_board as board, research_workspace as store
from app.services.pcr_durable_recorder import _storage
from app.services.pcr_scan_history import positive, stamp, valid_policy

PAGE = 40
ACCOUNT_LIMIT = 150_000
TOTAL_LIMIT = 600_000


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_board_signals (
        id INTEGER PRIMARY KEY, owner TEXT NOT NULL, account TEXT NOT NULL,
        day TEXT NOT NULL, instrument_class TEXT NOT NULL, underlying TEXT NOT NULL,
        exchange TEXT NOT NULL, expiry TEXT NOT NULL, symbol TEXT NOT NULL,
        side TEXT NOT NULL, strike REAL NOT NULL, signal_ms INTEGER NOT NULL,
        entry_reference REAL NOT NULL, max_entry REAL NOT NULL,
        UNIQUE(owner,account,exchange,symbol,signal_ms))""")
    conn.execute("""CREATE INDEX IF NOT EXISTS pcr_board_day ON pcr_board_signals
        (owner,account,day,instrument_class,signal_ms DESC,id DESC)""")


    fields = {r[1] for r in conn.execute("PRAGMA table_info(pcr_board_signals)")}
    for name, kind in (("stop_reference","REAL"), ("target_reference","REAL"),
                       ("hit","TEXT"), ("hit_ms","INTEGER")):
        if name not in fields:
            conn.execute(f"ALTER TABLE pcr_board_signals ADD COLUMN {name} {kind}")


def levels(c):
    plan = c.get("dynamic_levels") or {}
    sl, target = plan.get("stop_reference"), plan.get("target_reference")
    return (sl if positive(sl) and sl < c["entry_reference"] else None,
            target if positive(target) and target > c["entry_reference"] else None)


def observations(basket):
    """Only use actual leg observations collected in the authenticated sweep."""
    marks = {}
    for item in basket.get("items", ()):
        for frame in item.get("frames", ()):
            for series in frame.get("expiries", ()):
                for pair in series["rows"]:
                    for side in ("call_", "put_"):
                        ts, price = pair.get(side+"asof_ms"), pair.get(side+"price")
                        if stamp(ts) and positive(price):
                            key = (frame["exchange"], series["expiry"], pair[side+"symbol"])
                            marks.setdefault(key, []).append((ts, price))
    return marks


def track(conn, owner, account, marks):
    days = {datetime.fromtimestamp(t/1000,store.IST).date().isoformat()
            for samples in marks.values() for t,_ in samples}
    for day in days:
        rows = conn.execute("""SELECT id,exchange,expiry,symbol,signal_ms,stop_reference,target_reference
            FROM pcr_board_signals WHERE owner=? AND account=? AND day=? AND hit IS NULL
            AND (stop_reference IS NOT NULL OR target_reference IS NOT NULL)""",
            (owner, account, day)).fetchall()
        for key, venue, expiry, symbol, start, sl, target in rows:
            for t, price in sorted(marks.get((venue,expiry,symbol), ())):
                if t <= start or datetime.fromtimestamp(t/1000,store.IST).date().isoformat() != day:
                    continue
                hit = "sl" if sl and price <= sl else "target" if target and price >= target else None
                if hit:
                    conn.execute("UPDATE pcr_board_signals SET hit=?,hit_ms=? WHERE id=? AND hit IS NULL",
                                 (hit,t,key))
                    break


def _decision(row):
    c = row["card"]
    if (row["instrument_class"] not in ("index","stock") or row["exchange"] not in ("NFO","BFO")
            or row["mode"] != "continuation" or c["side"] not in ("call","put")
            or any(row[k] != c[k] for k in ("underlying","exchange","expiry","mode"))
            or not all(isinstance(c[k],str) and 0 < len(c[k]) <= 128
                       for k in ("underlying","symbol","expiry"))
            or not all(positive(c[k]) for k in ("strike","entry_reference","max_entry"))
            or c["entry_reference"] > c["max_entry"]
            or not all(stamp(t) for t in (c["quote_ms"],c["signal_ms"],row["evaluated_ms"]))
            or not c["quote_ms"] <= c["signal_ms"] <= row["evaluated_ms"]
            or row["evaluated_ms"] - c["quote_ms"] > 30000):
        raise ValueError("Invalid board signal")
    day = datetime.fromtimestamp(c["signal_ms"]/1000,store.IST).date().isoformat()
    return (day,row["instrument_class"],c["underlying"],c["exchange"],c["expiry"],
            c["symbol"],c["side"],c["strike"],c["signal_ms"],c["entry_reference"],c["max_entry"],*levels(c))


def save(owner, account, grant, guard, rows, marks=None):
    """One bounded retry of the same decisions after a transient storage failure."""
    count = sum(r["state"] == "candidate" for r in rows)
    logger = logging.getLogger(__name__)
    for attempt in (1, 2):
        started = time.monotonic()
        try:
            saved = _save_once(owner, account, grant, guard, rows, marks) if marks else _save_once(owner, account, grant, guard, rows)
        except store.ResearchError as exc:
            transient = isinstance(exc, store.ResearchUnavailable)
            retry = transient and attempt == 1 and time.monotonic() - started < 5
            logger.warning("PCR board history candidates=%d failure=%s retry=%s", count,
                           "storage" if transient else "validation_or_access", retry)
            if not retry:
                raise
            time.sleep(.5)
        else:
            if count:
                logger.info("PCR board history candidates=%d inserted=%d existing=%d attempt=%d",
                            count, saved, count - saved, attempt)
            return saved


def _save_once(owner, account, grant, guard, rows, marks=None):
    policy = grant.get("board_history")
    if not valid_policy(policy) or not callable(guard):
        raise store.ResearchError("Board history permission required")
    try:
        decisions = [_decision(r) for r in rows if r["state"] == "candidate"]
    except (ValueError,TypeError,KeyError) as exc:
        raise store.ResearchError("Board signal could not be verified") from exc
    if not decisions and not marks:
        return 0
    if len(decisions) > 1024:
        raise store.ResearchError("Invalid board history sweep size")
    store.require_storage_headroom(len(decisions)*2048)
    with store.connection(history_write=True) as conn:
        guard(conn)
        if board.permission(owner,account) != grant:
            raise store.ResearchError("Board history authorization changed")
        _storage(conn,policy)
        _schema(conn)
        before = conn.total_changes
        conn.executemany("""INSERT INTO pcr_board_signals
            (owner,account,day,instrument_class,underlying,exchange,expiry,symbol,side,
             strike,signal_ms,entry_reference,max_entry,stop_reference,target_reference) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(owner,account,exchange,symbol,signal_ms) DO NOTHING""",
            ((owner,account,*values) for values in decisions))
        if (conn.execute("SELECT COUNT(*) FROM pcr_board_signals WHERE owner=? AND account=?",
                         (owner,account)).fetchone()[0] > ACCOUNT_LIMIT
                or conn.execute("SELECT COUNT(*) FROM pcr_board_signals").fetchone()[0] > TOTAL_LIMIT):
            raise store.ResearchError("Board history quota exceeded")
        inserted = conn.total_changes-before
        if marks:
            track(conn, owner, account, marks)
        guard(conn)
        return inserted


def read(owner,account,day,*,symbol="",index_page=0,stock_page=0):
    if not db.is_available():
        raise store.ResearchUnavailable("Board history storage unavailable")
    reply = dict(account_id=account,day=day.isoformat(),provider="kite",qualified=False,
                 live_entry_authorized=False)
    try:
        with db.connection() as conn:
            conn.execute("PRAGMA busy_timeout=1500")
            conn.execute("BEGIN")
            exists = conn.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='pcr_board_signals'""").fetchone()
            if exists:
                fields = {r[1] for r in conn.execute("PRAGMA table_info(pcr_board_signals)")}
                extra = ",stop_reference,target_reference,hit,hit_ms" if "hit_ms" in fields else ""
                prior = "SELECT day FROM pcr_board_signals WHERE owner=? AND account=? AND day<?"
                params = (owner,account,reply["day"])
                if symbol.strip():
                    prior += " AND (instr(upper(underlying),?) OR instr(upper(symbol),?))"
                    params += (symbol.strip().upper(),)*2
                previous = conn.execute(prior+" ORDER BY day DESC LIMIT 1",params).fetchone()
                if previous:
                    reply["previous_day"] = previous[0]
            for asset,page in (("index",index_page),("stock",stock_page)):
                part = reply[asset] = dict(total=0,rows=[],page=page)
                if not exists:
                    continue
                clause = " WHERE owner=? AND account=? AND day=? AND instrument_class=?"
                args = (owner,account,reply["day"],asset)
                if symbol.strip():
                    clause += " AND (instr(upper(underlying),?) OR instr(upper(symbol),?))"
                    args += (symbol.strip().upper(),)*2
                part["total"] = conn.execute("SELECT COUNT(*) FROM pcr_board_signals"+clause,args).fetchone()[0]
                part["rows"] = [dict(r) for r in conn.execute("""SELECT id,underlying,exchange,
                    expiry,symbol,side,strike,signal_ms,entry_reference,max_entry""" + extra + " FROM pcr_board_signals"
                    +clause+" ORDER BY signal_ms DESC,id DESC LIMIT ? OFFSET ?",(*args,PAGE,page*PAGE))]
        return {**reply,"page_size":PAGE}
    except sqlite3.Error:
        raise store.ResearchUnavailable("Board history temporarily unavailable") from None
