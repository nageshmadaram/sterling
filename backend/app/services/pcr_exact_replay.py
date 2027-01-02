"""Operator-only replay of frozen trials. Inputs are archive IDs and the original
typed strategy settings/context from the research job, never client quotes.
'Exact' describes evaluator inputs. Only observed hits are reported, never fills.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from hashlib import sha256
import json

from app.engines.pcr import scalp_research
from app.engines.pcr.recorder import Receipt
from app.engines.pcr.stream_adapter import scalp_ticks
from app.services import db, historical_replay, pcr_card_intelligence, pcr_hits
from app.services import pcr_foreground_btst as btst, pcr_foreground_expiry as expiry
from app.services import pcr_foreground_monitor as monitor, pcr_transient_scalp as scalp
from app.services.pcr_market_board import allowed
from app.services.pcr_scalp_observation import evidence
from app.services.research_workspace import IST

MODES = ("Scalp", "Intraday", "BTST", "Expiry", "Dual")


@dataclass(frozen=True)
class Trial:
    owner: str
    account: str
    mode: str
    ids: tuple  # one stream capture, or three decision snapshots then later observations
    settings: dict
    curve_id: str | None = None


def snapshot(conn, trial, key):
    row = conn.execute("""SELECT s.payload,r.requested_ms,r.payload_available_ms,r.ready_ms,r.persisted_ms
        FROM research_snapshots s JOIN pcr_capture_receipts r USING(owner,account,id)
        WHERE s.owner=? AND s.account=? AND s.id=?""", (trial.owner, trial.account, key)).fetchone()
    if not row or sha256(row[0].encode()).hexdigest() != key:
        raise ValueError("Missing snapshot or receipt")
    receipt = Receipt(*row[1:4])
    receipt.validate(row[4])
    return json.loads(row[0]), receipt


def in_period(stamp, period):
    if period and not period[0] <= datetime.fromtimestamp(stamp/1000, IST).date() <= period[1]:
        raise ValueError("Observation outside replay period")


def stream(conn, trial, period):
    capture, = trial.ids
    rows = []
    size = 0
    for first, last, digest, raw in conn.execute("""SELECT first_seq,last_seq,digest,payload
            FROM pcr_stream_batches WHERE owner=? AND account=? AND capture_id=? ORDER BY first_seq""",
            (trial.owner, trial.account, capture)):
        size += len(raw.encode())
        if (first != len(rows)+1 or last > 2000 or size > 2097152
                or sha256(raw.encode()).hexdigest() != digest):
            raise ValueError("Incomplete capture")
        batch = json.loads(raw)
        if len(batch) != last-first+1 or any(r["sequence"] != first+i for i,r in enumerate(batch)):
            raise ValueError("Capture gap")
        rows.extend(batch)
    for row in rows:
        in_period(row["callback_unix_ms"], period)
    contract, cash, rules = (trial.settings[k] for k in ("contract","cash_token","rules"))
    if contract.account != trial.account or contract.provider != "kite":
        raise ValueError("Contract scope mismatch")
    start = scalp.aligned_start(rows, cash, contract.token, rules.max_source_lag_ms)
    window = scalp.decision_window(start, cash, contract.token)
    if not window:
        return dict(status="missing_pairs")
    ticks = scalp_ticks(window, contract=contract, stock_tokens={contract.underlying:cash},
                        capture_id=capture, max_lag_ms=rules.max_source_lag_ms, per_cash_second=True)
    decision = scalp_research.discover(ticks, rules=rules, session_allowed=allowed)
    if decision["status"] != "candidate":
        return dict(status=decision["status"])
    t = ticks[2]
    signal = dict(callback_ms=t.receipt_ms, bid=t.bid, ask=t.ask, evidence=evidence(ticks,decision))
    return dict(status="candidate", levels=pcr_hits.scalp_levels(signal),
                observed=pcr_hits.scalp_exit(rows, contract.token, signal, rules.max_hold_ms, allowed))


def observed(mode, card, levels, later):
    start = card["signal_ms"]
    day = datetime.fromtimestamp(start/1000, IST).date()
    if mode == "BTST":
        following = datetime.fromisoformat(btst.next_session(day.isoformat(),card["exchange"])).date()
        if (following-day).days != 1:
            raise ValueError("Different overnight window")
        day = following
        start = int(datetime.combine(day,time(9,15),IST).timestamp()*1000)-1
    cutoff = time(9,45) if mode=="BTST" else time(15,30) if mode=="Intraday" else time(15,25)
    end = int(datetime.combine(day,cutoff,IST).timestamp()*1000)
    sides = ("call","put") if mode == "Dual" else (card["side"],)
    for frame, receipt in later:
        now = receipt.ready_ms
        if not start < now < end:
            continue
        monitor.check_frame(frame,receipt,(card["underlying"],card["exchange"]),card["expiry"],now,allowed)
        series, = [e for e in frame["expiries"] if e["expiry"] == card["expiry"]]
        row, = [r for r in series["rows"] if r["strike"] == card["strike"]]
        if " + ".join(row[s+"_symbol"] for s in sides) != card["symbol"]:
            raise ValueError("Contract changed")
        times = [row[s+"_asof_ms"] for s in sides]
        if min(times) <= start or max(times)-min(times) > 1000:
            continue
        price = sum(row[s+"_price"] for s in sides)
        hit = pcr_hits.crossing(levels["stop_reference"], levels["target_reference"], price)
        if hit:
            return dict(hit=hit,hit_ms=max(times))


def chain(conn, trial, period):
    if not 3 <= len(trial.ids) <= 120 or len(set(trial.ids)) != len(trial.ids):
        raise ValueError("Distinct ordered snapshot ids required")
    pairs = [snapshot(conn,trial,key) for key in trial.ids]
    for _, receipt in pairs:
        in_period(receipt.ready_ms, period)
    frames, receipts = map(list,zip(*pairs[:3]))
    if any(b[1].ready_ms <= a[1].ready_ms for a,b in zip(pairs,pairs[1:])):
        raise ValueError("Receipt regression")
    args = dict(trial.settings, session_allowed=allowed)
    now = args["now"]
    in_period(now, period)
    scope = frames[0]["underlying"], frames[0]["exchange"]
    for f,r in pairs[:3]:
        monitor.check_frame(f,r,scope,args["expiry"],r.ready_ms,allowed)
    if not 0 <= now-receipts[-1].ready_ms <= 30000 or (len(pairs)>3 and pairs[3][1].ready_ms <= now):
        raise ValueError("Invalid decision time")
    curve = None
    if trial.curve_id:
        curve, receipt = snapshot(conn,trial,trial.curve_id)
        if receipt.ready_ms > now:
            raise ValueError("Future curve")
    if trial.mode == "Intraday":
        result = monitor.evaluate(frames,curve,**args)
    elif trial.mode == "BTST":
        result = btst.evaluate(frames,receipts,curve,**args)
    else:
        mode = "dual" if trial.mode == "Dual" else "directional"
        result = expiry.evaluate(frames,receipts,curve,mode=mode,**args)
    card = result.get("card")
    if not card:
        return dict(status=result["status"], reason=result.get("reason"))
    levels = pcr_card_intelligence.dynamic_levels(frames,card)
    return dict(status="candidate",symbol=card["symbol"],entry=card["entry_reference"],levels=levels,
                observed=observed(trial.mode,card,levels,pairs[3:]) if levels else None)


async def run(owner, account, authorize, trials, *, period=None):
    """Keep unavailable archives separate from evaluated trials with no candidate."""
    async def load(user, acct):
        return trials

    def evaluate(trial):
        if trial.mode not in MODES:
            raise ValueError("Unsupported mode")
        with closing(db.open_existing_readonly(db._DB_PATH)) as conn:
            conn.execute("BEGIN")
            tables = {x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            needed = {"pcr_stream_batches"} if trial.mode == "Scalp" else {"research_snapshots","pcr_capture_receipts"}
            if not needed <= tables:
                return dict(mode=trial.mode,status="missing_archive")
            try:
                row = stream(conn,trial,period) if trial.mode == "Scalp" else chain(conn,trial,period)
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                row = dict(status="invalid_or_missing_evidence")
            return dict(row,mode=trial.mode)
    rows = await historical_replay.exact_replay((owner,account),authorize,load,evaluate)
    return {mode:[r for r in rows if r["mode"] == mode] or [dict(status="no_frozen_trial")]
            for mode in MODES}

def inventory(owner, account, start, end):
    """Counts only. A recorded stream or chain alone does not establish a frozen decision."""
    left = int(datetime.combine(start,time.min,IST).timestamp()*1000)
    right = int(datetime.combine(end+timedelta(days=1),time.min,IST).timestamp()*1000)
    with closing(db.open_existing_readonly(db._DB_PATH)) as conn:
        conn.execute("BEGIN")
        tables = {x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {}
        for table, column in (("research_snapshots","asof"), ("pcr_capture_receipts","ready_ms"),
                              ("pcr_stream_batches","persisted_ms")):
            counts[table] = conn.execute(
                f"SELECT count(*) FROM {table} WHERE owner=? AND account=? AND {column}>=? AND {column}<?",
                (owner,account,left,right)).fetchone()[0] if table in tables else 0
    return counts
