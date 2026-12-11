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

from app.engines.stepup import STEPUP_UNIVERSE_42, INDEX_ORDER
from scripts.evaluate_stepup_standalone import clock, ms, positive, NO_ENTRY_AFTER, premium_confirmation
from scripts.stepup_next_paper_session import ConditionalPolicy
from scripts.run_stepup_next_paper import digest, read_expanded_universe
from scripts.compare_stepup_unified_results import reconcile, BPS

VERSION = "stepup-next-snapshot-recovery-v1"
LANE = "snapshot_breakout_confirmed_v1"
FILTER_MODES = ("baseline", "php_top5", "next_top5", "persistent_top5")
REFERENCE_MAX_AGE_MS = 30_000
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
    breadth_sign: int = 0
    breadth_stop: float | None = None
    breadth_anchor: float | None = None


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
        state.breadth_sign = 0
        state.breadth_stop = None
        state.breadth_anchor = None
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
            if s.breadth_anchor is None:
                s.breadth_anchor = px
            if s.breadth_sign and s.breadth_sign*(px-s.breadth_stop) <= 0:
                s.breadth_sign, s.breadth_stop = 0, None
                self.audit["breadth_stop_invalidated"] += 1
            old = s.signal
            if old:
                if (at-old.stamp > SIGNAL_LIFETIME_MS or old.sign*(px-old.stop) <= 0
                        or old.sign*(old.target-px) <= 0
                        or (not old.confirmed and old.sign*(px-old.trigger) < 0)):
                    s.signal = None
                    self.audit["signal_expired_or_invalidated"] += 1
                elif not old.confirmed and old.sign*(px-old.trigger) > 0:
                    old.confirmed = True
                    s.breadth_sign, s.breadth_stop = old.sign, old.stop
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
            row["breadth_direction"] = ("BUY" if s.breadth_sign > 0 else "SELL" if s.breadth_sign < 0 else None) if fresh else None
            row["breadth_change"] = (s.price/s.breadth_anchor-1) if fresh and s.breadth_anchor else None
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


def majority_shortlist(buys, sells, *, threshold=50, top_n=5):
    """Exactly one side; ties abstain; top five on the winning column."""
    if threshold not in (50, 60, 70, 80) or top_n not in (1, 3, 5):
        raise ValueError("unregistered breadth threshold or shortlist size")
    total = len(buys)+len(sells)
    if len(buys) == len(sells) or max(len(buys), len(sells))*100 < threshold*total:
        return None, ()
    return ("BUY", tuple(buys[:top_n])) if len(buys) > len(sells) else ("SELL", tuple(sells[:top_n]))


