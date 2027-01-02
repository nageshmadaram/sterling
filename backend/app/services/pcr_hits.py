"""Account-scoped first observed research exits. Never persist ticks or mutate decisions."""
import asyncio
from datetime import datetime, time
import math

from app.services import research_workspace as store
from app.services.exchanges.kite.client import _research_quote_source_ms


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def scalp_levels(signal):
    evidence = signal.get("evidence") or {}
    entry = evidence.get("entry_reference")
    bid, ask, prior = signal.get("bid"), signal.get("ask"), evidence.get("prior_bid")
    if not all(map(positive, (bid, ask, prior, entry))) or ask < bid:
        return None
    risk = max(ask-bid, abs(bid-prior))
    if 0 < risk < entry:
        return dict(entry_reference=entry, stop_reference=entry-risk, target_reference=entry+2*risk)


def scalp_exit(rows, token, signal, limit, allowed):
    levels = scalp_levels(signal)
    if not levels:
        return None
    start = signal["callback_ms"]
    for row in rows:
        tick = row["tick"]
        if tick.get("instrument_token") != token or tick.get("mode") != "full":
            continue
        sec, price = tick.get("exchange_timestamp"), tick.get("last_price")
        if type(sec) is not int or not positive(price) or tick.get("tradable") is not True:
            continue
        t = sec*1000
        if not (start < t <= row["callback_unix_ms"] <= start+limit
                and row["callback_unix_ms"]-t <= 3000 and allowed(t,"NFO")):
            continue
        hit = crossing(levels["stop_reference"], levels["target_reference"], price)
        if hit:
            return dict(hit=hit, hit_ms=t)


def crossing(stop, target, price):
    return "sl" if price <= stop else "target" if price >= target else None


def register(conn, owner, account, identity, payload):
    if payload["status"] != "candidate" or payload["subtype"] != "automatic_observation":
        return
    card = payload["reply"]["result"].get("card") or {}
    levels = card.get("dynamic_levels") or {}
    stop, target = levels.get("stop_reference"), levels.get("target_reference")
    if not positive(stop) or not positive(target) or not stop < card["entry_reference"] < target:
        return
    start = card["signal_ms"]
    day = datetime.fromtimestamp(start/1000,store.IST).date()
    mode = payload["strategy"]
    if mode == "BTST":
        from app.services.pcr_foreground_btst import next_session
        try:
            following = datetime.fromisoformat(next_session(day.isoformat(),card["exchange"])).date()
        except (LookupError, ValueError):
            return
        if (following-day).days != 1:
            return
        day = following
        start = int(datetime.combine(day,time(9,15),store.IST).timestamp()*1000)-1
    cutoff = time(9,45) if mode=="BTST" else time(15,25) if mode in ("Expiry","Dual") else time(15,30)
    end = int(datetime.combine(day,cutoff,store.IST).timestamp()*1000)
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_signal_exits (
        owner TEXT, account TEXT, id TEXT, mode TEXT, venue TEXT, symbol TEXT,
        start_ms INTEGER, end_ms INTEGER, stop REAL, target REAL, hit TEXT, hit_ms INTEGER,
        PRIMARY KEY(owner,account,id),
        FOREIGN KEY(owner,account,id) REFERENCES pcr_opportunity_results(owner,account,id) ON DELETE CASCADE)""")
    conn.execute("""INSERT OR IGNORE INTO pcr_signal_exits
        (owner,account,id,mode,venue,symbol,start_ms,end_ms,stop,target)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (owner,account,identity,mode,card["exchange"],card["symbol"],start,end,stop,target))


def exists(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pcr_signal_exits'").fetchone()


def attach(conn, owner, account, items):
    if not items or not exists(conn):
        return items
    by_id = {row["id"]:row for row in items}
    for key,hit,t in conn.execute("""SELECT id,hit,hit_ms FROM pcr_signal_exits
            WHERE owner=? AND account=? AND hit IS NOT NULL""",(owner,account)):
        if key in by_id:
            by_id[key].update(hit=hit,hit_ms=t)
    return items


def pending(owner, account, now):
    from app.services import db
    with db.connection() as conn:
        if not exists(conn):
            return []
        return [dict(r) for r in conn.execute("""SELECT * FROM pcr_signal_exits
            WHERE owner=? AND account=? AND hit IS NULL AND start_ms<? AND end_ms>?
            ORDER BY end_ms,id""",(owner,account,now,now))]


def detect(row, quotes, now):
    symbols = row["symbol"].split(" + ")
    if len(set(symbols)) != len(symbols) or len(symbols) != (2 if row["mode"]=="Dual" else 1):
        return
    times, prices = [], []
    for symbol in symbols:
        q = quotes.get(row["venue"]+":"+symbol) or {}
        t = _research_quote_source_ms(q.get("timestamp"),now)
        if not t or not row["start_ms"] < t <= now < row["end_ms"] or not positive(q.get("last_price")):
            return
        times.append(t)
        prices.append(q["last_price"])
    if max(times)-min(times) > 1000:
        return
    hit = crossing(row["stop"],row["target"],sum(prices))
    if hit:
        return hit,max(times),row["owner"],row["account"],row["id"]


def commit(hits, guard):
    with store.connection() as conn:
        guard(conn)
        conn.executemany("""UPDATE pcr_signal_exits SET hit=?,hit_ms=?
             WHERE owner=? AND account=? AND id=? AND hit IS NULL""",hits)
        guard(conn)


async def observe(reader, owner, account, venues, guard):
    from app.services import pcr_mode_rotation as modes
    if (reader.scope.owner,reader.scope.account) != (owner,account):
        raise store.ResearchError("Exit sampling scope mismatch")
    now = modes.automatic.now_ms
    enabled = set(modes.enrollment(owner,account)) | {"Intraday"}
    rows = [r for r in await asyncio.to_thread(pending,owner,account,now())
            if r["venue"] in venues and r["mode"] in enabled]
    if not rows:
        return
    keys = list(dict.fromkeys(r["venue"]+":"+s for r in rows for s in r["symbol"].split(" + ")))
    quotes = {}
    for i in range(0,len(keys),100):
        if i:
            await asyncio.sleep(1.05)
        quotes.update((await reader.quote(tuple(keys[i:i+100]))).require_scope(reader.scope))
    instant = now()
    hits = [hit for r in rows if (hit:=detect(r,quotes,instant))]
    if hits:
        await asyncio.to_thread(commit,hits,guard)
    # The following board acquisition starts another quote batch on this account.
    await asyncio.sleep(1.05)
    return len(hits)
