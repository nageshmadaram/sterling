"""Offline StepUp Next snapshot-recovery research, not opening-ladder parity.

A separate rolling-breakout hypothesis based on received Kite quote snapshots.
No synthetic ticks, PHP signals, candle extrema, broker access or orders.
All thresholds are fixed experimental assumptions, not validated parameters.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import date, datetime, time
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from zoneinfo import ZoneInfo

from app.engines.stepup import STEPUP_UNIVERSE_42
from scripts.evaluate_stepup_standalone import clock, ms, positive, NO_ENTRY_AFTER
from scripts.stepup_next_paper_session import ConditionalPolicy
from scripts.run_stepup_next_paper import digest, read_expanded_universe
from scripts.compare_stepup_unified_results import reconcile, BPS

VERSION = "stepup-next-snapshot-recovery-v1"
LANE = "snapshot_breakout_confirmed_v1"
WINDOW_MS = 300_000
MIN_SPAN_MS = 180_000
MIN_SAMPLES = 12
MAX_AGE_MS = 30_000
BREAKOUT_FRACTION = 0.0005
MIN_RANGE_FRACTION = 0.001
SIGNAL_LIFETIME_MS = 90_000
MIN_FREE = 3 * 1024**3
ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Signal:
    ident: int
    sign: int
    trigger: float
    stop: float
    target: float
    stamp: int
    confirmed: bool = False


@dataclass
class State:
    history: deque = field(default_factory=deque)
    quote_ms: int = -1
    trade_ms: int = -1
    receipt_ms: int = -1
    generation: int = 0
    price: float | None = None
    signal: Signal | None = None
    sequence: int = 0
    valid: bool = False


class SnapshotBook:
    def __init__(self, day):
        self.day = date.fromisoformat(day)
        self.states = {s: State() for s in STEPUP_UNIVERSE_42}
        self.audit = Counter()
        self.last_receipt = -1
        self.observed = set()

    def reset(self, state, reason):
        state.history.clear()
        state.signal = None
        state.valid = False
        state.generation += 1
        self.audit[reason] += 1

    def missing_frame(self):
        for state in self.states.values():
            if state.valid or state.history:
                self.reset(state, "missing_frame_reset")

    def observe(self, quotes, receipt):
        at = ms(receipt)
        if receipt.date() != self.day or at <= self.last_receipt:
            raise ValueError("noncausal snapshot receipt")
        self.last_receipt = at
        if not time(9, 15) <= receipt.time() < time(15, 30):
            return
        if not isinstance(quotes, dict):
            raise ValueError("invalid underlying snapshot mapping")
        for sym, s in self.states.items():
            raw = quotes.get(sym)
            try:
                if not isinstance(raw, dict) or not positive(raw.get("last_price")):
                    raise ValueError("invalid price")
                px = float(raw["last_price"])
                stamp = ms(clock(raw.get("exchange_timestamp") or raw.get("timestamp")))
                traded = raw.get("last_trade_time")
                trade_ms = ms(clock(traded)) if traded is not None else stamp
                if not 0 <= at-stamp <= MAX_AGE_MS or not 0 <= at-trade_ms <= MAX_AGE_MS:
                    raise ValueError("stale or future quote")
                if trade_ms > stamp:
                    raise ValueError("trade after exchange snapshot")
            except (ValueError, TypeError, AttributeError, OverflowError, OSError):
                self.reset(s, "missing_stale_or_invalid_snapshot")
                continue
            if stamp < s.quote_ms or (stamp == s.quote_ms and s.price != px):
                self.reset(s, "nonmonotonic_or_conflicting_snapshot")
                continue
            if stamp == s.quote_ms:
                self.audit["duplicate_snapshot"] += 1
                continue
            if s.receipt_ms >= 0 and (at-s.receipt_ms > MAX_AGE_MS or stamp-s.quote_ms > MAX_AGE_MS):
                self.reset(s, "gap_reset")
            s.quote_ms, s.trade_ms, s.receipt_ms, s.price, s.valid = stamp, trade_ms, at, px, True
            if traded is None:
                self.audit["exchange_timestamp_only"] += 1
            self.observed.add(sym)
            self.audit["accepted_snapshot"] += 1
            while s.history and at-s.history[0][0] > WINDOW_MS:
                s.history.popleft()
            old = s.signal
            if old:
                if (at-old.stamp > SIGNAL_LIFETIME_MS or old.sign*(px-old.stop) <= 0
                        or old.sign*(old.target-px) <= 0
                        or (not old.confirmed and old.sign*(px-old.trigger) < 0)):
                    s.signal = None
                    self.audit["signal_expired_or_invalidated"] += 1
                elif not old.confirmed and old.sign*(px-old.trigger) > 0:
                    old.confirmed = True
                    self.audit["confirmed_breakout"] += 1
            # The current quote is excluded from its own breakout range.
            if s.signal is None and len(s.history) >= MIN_SAMPLES and at-s.history[0][0] >= MIN_SPAN_MS:
                lo = min(p for _, p in s.history)
                hi = max(p for _, p in s.history)
                width = hi-lo
                sign = (1 if px > hi*(1+BREAKOUT_FRACTION) else
                        -1 if px < lo*(1-BREAKOUT_FRACTION) else 0)
                if sign and width >= px*MIN_RANGE_FRACTION and receipt.time() < NO_ENTRY_AFTER:
                    risk = max(width/2, px*MIN_RANGE_FRACTION)
                    stop, target = px-sign*risk, px+sign*2*risk
                    if positive(stop) and positive(target):
                        s.sequence += 1
                        s.signal = Signal(s.sequence, sign, px, stop, target, at)
                        self.audit["breakout_observed"] += 1
            s.history.append((at, px))

    def rows(self, receipt):
        at = ms(receipt)
        market = receipt.date() == self.day and time(9, 15) <= receipt.time() < time(15, 30)
        rows = {}
        for sym, s in self.states.items():
            fresh = (market and s.valid and 0 <= at-s.receipt_ms <= MAX_AGE_MS
                     and 0 <= at-s.quote_ms <= MAX_AGE_MS
                     and 0 <= at-s.trade_ms <= MAX_AGE_MS)
            row = {"symbol": sym, "data_eligible": fresh, "status": "WAIT",
                   "direction": None, "ltp": s.price, "stop": None, "target": None,
                   "trigger_time": None, "transitions": s.sequence, "reward_risk": None}
            sig = s.signal
            if fresh and sig and 0 <= at-sig.stamp <= SIGNAL_LIFETIME_MS:
                risk = sig.sign*(s.price-sig.stop)
                reward = sig.sign*(sig.target-s.price)
                rr = reward/risk if risk > 0 and reward > 0 else None
                row.update(direction="BUY" if sig.sign > 0 else "SELL", stop=sig.stop,
                           target=sig.target, trigger_time=sig.stamp, reward_risk=rr)
                if sig.confirmed and rr is not None and rr >= 1.5 and receipt.time() < NO_ENTRY_AFTER:
                    row["status"] = "WATCH"
            rows[sym] = row
        return rows


def verify_commit(commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("full immutable research commit required")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()
    if git("rev-parse", "HEAD") != commit or git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("clean frozen source checkout required")


def replay(day, capture, output, capital, bps, commit):
    book = SnapshotBook(day)
    selected, contracts, _ = read_expanded_universe(capture/"option-universe.json", book.day)
    events = []
    policy = ConditionalPolicy("standalone_confirmed_5", capital, bps,
                               lambda e: events.append({**e, "policy": LANE}))
    counts = Counter()
    first = last = None
    previous_options = {}
    prior = -1
    with (capture/"paired.jsonl").open() as fh:
        for line in fh:
            frame = json.loads(line).get("kite")
            if frame is None:
                counts["missing_quote_batch"] += 1
                book.missing_frame()
                continue
            started, receipt = clock(frame["request_started"]), clock(frame["response_received"])
            if (started.date() != book.day or receipt.date() != book.day
                    or ms(started) < prior or receipt < started):
                raise ValueError("noncausal quote request")
            prior = ms(receipt)
            if started <= selected or not time(9, 15) <= receipt.time() < time(15, 30):
                continue
            first = receipt if first is None else first
            last = receipt
            request_rows = book.rows(started)
            policy.check_intent(request_rows, ms(started), "state_invalid_at_request")
            policy.before_frame(request_rows, started)
            p = policy.position
            prior_generation = book.states[p.contract["symbol"]].generation if p is not None else None
            book.observe(frame.get("rows"), receipt)
            rows = book.rows(receipt)
            if p is not None and not p.exit_reason:
                r = rows[p.contract["symbol"]]
                state = book.states[p.contract["symbol"]]
                if not r["data_eligible"] or state.generation != prior_generation:
                    policy.request_exit("underlying_snapshot_unavailable", ms(receipt))
                elif state.receipt_ms == ms(receipt) and p.underlying_protection is not None:
                    reason = p.underlying_protection.observe(r["ltp"])
                    p.stop = p.underlying_protection.stop
                    if reason:
                        policy.request_exit(reason, ms(receipt))
            options = frame.get("options") or {}
            if not isinstance(options, dict):
                raise ValueError("invalid option quote mapping")
            policy.receive(request_rows, rows, options, started, receipt)
            if receipt.time() < NO_ENTRY_AFTER:
                policy.decide(rows, contracts, receipt, previous_options=previous_options, options=options)
            previous_options = {key: (q, receipt) for key, q in options.items()}
            counts["processed_frames"] += 1
            counts["watch_rows"] += sum(r["status"] == "WATCH" for r in rows.values())
    if last is None:
        raise ValueError("no eligible quote frames")
    policy.finish(ms(last))
    result = reconcile(policy.result(), events, capital, LANE)
    folder = output/f"quote-{bps}"
    folder.mkdir(mode=0o700)
    with (folder/"events.jsonl").open("x") as fh:
        for i, event in enumerate(events, 1):
            fh.write(json.dumps({"sequence": i, "day": day, **event}, allow_nan=False)+"\n")
    return {"policy": LANE, "metrics": result, "frame_audit": dict(counts),
            "snapshot_audit": dict(book.audit), "observed_symbols": len(book.observed),
            "first_receipt": first.isoformat(), "last_receipt": last.isoformat(),
            "event_count": len(events), "events_sha256": digest(folder/"events.jsonl"),
            "source_commit": commit, "live_execution": False, "promotion_eligible": False}


def capture_provenance(summary, universe, session, *, allow_unverified_legacy=False):
    """Distinguish missing legacy metadata from contradictory identity.

    Missing scope may be evaluated only as explicitly opted-in descriptive
    offline evidence. Conflicting or malformed scopes are never accepted.
    """
    if summary.get("live_execution") is not False:
        raise ValueError("CAPTURE_LIVE_EXECUTION_NOT_DISABLED")
    if summary.get("probe"):
        raise ValueError("CAPTURE_IS_PROBE")
    if summary.get("option_capture_requested") is not True:
        raise ValueError("CAPTURE_OPTIONS_NOT_REQUESTED")
    try:
        start, end = clock(summary["started"]), clock(summary["ended"])
        selection = clock(universe["selected_at"])
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise ValueError("CAPTURE_TIMESTAMP_INVALID") from None
    if any(t.date() != session for t in (start, end, selection)):
        raise ValueError("CAPTURE_SESSION_DATE_MISMATCH")
    if end < start or not start <= selection <= end:
        raise ValueError("CAPTURE_TIMESTAMP_ORDER_INVALID")
    scopes = (summary.get("account_scope"), universe.get("account_scope"))
    for value in scopes:
        if value is not None and (not isinstance(value, str)
                                  or not re.fullmatch(r"[0-9a-f]{24}", value)):
            raise ValueError("CAPTURE_ACCOUNT_SCOPE_MALFORMED")
    if all(v is not None for v in scopes):
        if scopes[0] != scopes[1]:
            raise ValueError("CAPTURE_ACCOUNT_SCOPE_CONFLICT")
        return "MATCHED_CAPTURE_METADATA"
    if not allow_unverified_legacy:
        raise ValueError("CAPTURE_ACCOUNT_SCOPE_MISSING: explicit legacy descriptive mode required")
    return "UNVERIFIED_LEGACY_CAPTURE"


def run(day, capture, output, capital, commit, *, allow_unverified_legacy=False):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise ValueError("offline execution guard required")
    if not positive(capital):
        raise ValueError("invalid starting capital")
    verify_commit(commit)
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    session = date.fromisoformat(day)
    if now.date() < session or (now.date() == session and now.time() < time(15, 30)):
        raise ValueError("completed sessions only")
    if output.exists() or output.is_relative_to(ROOT) or output.is_relative_to(capture):
        raise ValueError("new output directory outside source and capture required")
    if not output.parent.is_dir() or shutil.disk_usage(output.parent).free < MIN_FREE:
        raise ValueError("insufficient output storage")
    paths = [capture/n for n in ("paired.jsonl", "option-universe.json", "capture-summary.json")]
    before = {p.name: digest(p) for p in paths}
    summary = json.loads(paths[2].read_text())
    universe = json.loads(paths[1].read_text())
    provenance = capture_provenance(summary, universe, session,
                                    allow_unverified_legacy=allow_unverified_legacy)
    print("CAPTURE_PROVENANCE="+provenance, flush=True)
    output.mkdir(mode=0o700)
    results = {}
    for bps in BPS:
        if shutil.disk_usage(output).free < MIN_FREE:
            raise ValueError("output reserve exhausted")
        results[str(bps)] = replay(day, capture, output, capital, bps, commit)
    if before != {p.name: digest(p) for p in paths}:
        raise ValueError("capture changed during replay")
    report = {"version": VERSION, "day": day, "source_commit": commit, "capital": capital,
              "evidence_sha256": before, "results": results, "live_execution": False,
              "capture_provenance": provenance,
              "account_scope_verified": False,
              "capture_issues": (["ACCOUNT_SCOPE_NOT_RECONCILED"]
                                 if provenance == "UNVERIFIED_LEGACY_CAPTURE" else []),
              "promotion_eligible": False, "php_comparison_qualified": False,
              "qualification": "Snapshot-only partial-session hypothesis; not tick parity or PHP comparison. No actual fills or outperformance established."}
    with (output/"snapshot-results.json").open("x") as fh:
        json.dump(report, fh, indent=2, allow_nan=False)
    print(json.dumps(report, indent=2, allow_nan=False))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--day", required=True)
    ap.add_argument("--capture", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--capital", type=float, default=20000)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--allow-unverified-legacy", action="store_true",
                    help="Allow missing (never conflicting) scope metadata for descriptive offline replay only")
    a = ap.parse_args()
    run(a.day, a.capture.resolve(), a.output.resolve(), a.capital, a.commit,
        allow_unverified_legacy=a.allow_unverified_legacy)