class BreadthFilter:
    def __init__(self, mode, day, *, threshold=50, top_n=5, persistence_seconds=0):
        if mode not in FILTER_MODES:
            raise ValueError("unknown breadth mode")
        self.mode, self.day = mode, day
        if threshold not in (50,60,70,80) or top_n not in (1,3,5) or persistence_seconds not in (0,60,180,300):
            raise ValueError("unregistered breadth parameters")
        self.threshold, self.top_n, self.persistence_ms = threshold, top_n, persistence_seconds*1000
        self.last_side, self.since, self.last_at = None, None, None
        self.latest = None
        self.pending_sources = []
        self.audit = Counter()

    def queue_source(self, source):
        if self.mode != "php_top5" or not isinstance(source, dict):
            return
        try:
            receipt = clock(source["response_received"])
            if receipt.date() != self.day:
                raise ValueError("wrong date")
        except (ValueError, TypeError, KeyError, AttributeError):
            self.audit["invalid_reference_timestamp"] += 1
            return
        self.pending_sources.append((ms(receipt), source))
        self.pending_sources.sort(key=lambda item: item[0])

    def _columns(self, rows, at):
        if self.mode == "php_top5":
            while self.pending_sources and self.pending_sources[0][0] <= at:
                candidate = self.pending_sources.pop(0)
                if self.latest is None or candidate[0] > self.latest[0]:
                    self.latest = candidate
            if self.latest is None or not 0 <= at-self.latest[0] <= REFERENCE_MAX_AGE_MS:
                self.audit["reference_missing_or_stale"] += 1
                return None, None
            source = self.latest[1]
            raw = source.get("rows")
            if (source.get("complete") is not True or not isinstance(raw, dict)
                    or set(raw) != set(STEPUP_UNIVERSE_42)):
                self.audit["reference_incomplete"] += 1
                return None, None
            columns = {"BUY": [], "SELL": []}
            for sym, r in raw.items():
                if not isinstance(r, dict) or r.get("direction") not in columns:
                    self.audit["reference_invalid_direction"] += 1
                    return None, None
                # Original captured DOM order is retained by JSON mappings.
                # Prefer explicit displayed ranks where all are available.
                cells = r.get("raw_cells")
                match = re.match(r"^\s*(\d+)\s*\.", str(cells[0])) if isinstance(cells, list) and cells else None
                columns[r["direction"]].append((sym, int(match.group(1)) if match else None))
            def ordered(items):
                if items and all(rank is not None for _, rank in items):
                    if len({rank for _, rank in items}) != len(items):
                        return None
                    items = sorted(items, key=lambda v: v[1])
                return [sym for sym, _ in items]
            buys, sells = ordered(columns["BUY"]), ordered(columns["SELL"])
            if buys is None or sells is None:
                self.audit["reference_rank_ambiguous"] += 1
                return None, None
        elif self.mode == "persistent_top5":
            # Confirmed directional states survive entry-watch expiry/target
            # until a stop, opposite confirmation or data gap.
            fresh = [r for r in rows.values() if r.get("data_eligible")]
            self.audit["persistent_max_fresh"] = max(self.audit["persistent_max_fresh"], len(fresh))
            if len(fresh) < 34:
                self.audit["persistent_fresh_coverage_low"] += 1
                return None, None
            valid = [r for r in fresh if r.get("breadth_direction") in ("BUY", "SELL")]
            self.audit["persistent_max_directional"] = max(self.audit["persistent_max_directional"], len(valid))
            if len(valid) < 21:
                self.audit["persistent_direction_coverage_low"] += 1
                return None, None
            def rank(r):
                sign = 1 if r["breadth_direction"] == "BUY" else -1
                return (0 if r["symbol"] in INDEX_ORDER else 1,
                        INDEX_ORDER.get(r["symbol"], 99),
                        -sign*(r.get("breadth_change") or 0), r["symbol"])
            ranked = sorted(valid, key=rank)
            buys = [r["symbol"] for r in ranked if r["breadth_direction"] == "BUY"]
            sells = [r["symbol"] for r in ranked if r["breadth_direction"] == "SELL"]
        else:
            # Next-only mode counts fresh confirmed watches; ranks by
            # remaining underlying R/R, then stable symbol order.
            valid = [r for r in rows.values() if r.get("data_eligible")
                     and r.get("status") == "WATCH" and r.get("direction") in ("BUY", "SELL")]
            ranked = sorted(valid, key=lambda r: (-(r.get("reward_risk") or 0), r["symbol"]))
            buys = [r["symbol"] for r in ranked if r["direction"] == "BUY"]
            sells = [r["symbol"] for r in ranked if r["direction"] == "SELL"]
        return buys, sells

    def shortlist(self, rows, at):
        buys, sells = self._columns(rows, at)
        if buys is None:
            self.last_side, self.since, self.last_at = None, None, at
            return None, ()
        side, shortlist = majority_shortlist(buys, sells, threshold=self.threshold, top_n=self.top_n)
        self.audit["buy_majority" if side == "BUY" else "sell_majority" if side == "SELL"
                   else "tie" if len(buys)==len(sells) else "below_threshold"] += 1
        if side is None:
            self.last_side, self.since, self.last_at = None, None, at
            return None, ()
        if (side != self.last_side or self.last_at is None or at < self.last_at
                or at-self.last_at > MAX_AGE_MS):
            self.since = at
        self.last_side, self.last_at = side, at
        if at-self.since < self.persistence_ms:
            self.audit["persistence_wait"] += 1
            return None, ()
        return side, shortlist

    def entry_rows(self, rows, at):
        if self.mode == "baseline":
            return rows
        side, shortlist = self.shortlist(rows, at)
        allowed = set(shortlist)
        # Mask only admission, not underlying data or position protection.
        return {s: r if s in allowed and r.get("direction") == side
                else {**r, "status": "WAIT"} for s, r in rows.items()}


class MatrixPolicy(ConditionalPolicy):
    def __init__(self, capital, bps, sink, *, premium_gate=False, exit_mode="adaptive"):
        super().__init__("standalone_confirmed_5", capital, bps, sink)
        self.premium_gate = premium_gate
        self.exit_mode = exit_mode
        if exit_mode not in ("adaptive", "initial_only"):
            raise ValueError("unknown exit mode")

    def initial_protections(self, p):
        if self.exit_mode == "initial_only":
            from scripts.stepup_next_exit_ablation import protection
            return protection("initial_only", p.direction, p.underlying, p.stop, p.target,
                              p.premium, p.contract["lot_size"])
        return super().initial_protections(p)

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        if self.premium_gate and self.position is None and self.pending is None:
            gated = dict(rows)
            for sym, row in rows.items():
                if row.get("status") != "WATCH":
                    continue
                contract = contracts.get((sym, "CE" if row["direction"] == "BUY" else "PE"))
                if contract is None or not premium_confirmation(
                        (previous_options or {}).get(contract["key"]),
                        (options or {}).get(contract["key"]), contract, receipt):
                    gated[sym] = {**row, "status": "WAIT"}
                    self.audit["matrix_premium_rejected"] += 1
            rows = gated
        super().decide(rows, contracts, receipt, previous_options=previous_options, options=options)


