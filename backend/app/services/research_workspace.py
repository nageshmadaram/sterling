"""Account/owner-scoped research records. Never imports an execution engine.

Only server-read broker observations and validated dated NSE reports enter the archive.
No replay or capture can submit an order or send an external message.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from app.services import db
from app.core.storage_capacity import require_capacity
from app.engines.pcr import recorder
from app.engines.pcr.archive_evidence import quote_evidence, quote_time, quote_ohlc

IST = timezone(timedelta(hours=5, minutes=30))
SYMBOL = re.compile(r"[A-Z0-9 .&_/-]{1,50}")
FIELDS = {"spot", "pcr", "call_oi", "put_oi", "basis", "roll_spread"}
MAX_SNAPSHOTS = 10000
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_ACCOUNT_ARCHIVE_BYTES = 32 * 1024 * 1024


class ResearchError(ValueError):
    pass


class ResearchUnavailable(ResearchError):
    pass


def number(value, *, positive=False, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ResearchError("Missing or nonfinite source number")
    if abs(value) > 9_007_199_254_740_991 or (positive and value <= 0) or (integer and (value < 0 or int(value) != value)):
        raise ResearchError("Source number outside the supported domain")
    return value


def symbol(value):
    if not isinstance(value, str) or not SYMBOL.fullmatch(value):
        raise ResearchError("Use an uppercase research underlying")
    return value


def source_ms(value, now):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= now + 30000 or now - value > 300000:
        raise ResearchError("A current provider timestamp is required; no capture time substitution")
    return value


def timestamp_ms(value):
    if isinstance(value, datetime):
        parsed = value if value.tzinfo else value.replace(tzinfo=IST)
    elif isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:?\d\d)?", value):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ResearchError("Provider quote timestamp is invalid") from None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=IST)
    else:
        raise ResearchError("Provider quote timestamp is missing or ambiguous")
    return int(parsed.timestamp() * 1000)

def quote_ms(value, now):
    return source_ms(timestamp_ms(value), now)


def chain_snapshot(raw, underlying, account, now):
    """Normalize only reported OI/IV; never archive inferred Greeks or IV."""
    if not isinstance(raw, dict) or raw.get("account_id") != account or (type(raw.get("research_adapter_version")) is not int or raw.get("research_adapter_version") != 1) or raw.get("option_exchange") not in ("NFO", "BFO"):
        raise ResearchError("Chain account or adapter provenance was not confirmed")
    asof = source_ms(raw.get("oldest_quote_timestamp_ms"), now)
    spot = number(raw.get("spot"), positive=True)
    raw_chain = raw.get("chain")
    if not isinstance(raw_chain, dict) or not 1 <= len(raw_chain) <= 12:
        raise ResearchError("No bounded expiry observations are available")
    expiries = []
    for expiry, rows in sorted(raw_chain.items()):
        try:
            expiry_day = date.fromisoformat(expiry)
        except (ValueError, TypeError):
            raise ResearchError("Invalid expiry identity") from None
        if expiry_day < datetime.fromtimestamp(asof / 1000, IST).date() or not isinstance(rows, list) or not 1 <= len(rows) <= 1000:
            raise ResearchError("Expired, empty or excessive chain slice")
        normalized = []
        strikes = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ResearchError("Malformed strike observation")
            strike = number(row.get("strike"), positive=True)
            if strike in strikes:
                raise ResearchError("Duplicate strike observation")
            strikes.add(strike)
            item = {"strike": strike}
            for side in ("call", "put"):
                leg = row.get(side)
                if not isinstance(leg, dict):
                    raise ResearchError("Missing OI leg; partial totals are not zero-filled")
                item[side + "_oi"] = number(leg.get("oi"), integer=True)
                iv = leg.get("iv")
                if isinstance(iv, bool):
                    raise ResearchError("Boolean IV is not a source observation")
                item[side + "_iv"] = number(iv, positive=True) if iv not in (None, 0) else None
                if item[side + "_iv"] is not None and item[side + "_iv"] > 500:
                    raise ResearchError("Reported annual IV exceeds the supported percentage domain")
                name = leg.get("symbol")
                meta = raw.get("contract_metadata", {}).get(raw["option_exchange"] + ":" + str(name), {})
                verified = (isinstance(name, str) and re.fullmatch(r"[A-Z0-9&._-]{1,100}", name) and str(meta.get("expiry", ""))[:10] == expiry and meta.get("instrument_type") == ("CE" if side == "call" else "PE") and meta.get("segment") == raw["option_exchange"] + "-OPT" and meta.get("strike") == strike)
                units = meta.get("lot_size") if verified else None
                token = meta.get("instrument_token") if verified else None
                item[side + "_symbol"] = name if verified else None
                item[side + "_units"] = int(units) if isinstance(units, (int, float)) and not isinstance(units, bool) and 0 < units <= 1000000 and int(units) == units else None
                item[side + "_token"] = int(token) if isinstance(token, (int, str)) and str(token).isdigit() and 0 < int(token) < 2**53 else None
                price, volume = leg.get("ltp"), leg.get("volume")
                item[side + "_price"] = number(price, positive=True) if isinstance(price, (int, float)) and not isinstance(price, bool) and math.isfinite(price) and price > 0 else None
                item[side + "_volume"] = number(volume, integer=True) if isinstance(volume, (int, float)) and not isinstance(volume, bool) and math.isfinite(volume) and volume >= 0 and int(volume) == volume else None
                item[side + "_asof_ms"] = source_ms(leg["quote_timestamp_ms"], now) if leg.get("quote_timestamp_ms") is not None else None
                for field, value in quote_evidence(leg, now, verified).items():
                    item[side + "_" + field] = value
            normalized.append(item)
        normalized.sort(key=lambda row: row["strike"])
        call_oi = number(sum(row["call_oi"] for row in normalized), integer=True)
        put_oi = number(sum(row["put_oi"] for row in normalized), integer=True)
        expiries.append({"expiry": expiry, "rows": normalized, "call_oi": call_oi, "put_oi": put_oi,
                         "pcr": put_oi / call_oi if call_oi else None})
    spot_time = quote_time(raw.get("spot_quote_timestamp_ms"), now) if raw.get("spot_price_origin") == "full_quote" else None
    return {"kind": "chain", "underlying": symbol(underlying), "exchange": raw["option_exchange"],
            "provider": "kite", "quote_evidence_version": 1, "spot_asof_ms": spot_time,
            "spot_ohlc": quote_ohlc(raw.get("spot_ohlc")) if spot_time is not None else None,
            "source": "authenticated_broker_research_chain", "asof_ms": asof, "spot": spot,
            "coverage": "returned_strikes_only", "oi_unit": "provider_unspecified", "expiries": expiries}


def curve_contracts(master, underlying, exchange, now):
    if not isinstance(master, dict) or master.get("exchange") != exchange or master.get("source") != "authenticated_broker_instrument_master" or master.get("listing_scope") != "all_rows_in_returned_broker_master":
        raise ResearchError("Futures master enumeration was not confirmed")
    rows = master.get("instruments")
    if not isinstance(rows, list) or type(master.get("count")) is not int or master.get("count") != len(rows) or type(master.get("master_rows")) is not int or master["master_rows"] < max(1, len(rows)):
        raise ResearchError("Futures master counts were not confirmed")
    today = datetime.fromtimestamp(now / 1000, IST).date()
    matches = []
    # Resolve only explicit master names; no inference from a requested ticker.
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name", "")).strip().upper()
        if not name:
            match = re.fullmatch(r"([A-Z0-9.&_-]+)(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)FUT", str(row.get("tradingsymbol", "")))
            months = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
            try:
                day = date.fromisoformat(str(row.get("expiry", ""))[:10])
            except ValueError:
                day = None
            if match and day and match[2] == str(day.year)[-2:] and match[3] == months[day.month-1]:
                name = match[1]
        if name != underlying:
            continue
        try:
            expiry = date.fromisoformat(str(row.get("expiry", ""))[:10])
        except ValueError:
            raise ResearchError("Invalid futures master expiry") from None
        contract = row.get("tradingsymbol", "")
        if row.get("exchange") != exchange or row.get("segment") != exchange + "-FUT" or row.get("instrument_type") != "FUT" or not re.fullmatch(r"[A-Z0-9&._-]{1,100}", contract):
            raise ResearchError("Futures contract identity was not confirmed")
        if expiry >= today:
            matches.append({"contract": contract, "expiry": expiry.isoformat(), "token": row.get("instrument_token")})
    if not matches or len(matches) > 12 or len({r["contract"] for r in matches}) != len(matches) or len({r["expiry"] for r in matches}) != len(matches):
        raise ResearchError("Request an underlying with one to twelve distinct listed futures expiries")
    return sorted(matches, key=lambda row: row["expiry"])


def curve_snapshot(contracts, quotes, spot_key, underlying, exchange, now):
    if not isinstance(quotes, dict):
        raise ResearchError("Provider futures quotes are unavailable")
    spot = None
    if isinstance(quotes.get(spot_key), dict):
        q = quotes[spot_key]
        try:
            spot = {"price": number(q.get("last_price"), positive=True), "asof_ms": quote_ms(q.get("timestamp"), now)}
        except ResearchError:
            pass  # Calendar spreads can be admitted without a valid spot observation.
    rows = []
    for contract in contracts:
        q = quotes.get(exchange + ":" + contract["contract"])
        if not isinstance(q, dict):
            raise ResearchError("A selected futures quote is unavailable; no partial curve is substituted")
        asof = quote_ms(q.get("timestamp"), now)
        price = number(q.get("last_price"), positive=True)
        oi = number(q.get("oi"), integer=True)
        days = (date.fromisoformat(contract["expiry"]) - datetime.fromtimestamp(asof / 1000, IST).date()).days
        compatible = spot is not None and abs(asof - spot["asof_ms"]) <= 30000
        basis = price - spot["price"] if compatible else None
        rows.append({"contract": contract["contract"], "expiry": contract["expiry"], "price": price, "oi": oi,
                     "asof_ms": asof, "calendar_days": days, "basis": basis,
                     "basis_pct": basis / spot["price"] * 100 if compatible else None,
                     "annualized_basis_pct": basis / spot["price"] * 100 * 365 / days if compatible and days > 0 else None})
    if max(r["asof_ms"] for r in rows) - min(r["asof_ms"] for r in rows) > 30000:
        raise ResearchError("Futures timestamps differ by more than thirty seconds")
    spreads = [{"near": a["contract"], "far": b["contract"], "near_expiry": a["expiry"], "far_expiry": b["expiry"],
                "roll_spread": b["price"] - a["price"], "roll_pct": (b["price"] / a["price"] - 1) * 100}
               for a, b in zip(rows, rows[1:])]
    return {"kind": "curve", "underlying": symbol(underlying), "exchange": exchange,
            "source": "authenticated_broker_master_and_quotes", "asof_ms": min(r["asof_ms"] for r in rows),
            "spot": spot, "contracts": rows, "spreads": spreads,
            "coverage": "listed_futures_for_selected_underlying"}


@contextmanager
def connection(*, history_write=False, read_only=False):
    if not db.is_available():
        raise ResearchUnavailable("Research storage unavailable; no save was performed")
    try:
        with db.connection() as conn:
            # Completed board decisions are written from a worker after quote
            # evaluation. Keep interactive requests on their short budget.
            conn.execute("PRAGMA busy_timeout=60000" if history_write else "PRAGMA busy_timeout=1500")
            conn.execute("CREATE TABLE IF NOT EXISTS research_snapshots (owner TEXT, account TEXT, id TEXT, kind TEXT, symbol TEXT, exchange TEXT, asof INTEGER, payload TEXT, PRIMARY KEY(owner,account,id))")
            if "exchange" not in {row[1] for row in conn.execute("PRAGMA table_info(research_snapshots)")}:
                conn.execute("ALTER TABLE research_snapshots ADD COLUMN exchange TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS research_snapshot_scope ON research_snapshots(owner,account,symbol,asof)")
            recorder.prepare(conn)
            # Schema changes precede the explicit write lock; all subsequent mutations are atomic.
            conn.commit()
            from app.services import sqlite_writer
            if read_only:
                conn.execute("PRAGMA query_only=ON")
                conn.execute("BEGIN")
            else:
                sqlite_writer.begin(conn, "research")
            yield conn
    except sqlite3.Error:
        raise ResearchUnavailable("Research storage unavailable; no save was performed") from None


def _archive_usage(conn, owner, account):
    count, account_bytes = conn.execute(
        "SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM research_snapshots WHERE owner=? AND account=?",
        (owner,account),
    ).fetchone()
    total_bytes = conn.execute(
        "SELECT COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM research_snapshots"
    ).fetchone()[0]
    return count, account_bytes, total_bytes


def require_storage_headroom(payload_bytes):
    """Physical SQLite/WAL admission in addition to account payload quotas."""
    if type(payload_bytes) is not int or payload_bytes < 0:
        raise ResearchError("Invalid research allocation estimate")
    path = db._DB_PATH
    if str(path) == ":memory:" or str(path).startswith("file::memory:"):
        return
    if not path:
        raise ResearchUnavailable("Research database location unavailable")
    try:
        require_capacity(((Path(path).parent, 4 * payload_bytes + 8 * 1024**2),))
    except (OSError, RuntimeError, ValueError):
        raise ResearchUnavailable("Research physical storage headroom unavailable; prior evidence retained") from None


def _require_capacity(conn, owner, account, payload_bytes=0):
    count, account_bytes, total_bytes = _archive_usage(conn,owner,account)
    if count >= MAX_SNAPSHOTS:
        raise ResearchError("Research archive quota reached; export and manage stored history before capturing more")
    if (total_bytes + payload_bytes > MAX_ARCHIVE_BYTES
            or account_bytes + payload_bytes > MAX_ACCOUNT_ARCHIVE_BYTES
            or (not payload_bytes and (total_bytes >= MAX_ARCHIVE_BYTES
                                       or account_bytes >= MAX_ACCOUNT_ARCHIVE_BYTES))):
        raise ResearchError("Research archive size limit reached; no existing observations were removed")


def begin_record(owner, account, board_worker=False):
    with connection(history_write=board_worker) as conn:
        _require_capacity(conn,owner,account)
        return recorder.reserve(conn,owner,account,int(time.time()*1000))


def cancel_record(owner, account, token, board_worker=False):
    with connection(history_write=board_worker) as conn:
        recorder.release(conn,owner,account,token)


def recording_status(owner, account):
    with connection(read_only=True) as conn:
        count, used, total = _archive_usage(conn,owner,account)
        return {**recorder.status(conn,owner,account,int(time.time()*1000)),
                "account_id":account,"snapshot_count":count,
                "account_payload_bytes":used,"account_payload_limit":MAX_ACCOUNT_ARCHIVE_BYTES,
                "account_record_limit":MAX_SNAPSHOTS,
                "archive_capacity_available":count < MAX_SNAPSHOTS and used < MAX_ACCOUNT_ARCHIVE_BYTES and total < MAX_ARCHIVE_BYTES,
                "payload_bytes_only":True}


def capture_receipt(owner, account, identity):
    with connection(read_only=True) as conn:
        if not conn.execute("SELECT 1 FROM research_snapshots WHERE owner=? AND account=? AND id=?",
                            (owner,account,identity)).fetchone():
            raise ResearchError("Observation is unavailable to this research account")
        return recorder.get_receipt(conn,owner,account,identity)


def archive(owner, account, snapshot, *, guard=None, receipt=None, lease=None, on_saved=None):
    raw = json.dumps(snapshot, sort_keys=True, allow_nan=False, separators=(",", ":"))
    payload_bytes = len(raw.encode("utf-8"))
    if payload_bytes > 500000:
        raise ResearchError("Research snapshot exceeds the supported storage size")
    if lease is not None and receipt is None:
        raise ResearchError("Recorder requires server receipt evidence")
    require_storage_headroom(payload_bytes)
    identity = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    with connection() as conn:
        now = int(time.time()*1000)
        if guard is not None:
            guard(conn)
        if lease is not None:
            recorder.assert_lease(conn,owner,account,lease,now)
        if receipt is not None:
            try:
                receipt.validate(now)
            except ValueError as exc:
                raise ResearchError(str(exc)) from None
        existing = conn.execute("SELECT 1 FROM research_snapshots WHERE owner=? AND account=? AND id=?", (owner, account, identity)).fetchone()
        if not existing:
            _require_capacity(conn,owner,account,payload_bytes)
            conn.execute("INSERT INTO research_snapshots (owner,account,id,kind,symbol,exchange,asof,payload) VALUES (?,?,?,?,?,?,?,?)", (owner, account, identity, snapshot["kind"], snapshot["underlying"], snapshot["exchange"], snapshot["asof_ms"], raw))
            if receipt is not None:
                recorder.put_receipt(conn,owner,account,identity,receipt,now)
        # Duplicates preserve the original receipt and never backfill unknown
        # provenance on older records. Snapshot identity excludes receipt times.
        if lease is not None:
            recorder.release(conn,owner,account,lease)
        result = {"id":identity,**snapshot}
        if receipt is not None:
            result["capture_receipt"] = recorder.get_receipt(conn,owner,account,identity)
            result["deduplicated"] = bool(existing)
        if on_saved is not None:
            # Job progress and its snapshot/receipt commit in the same transaction.
            on_saved(conn,result,now)
        return result


def read(owner, account, underlying, cursor=""):
    params = [owner, account, underlying]
    extra = ""
    if cursor:
        if not re.fullmatch(r"[0-9]{1,16}:[a-f0-9]{64}", cursor):
            raise ResearchError("Invalid history cursor")
        stamp, identity = cursor.split(":")
        extra = " AND (asof < ? OR (asof = ? AND id < ?))"
        params += [int(stamp), int(stamp), identity]
    with connection(read_only=True) as conn:
        snapshots = conn.execute("SELECT id,payload,asof FROM research_snapshots WHERE owner=? AND account=? AND symbol=?" + extra + " ORDER BY asof DESC,id DESC LIMIT 201", params).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM research_snapshots WHERE owner=? AND account=? AND symbol=?", (owner, account, underlying)).fetchone()[0]
    more = len(snapshots) > 200
    snapshots = snapshots[:200]
    return {"account_id": account, "underlying": underlying, "snapshots": [{"id": r["id"], **json.loads(r["payload"])} for r in reversed(snapshots)],
            "snapshot_count": total, "returned_limit": 200, "cursor": cursor,
            "next_cursor": str(snapshots[-1]["asof"])+":"+snapshots[-1]["id"] if more else None,
            "coverage": "captured_observations_only_no_backfill_or_interpolation"}



def historical_snapshot(raw, contract, underlying, exchange, interval, start, end, now):
    rows = raw.get("candles") if isinstance(raw, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ResearchError("No bounded historical OI candles were returned")
    normalized = []
    last = 0
    for row in rows:
        if not isinstance(row, list) or len(row) != 7:
            raise ResearchError("Historical OI is missing; no zero-filled candles")
        stamp = timestamp_ms(row[0])
        day = datetime.fromtimestamp(stamp / 1000, IST).date()
        if stamp <= last or stamp > now or not start <= day <= end:
            raise ResearchError("Historical timestamps are unordered, future or outside the requested range")
        open_, high, low, close = [number(value, positive=True) for value in row[1:5]]
        if low > min(open_, close) or high < max(open_, close) or low > high:
            raise ResearchError("Invalid historical OHLC range")
        normalized.append({"asof_ms": stamp, "open": open_, "high": high, "low": low, "close": close,
                           "volume": number(row[5], integer=True), "oi": number(row[6], integer=True)})
        last = stamp
    return {"kind": "historical_oi", "underlying": symbol(underlying), "exchange": exchange,
            "source": "authenticated_broker_historical_oi", "asof_ms": last, "contract": contract,
            "interval": interval, "from_date": start.isoformat(), "to_date": end.isoformat(),
            "candles": normalized, "iv": None, "coverage": "returned_candles_only_no_interpolation"}


def find(owner, account, identity):
    with connection(read_only=True) as conn:
        row = conn.execute("SELECT payload FROM research_snapshots WHERE owner=? AND account=? AND id=?", (owner, account, identity)).fetchone()
    if not row:
        raise ResearchError("Observation is unavailable to this research account")
    return json.loads(row["payload"])


def screen(owner,account):
    with connection(read_only=True) as conn:
        records=conn.execute("SELECT id,payload FROM (SELECT id,payload,ROW_NUMBER() OVER(PARTITION BY symbol,exchange ORDER BY asof DESC,id DESC) AS rank FROM research_snapshots WHERE owner=? AND account=? AND kind='chain') WHERE rank=1 LIMIT 201",(owner,account)).fetchall()
    result=[]
    for row in records[:200]:
        s=json.loads(row['payload'])
        result.append({'id':row['id'],'underlying':s['underlying'],'exchange':s['exchange'],'asof_ms':s['asof_ms'],'spot':s['spot'],'expiries':[{'expiry':e['expiry'],'call_oi':e['call_oi'],'put_oi':e['put_oi'],'pcr':e['pcr']} for e in s['expiries']]})
    return {'account_id':account,'coverage':'latest_saved_chain_per_underlying_and_venue_only','limit':200,'truncated':len(records)>200,'rows':result}


def find_many(owner, account, identities):
    """Bounded same-account read; preserve requested order, never sort away errors."""
    if not 3 <= len(identities) <= 120 or len(set(identities)) != len(identities):
        raise ResearchError("Invalid bounded snapshot sequence")
    placeholders = ",".join("?" for _ in identities)
    with connection(read_only=True) as conn:
        rows = conn.execute("SELECT id,payload FROM research_snapshots WHERE owner=? AND account=? AND id IN ("+placeholders+")",
                            [owner,account,*identities]).fetchall()
    if len(rows)!=len(identities):
        raise ResearchError("One or more observations unavailable to this research account")
    by_id={r["id"]:json.loads(r["payload"]) for r in rows}
    return [by_id[i] for i in identities]


def replay_index(owner, account, underlying, exchange):
    symbol(underlying)
    if exchange not in ("NFO","BFO"):
        raise ResearchError("Invalid research venue")
    with connection(read_only=True) as conn:
        rows=conn.execute("SELECT id,asof FROM research_snapshots WHERE owner=? AND account=? AND symbol=? AND exchange=? AND kind='chain' ORDER BY asof DESC,id DESC LIMIT 201",
                          (owner,account,underlying,exchange)).fetchall()
    return {"account_id":account,"underlying":underlying,"exchange":exchange,
            "rows":[{"id":r["id"],"asof_ms":r["asof"]} for r in reversed(rows[:200])],
            "truncated":len(rows)>200,"coverage":"latest_saved_chain_observations_only"}


def pcr_batch_range(owner, account, underlying, exchange, start, end):
    """Read every saved chain capture in the bounded local-date range; no cherry-picking IDs."""
    symbol(underlying)
    if exchange not in ("NFO","BFO") or not 0 <= (end-start).days <= 30:
        raise ResearchError("Invalid bounded PCR batch range")
    lo=int(datetime.combine(start,datetime.min.time(),tzinfo=IST).timestamp()*1000)
    hi=int(datetime.combine(end+timedelta(days=1),datetime.min.time(),tzinfo=IST).timestamp()*1000)
    args=(owner,account,underlying,exchange,lo,hi)
    where="owner=? AND account=? AND symbol=? AND exchange=? AND kind='chain' AND asof>=? AND asof<?"
    with connection(read_only=True) as conn:
        count=conn.execute("SELECT COUNT(*) FROM research_snapshots WHERE "+where,args).fetchone()[0]
        if count>120:
            raise ResearchError("Selected range exceeds 120 captures; narrow the date range; no records were silently omitted")
        rows=conn.execute("SELECT id,payload FROM research_snapshots WHERE "+where+" ORDER BY asof,id",args).fetchall()
    return [{"id":r["id"],**json.loads(r["payload"])} for r in rows]


def comparison_index(owner,account,underlying,exchange):
    """Small account-scoped chain/curve index; no raw archive payloads."""
    symbol(underlying)
    if exchange not in ("NFO","BFO"):
        raise ResearchError("Invalid research venue")
    result={"account_id":account,"underlying":underlying,"exchange":exchange}
    with connection(read_only=True) as conn:
        for kind in ("chain","curve"):
            rows=conn.execute("""SELECT id,asof FROM research_snapshots WHERE owner=? AND account=?
                AND symbol=? AND exchange=? AND kind=? ORDER BY asof DESC,id DESC LIMIT 201""",
                (owner,account,underlying,exchange,kind)).fetchall()
            result[kind]=[{"id":r["id"],"asof_ms":r["asof"]} for r in reversed(rows[:200])]
            result[kind+"_truncated"]=len(rows)>200
    return result


def lifecycle_slice(owner,account,underlying,exchange,chain_id,end_ms):
    """Read every later saved chain in the selected same-session source range."""
    symbol(underlying)
    with connection(read_only=True) as conn:
        anchor=conn.execute("""SELECT asof,payload FROM research_snapshots
            WHERE owner=? AND account=? AND symbol=? AND exchange=? AND kind='chain' AND id=?""",
            (owner,account,underlying,exchange,chain_id)).fetchone()
        if not anchor:
            raise ResearchError("Lifecycle decision capture unavailable to this scope")
        start=anchor["asof"]
        if (type(end_ms) is not int or not start<end_ms<=4102444800000
                or datetime.fromtimestamp(start/1000,IST).date()!=datetime.fromtimestamp(end_ms/1000,IST).date()):
            raise ResearchError("Explicit later endpoint within the same session required")
        rows=conn.execute("""SELECT id,asof,payload FROM research_snapshots
            WHERE owner=? AND account=? AND symbol=? AND exchange=? AND kind='chain'
            AND asof>=? AND asof<=? AND id<>? ORDER BY asof,id LIMIT 118""",
            (owner,account,underlying,exchange,start,end_ms,chain_id)).fetchall()
        if len(rows)>117:
            raise ResearchError("Lifecycle range exceeds 117 later observations; no truncation")
        if any(r["asof"]==start for r in rows):
            raise ResearchError("Ambiguous duplicate decision source timestamp")
        return [{"id":r["id"],"frame":json.loads(r["payload"])} for r in rows]
