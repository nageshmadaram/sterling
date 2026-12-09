"""Compare independent recorded price observations with the paired PHP snapshots.

Never use PHP signals to seed, select, or correct a replay. This script is
research only. Compare information available by each reference response clock;
the PHP clock is an observed label, not assumed to be the exchange event time.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, time, timedelta
import json
from pathlib import Path
import re

from app.engines.stepup import STEPUP_UNIVERSE_42, StepUpLadderEngine, project_row
from app.services import stepup_signals as service

POLICIES = (0, 20, 60)
CADENCES_SECONDS = (5, 10, 15, 30)
MAX_SAMPLE_AGE_MS = 10_000
FIELDS = ("direction", "entry", "exit", "stoploss")
CLOCK_SUFFIX = re.compile(r"\s+at:\d{2}:\d{2}:\d{2}$")


def parse_clock(raw):
    dt = service._parse_ts(raw)
    if dt is None:
        raise ValueError("Missing observation clock")
    return dt


def ref_core(row):
    return tuple(row.get(k) for k in FIELDS)


def ref_status(row):
    cells = row.get("raw_cells")
    if isinstance(cells, list) and len(cells) == 8:
        return " ".join(str(cells[7]).split())
    return None


def canonical_status(status):
    if not status:
        return None
    # Separate embedded time from the substantive status/trigger price.
    return CLOCK_SUFFIX.sub("", " ".join(status.split()))


def fingerprint(row):
    return (ref_core(row), row.get("signal_time"), ref_status(row))


def load_ticker_events(path, day, stats):
    if path is None:
        return
    previous = -1
    seen_ids = set()
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                stats["invalid_tape_rows"] += 1
                continue
            if not isinstance(r, dict) or r.get("kind") != "tick":
                continue
            if r.get("schema") != 3 or r.get("source") != "ticker":
                stats["tape_rows_without_ticker_receipt"] += 1
                continue
            received = r.get("received_ms")
            ts = r.get("ts_s")
            sym = r.get("sym")
            observation_id = r.get("observation_id")
            if (type(received) is not int or type(ts) is not int
                    or received < ts * 1000 or sym not in STEPUP_UNIVERSE_42
                    or not isinstance(observation_id, str) or not observation_id
                    or not service._valid_price(r.get("ltp"))):
                stats["invalid_tape_rows"] += 1
                continue
            if observation_id in seen_ids:
                stats["duplicate_tape_ids"] += 1
                continue
            seen_ids.add(observation_id)
            try:
                d = datetime.fromtimestamp(ts, service.IST)
                receipt = datetime.fromtimestamp(received / 1000, service.IST)
            except (ValueError, OSError, OverflowError):
                stats["invalid_tape_rows"] += 1
                continue
            if d.date().isoformat() != day or receipt.date().isoformat() != day or d.strftime("%H:%M:%S") != r.get("hms"):
                stats["wrong_session_tape_rows"] += 1
                continue
            if received < previous:
                stats["out_of_order_tape_receipts"] += 1
                continue
            previous = received
            stats["ticker_events"] += 1
            yield (received, sym, ts, r["hms"], float(r["ltp"]), r.get("open"), "ticker")


class Replay:
    def __init__(self, day, delay):
        self.day = day
        self.delay = delay
        self.engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
        self.opens = {}
        self.last_prices = {}
        self.last_receipts = {}
        self.stats = Counter()
        start = datetime.fromisoformat(day + "T09:15:00+05:30")
        self.seed_epoch = int((start + timedelta(seconds=delay)).timestamp())

    def observe(self, event):
        received, sym, epoch, hms, price, opening, kind = event
        if epoch < self.seed_epoch:
            return
        if service._valid_price(opening):
            previous_open = self.opens.setdefault(sym, float(opening))
            if previous_open != float(opening):
                self.stats["opening_conflicts"] += 1
                state = self.engine.get_state(sym)
                if state is not None:
                    state.active = False
                return
        if sym not in self.opens:
            self.stats["missing_open"] += 1
            return
        state = self.engine.get_state(sym)
        if state is not None:
            if hms < state.last_ts or (kind == "quote" and hms == state.last_ts):
                self.stats["stale_or_equal_quote"] += 1
                return
            if received < self.last_receipts.get(sym, -1):
                self.stats["out_of_order_receipt"] += 1
                return
        if hms > "15:30:00" and (state is None or not state.last_ts or state.last_ts < "15:29:00"):
            self.stats["closing_gap"] += 1
            return
        if state is None:
            self.engine.seed_from_open_bar(
                symbol=sym, session_date=self.day, session_open=self.opens[sym],
                bar0_close=price, ts=hms)
        else:
            self.engine.on_tick(symbol=sym, session_date=self.day,
                                session_open=self.opens[sym], ltp=price, ts=hms)
        self.last_prices[sym] = price
        self.last_receipts[sym] = received
        self.stats["observations"] += 1


class CadenceReplay(Replay):
    """Fixed-grid, ticker-only last-observation sampler.

    Grid buckets are predetermined, half-open and receipt-clock aligned:
    [boundary - cadence, boundary). Events exactly on a boundary belong
    to the next bucket. No PHP timestamps, direction or prices are inputs.
    Missing buckets do not create synthetic ticks.
    """

    def __init__(self, day, delay, cadence_seconds):
        super().__init__(day, delay)
        if cadence_seconds not in CADENCES_SECONDS:
            raise ValueError("unregistered cadence")
        self.interval_ms = cadence_seconds * 1000
        self.boundary = None
        self.pending = {}
        self.last_event_receipt = -1

    def observe(self, event):
        received, sym, epoch, hms, price, opening, kind = event
        if kind != "ticker":
            return
        if received < self.last_event_receipt:
            raise ValueError("nonmonotonic cadence input")
        self.last_event_receipt = received
        if epoch < self.seed_epoch:
            return
        self.flush_through(received)
        if self.boundary is None:
            self.boundary = (received // self.interval_ms + 1) * self.interval_ms
        # A later receipt with an older exchange clock is not a new observation.
        if received - epoch * 1000 > MAX_SAMPLE_AGE_MS:
            self.stats["stale_input_ticks"] += 1
            return
        prior = self.pending.get(sym)
        if prior is not None and epoch < prior[2]:
            self.stats["out_of_order_bucket_ticks"] += 1
            return
        self.pending[sym] = event

    def flush_through(self, receipt):
        if self.boundary is None or self.boundary > receipt:
            return
        boundary = self.boundary
        for event in self.pending.values():
            if boundary - event[2] * 1000 > MAX_SAMPLE_AGE_MS:
                self.stats["stale_grid_samples"] += 1
                continue
            # Apply only after the predetermined boundary is reached.
            # Preserve the actual exchange timestamp; this is not a claimed
            # publisher trigger timestamp.
            super().observe(event)
            self.stats["grid_samples"] += 1
        self.pending.clear()
        self.boundary = (receipt // self.interval_ms + 1) * self.interval_ms


def quote_events(pair, day, stats):
    kite = pair.get("kite")
    if not isinstance(kite, dict):
        return []
    receipt = parse_clock(kite.get("response_received"))
    if receipt.date().isoformat() != day:
        return []
    ms = int(receipt.timestamp() * 1000)
    out = []
    for sym, q in kite.get("rows", {}).items():
        if sym not in STEPUP_UNIVERSE_42 or not isinstance(q, dict):
            continue
        try:
            hms, ts, _, _ = service._extract_quote_timing(q, day, "")
            price = q.get("last_price")
            if ts * 1000 > ms or not service._valid_price(price):
                raise ValueError("Invalid quote")
            out.append((ms, sym, ts, hms, float(price), (q.get("ohlc") or {}).get("open"), "quote"))
        except (ValueError, TypeError, AttributeError):
            stats["invalid_quote_rows"] += 1
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paired", type=Path, required=True)
    ap.add_argument("--day", required=True)
    ap.add_argument("--tape", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    day = args.day
    date = datetime.fromisoformat(day).date()
    stats = Counter()
    models = {f"quote_seed_{d}": Replay(day, d) for d in POLICIES}
    if args.tape:
        models.update({f"ticker_quote_seed_{d}": Replay(day, d) for d in POLICIES})
        models.update({f"ticker_only_seed_{d}": Replay(day, d) for d in POLICIES})
        models.update({f"grid_{c}s_seed_{d}": CadenceReplay(day, d, c)
                       for c in CADENCES_SECONDS for d in POLICIES})
    scores = {key: Counter() for key in models}
    last = {key: {} for key in models}
    baseline, session_confirmed, last_ref = {}, set(), {}
    pending_quotes = []
    tape = iter(load_ticker_events(args.tape, day, stats))
    next_tick = next(tape, None)
    last_ref_receipt = -1

    def consume(received):
        nonlocal next_tick, pending_quotes
        eligible = [e for e in pending_quotes if e[0] <= received]
        pending_quotes = [e for e in pending_quotes if e[0] > received]
        eligible.sort(key=lambda e: e[0])
        i = 0
        # Merge genuine receipt order. No inferred high/low path.
        while next_tick is not None and next_tick[0] <= received or i < len(eligible):
            if next_tick is not None and next_tick[0] <= received and (i == len(eligible) or next_tick[0] <= eligible[i][0]):
                event = next_tick
                next_tick = next(tape, None)
            else:
                event = eligible[i]
                i += 1
            for key, model in models.items():
                if (event[-1] == "quote" and (key.startswith("quote_") or key.startswith("ticker_quote_"))
                        or event[-1] == "ticker" and (key.startswith("ticker_") or key.startswith("grid_"))):
                    model.observe(event)
        for model in models.values():
            if isinstance(model, CadenceReplay):
                model.flush_through(received)

    args.output.mkdir(parents=True, exist_ok=True)
    with args.paired.open(encoding="utf-8") as f, (args.output / "transitions.jsonl").open("x", encoding="utf-8") as events:
        for line in f:
            pair = json.loads(line)
            source = pair.get("source")
            pending_quotes.extend(quote_events(pair, day, stats))
            if not isinstance(source, dict) or not source.get("complete"):
                stats["incomplete_source_pairs"] += 1
                continue
            observed = parse_clock(source.get("response_received"))
            if observed.date() != date:
                stats["wrong_session_pairs"] += 1
                continue
            received = int(observed.timestamp() * 1000)
            if received < last_ref_receipt:
                raise ValueError("Nonmonotonic source receipt clock")
            last_ref_receipt = received
            consume(received)
            rows = source["rows"]
            stats["complete_reference_pairs"] += 1
            if observed.time() < time(9, 15):
                baseline.update({s: fingerprint(r) for s,r in rows.items()})
                continue
            for sym in STEPUP_UNIVERSE_42:
                ref = rows.get(sym)
                if ref is None:
                    continue
                fp = fingerprint(ref)
                if sym in baseline and fp != baseline[sym]:
                    session_confirmed.add(sym)
                # No proven source date in HTML. Exclude rows until they
                # differ from the observed previous-session baseline.
                if sym not in session_confirmed:
                    stats["source_session_unconfirmed_rows"] += 1
                    continue
                transition = fp != last_ref.get(sym)
                last_ref[sym] = fp
                for key, model in models.items():
                    tally = scores[key]
                    tally["reference_rows"] += 1
                    state = model.engine.get_state(sym)
                    if state is None or not state.active:
                        tally["unavailable"] += 1
                        last[key][sym] = {"symbol": sym, "available": False}
                        continue
                    row = project_row(sym, state)
                    core_match = ref_core(ref) == ref_core(row)
                    price_match = ref.get("ltp") == model.last_prices.get(sym)
                    exact_time = ref.get("signal_time") == row.get("signal_time")
                    status_match = ref_status(ref) == row.get("last_signal")
                    trigger_match = canonical_status(ref_status(ref)) == canonical_status(row.get("last_signal"))
                    tally["available"] += 1
                    tally["core_matches"] += int(core_match)
                    observation_age = received - model.last_receipts.get(sym, -1)
                    fresh = 0 <= observation_age <= MAX_SAMPLE_AGE_MS
                    regular = time(9, 15) <= observed.time() < time(15, 30)
                    tally["regular_reference_available"] += int(regular)
                    tally["regular_core_matches"] += int(regular and core_match)
                    tally["regular_fresh_available"] += int(regular and fresh)
                    tally["regular_fresh_core_matches"] += int(regular and fresh and core_match)
                    tally["post_close_available"] += int(not regular)
                    tally["post_close_core_matches"] += int(not regular and core_match)
                    tally["same_ltp_rows"] += int(price_match)
                    tally["same_ltp_core_matches"] += int(price_match and core_match)
                    tally["exact_time_matches"] += int(exact_time)
                    tally["exact_status_matches"] += int(status_match)
                    tally["status_excluding_embedded_clock_matches"] += int(trigger_match)
                    tally["all_three_matches"] += int(core_match and exact_time and status_match)
                    out = {
                        "symbol": sym, "available": True,
                        "reference_core": ref_core(ref), "replay_core": ref_core(row),
                        "reference_time": ref.get("signal_time"), "replay_time": row.get("signal_time"),
                        "reference_status": ref_status(ref), "replay_status": row.get("last_signal"),
                        "reference_ltp": ref.get("ltp"), "replay_ltp": model.last_prices.get(sym),
                        "core_match": core_match, "exact_time_match": exact_time,
                        "exact_status_match": status_match, "same_ltp": price_match,
                        "reference_observed_at": observed.isoformat(),
                        "replay_observation_age_ms": observation_age,
                        "regular_session": regular,
                    }
                    last[key][sym] = out
                    if transition:
                        events.write(json.dumps({"policy": key, **out}, allow_nan=False) + "\n")

    report = {"day": day, "capture": dict(stats), "premarket_baseline_symbols": len(baseline),
              "source_session_confirmed_symbols": len(session_confirmed),
              "policies": {}, "cadences_seconds": list(CADENCES_SECONDS),
              "seed_delays_seconds": list(POLICIES),
              "grid_policy": "Fixed receipt buckets; latest observed ticker before boundary; max age 10s; no PHP input. Labels retain actual ticker time.",
              "qualification":
              "Independent observed-price proxy; source session inferred from changed premarket baseline. "
              "Receipt-aligned snapshots do not establish publisher evaluation cadence or exact exchange trigger time. "
              "Policy selection on this session requires another held-out session."}
    for key, model in models.items():
        rows = list(last[key].values())
        final = sum(r.get("core_match") is True for r in rows)
        report["policies"][key] = {
            "scores": dict(scores[key]), "observations": dict(model.stats),
            "final_core_matches": final, "final_total": 42,
            "final_available": sum(r.get("available") is True for r in rows),
            "final_core_pct": round(final / 42 * 100, 2),
            "final_mismatches": [s for s in STEPUP_UNIVERSE_42 if not last[key].get(s, {}).get("core_match")],
            "final_rows": rows,
        }
    with (args.output / "report.json").open("x", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, allow_nan=False)
    print(json.dumps({**report, "policies": {
        key: {k:v for k,v in value.items() if k != "final_rows"}
        for key,value in report["policies"].items()}}, indent=2))


if __name__ == "__main__":
    main()