def replay(day, capture, output, capital, bps, commit, *, filter_mode="baseline",
           threshold=50, top_n=5, persistence_seconds=0, premium_gate=False, exit_mode="adaptive"):
    book = SnapshotBook(day)
    selected, contracts, _ = read_expanded_universe(capture/"option-universe.json", book.day)
    events = []
    breadth = BreadthFilter(filter_mode, book.day, threshold=threshold, top_n=top_n,
                            persistence_seconds=persistence_seconds)
    policy = MatrixPolicy(capital, bps, lambda e: events.append({**e, "policy": LANE}),
                          premium_gate=premium_gate, exit_mode=exit_mode)
    counts = Counter()
    first = last = None
    previous_options = {}
    prior = -1
    with (capture/"paired.jsonl").open() as fh:
        for line in fh:
            record = json.loads(line)
            breadth.queue_source(record.get("source"))
            frame = record.get("kite")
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
            entry_request_rows = breadth.entry_rows(request_rows, ms(started))
            policy.check_intent(entry_request_rows, ms(started), "breadth_or_state_invalid_at_request")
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
            entry_rows = breadth.entry_rows(rows, ms(receipt))
            policy.receive(entry_request_rows, entry_rows, options, started, receipt)
            if receipt.time() < NO_ENTRY_AFTER:
                policy.decide(entry_rows, contracts, receipt, previous_options=previous_options, options=options)
            counts["filtered_watch_rows"] += sum(r["status"] == "WATCH" for r in entry_rows.values())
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
    return {"policy": LANE, "filter_mode": filter_mode, "breadth_audit": dict(breadth.audit),
            "strike_mode": "FROZEN_ATM_AT_CAPTURE_SELECTION",
            "threshold": threshold, "top_n": top_n, "persistence_seconds": persistence_seconds,
            "premium_gate": premium_gate, "exit_mode": exit_mode,
            "metrics": result, "frame_audit": dict(counts),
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


def run(day, capture, output, capital, commit, *, allow_unverified_legacy=False, filter_mode="baseline",
        threshold=50, top_n=5, persistence_seconds=0, premium_gate=False, exit_mode="adaptive"):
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
        results[str(bps)] = replay(day, capture, output, capital, bps, commit, filter_mode=filter_mode,
                                   threshold=threshold, top_n=top_n, persistence_seconds=persistence_seconds,
                                   premium_gate=premium_gate, exit_mode=exit_mode)
    if before != {p.name: digest(p) for p in paths}:
        raise ValueError("capture changed during replay")
    report = {"version": VERSION, "day": day, "source_commit": commit, "capital": capital,
              "evidence_sha256": before, "results": results, "live_execution": False,
              "capture_provenance": provenance, "filter_mode": filter_mode,
              "threshold": threshold, "top_n": top_n, "persistence_seconds": persistence_seconds,
              "premium_gate": premium_gate, "exit_mode": exit_mode,
              "strike_mode": "FROZEN_ATM_AT_CAPTURE_SELECTION",
              "dynamic_atm_verified": False,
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
    ap.add_argument("--filter-mode", choices=FILTER_MODES, default="baseline")
    ap.add_argument("--threshold", type=int, choices=(50,60,70,80), default=50)
    ap.add_argument("--top-n", type=int, choices=(1,3,5), default=5)
    ap.add_argument("--persistence-seconds", type=int, choices=(0,60,180,300), default=0)
    ap.add_argument("--premium-gate", action="store_true")
    ap.add_argument("--exit-mode", choices=("adaptive", "initial_only"), default="adaptive")
    a = ap.parse_args()
    run(a.day, a.capture.resolve(), a.output.resolve(), a.capital, a.commit,
        allow_unverified_legacy=a.allow_unverified_legacy, filter_mode=a.filter_mode,
        threshold=a.threshold, top_n=a.top_n, persistence_seconds=a.persistence_seconds,
        premium_gate=a.premium_gate, exit_mode=a.exit_mode)
