#!/usr/bin/env python3
"""Read-only operator report of actual Apex emissions and quote observations.

Run from backend with PYTHONPATH pointing to the deployed backend. Never
contacts a broker, writes a database, or treats a quote as an executed fill.
"""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.core.runtime_env import load_sterling_env
load_sterling_env()
from app.core.state_paths import state_path
from app.services import db
from app.services.snapback_costs_v2 import statutory_charges_v2, COST_SCHEDULE_VERSION_V2
from app.services.exchanges.kite.accounts import is_sim_account
from app.engines.apex.research_view import scope_key

IST = ZoneInfo("Asia/Kolkata")


def readonly(path):
    conn = sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=ro",
                           uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    return conn


def clock(value):
    return datetime.fromtimestamp(value / 1000, IST).isoformat() if value is not None else None


def emit(label, value):
    print(label, json.dumps(value, sort_keys=True, default=str, allow_nan=False))


def cost_reference(row, exit_price, day, slippage):
    """One buy and one sell, estimated from the repo's versioned fee model.

    Worst-depth quote prices already include displayed execution friction.
    Only the explicitly selected extra per-leg slippage is added. No fill
    certainty, order latency, taxes on profits, or fee verification is implied.
    """
    if day < date(2026, 4, 1):
        return None
    # Apex's stock-option scanner admits only NFO-OPT. Old records predate
    # the explicit exchange field; do not infer other venues from symbols.
    if row.get("exchange", "NFO") != "NFO" or row.get("side") not in ("CE", "PE"):
        return None
    if exit_price is None or type(row.get("lot_size")) is not int or row["lot_size"] <= 0:
        return None
    qty = row["lot_size"]
    entry = Decimal(row["entry"]) + slippage
    exit_px = Decimal(exit_price) - slippage
    if not entry.is_finite() or not exit_px.is_finite() or entry <= 0 or exit_px <= 0:
        return None
    fee = Decimal(0)
    for side, px in (("BUY", entry), ("SELL", exit_px)):
        charge = statutory_charges_v2(exchange="NFO", segment="OPTIONS",
                                      side=side, price=float(px), quantity=qty)
        fee += Decimal(str(charge["total"]))
    money = Decimal("0.01")
    fee = fee.quantize(money, rounding=ROUND_HALF_UP)
    gross = ((exit_px - entry) * qty).quantize(money, rounding=ROUND_HALF_UP)
    return {"model": COST_SCHEDULE_VERSION_V2, "gross_inr": gross,
            "estimated_charges_inr": fee, "net_inr": gross - fee,
            "entry_capital_inr": (entry * qty).quantize(money, rounding=ROUND_HALF_UP),
            "extra_slippage_points_per_leg": slippage}


def observed_excursions(row):
    """Observed bid excursion relative to conservative entry, not complete-path risk."""
    try:
        entry = Decimal(row["entry"])
        low = Decimal(row["min_observed_bid"])
        high = Decimal(row["max_observed_bid"])
        if not all(v.is_finite() and v > 0 for v in (entry, low, high)) or low > high:
            return None
        return max(Decimal(0), entry - low), max(Decimal(0), high - entry)
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None


def summarize(rows, now_ms, cost, day, slippage):
    states, levels, cohorts, classes = Counter(), Counter(), Counter(), Counter()
    gross = Decimal(0)
    policy_results = {}
    confirmation_groups = {}
    latency_groups = Counter()
    trail_classes = Counter()
    trail_gross = Decimal(0)
    paired_count = 0
    paired_fixed = paired_trail = Decimal(0)
    modeled = {}
    instrument_coverage = {}
    coverage_ends = Counter()
    for row in rows:
        state = row.get("outcome_state", "UNKNOWN")
        reached = row.get("target_reached")
        cohort = row.get("outcome_evidence_version", 1)
        states[state] += 1
        cohorts[str(cohort)] += 1
        for level in range(1, 5):
            if type(reached) is int and reached >= level:
                levels[str(level)] += 1
        ref = None
        fixed_exit = None
        targets = row.get("targets") or []
        if type(reached) is int and reached >= 1 and targets:
            category = "T1_OBSERVED"
            fixed_exit = targets[0]
            ref = (Decimal(targets[0]) - Decimal(row["entry"])) * row["lot_size"]
        elif reached == 0 and state == "STOP_OBSERVED" and row.get("exit_reference") is not None:
            category = "STOP_BEFORE_T1"
            fixed_exit = row["exit_reference"]
            ref = (Decimal(row["exit_reference"]) - Decimal(row["entry"])) * row["lot_size"]
        elif state == "OBSERVING":
            last = row.get("last_quote_ms", row["timestamp_ms"])
            category = "OBSERVING_STALE_OR_UNFINALIZED" if now_ms - last > 5000 else "OBSERVING"
        else:
            category = "UNRESOLVED"
        classes[category] += 1
        policy = row.get("signal_policy") or "LEGACY_UNVERSIONED"
        bucket = policy_results.setdefault(policy, {"total": 0, "classes": Counter(),
                                                     "resolved": 0, "gross_reference": Decimal(0)})
        bucket["total"] += 1
        bucket["classes"][category] += 1
        if ref is not None:
            gross += ref
            bucket["resolved"] += 1
            bucket["gross_reference"] += ref
        shadow = row.get("entry_confirmation_shadow") or {}
        passed = shadow.get("passed")
        group = ("PASS" if passed is True else "FAIL" if passed is False else "UNKNOWN")
        key = (policy, shadow.get("policy") or "NO_EVIDENCE", group)
        cb = confirmation_groups.setdefault(key, {"total": 0, "classes": Counter(),
                                                   "resolved": 0, "gross": Decimal(0),
                                                   "rapid_stops_20s": 0})
        cb["total"] += 1
        cb["classes"][category] += 1
        if ref is not None:
            cb["resolved"] += 1
            cb["gross"] += ref
        if category == "STOP_BEFORE_T1" and row.get("outcome_at_ms") is not None:
            elapsed = row["outcome_at_ms"] - row["timestamp_ms"]
            if 0 <= elapsed <= 20000:
                cb["rapid_stops_20s"] += 1
        trail = row.get("trailing_reference") or {}
        trail_state = trail.get("state", "NO_TRAILING_EVIDENCE")
        trail_classes[trail_state] += 1
        trail_ref = None
        if trail_state in ("TRAIL_STOP_OBSERVED", "INITIAL_STOP_OBSERVED", "T4_CAP_OBSERVED") and trail.get("exit_reference") is not None:
            trail_ref = (Decimal(trail["exit_reference"]) - Decimal(row["entry"])) * row["lot_size"]
            trail_gross += trail_ref
            if ref is not None:
                paired_count += 1
                paired_fixed += ref
                paired_trail += trail_ref
        latency = row.get("entry_latency_reference") or {}
        latency_state = latency.get("state", "NO_EVIDENCE")
        latency_groups[(policy, latency_state)] += 1
        coverage_reason = row.get("coverage_end_reason") or (
            "UNSPECIFIED_INTERRUPTION" if state == "COVERAGE_INTERRUPTED" else "NOT_RECORDED")
        if state == "COVERAGE_INTERRUPTED":
            coverage_ends[coverage_reason] += 1
        instrument_key = (str(row.get("symbol") or "UNKNOWN"), str(row.get("expiry") or "UNKNOWN"))
        ic = instrument_coverage.setdefault(instrument_key, {
            "total": 0, "classes": Counter(), "coverage_end_reasons": Counter(),
            "entry_latency": Counter(), "confirmation": Counter(),
            "observed_excursion_count": 0, "max_adverse": Decimal(0),
            "max_favorable": Decimal(0)})
        ic["total"] += 1
        ic["classes"][category] += 1
        ic["entry_latency"][latency_state] += 1
        ic["confirmation"][group] += 1
        if state == "COVERAGE_INTERRUPTED":
            ic["coverage_end_reasons"][coverage_reason] += 1
        excursion = observed_excursions(row)
        if excursion is not None:
            adverse, favorable = excursion
            ic["observed_excursion_count"] += 1
            ic["max_adverse"] = max(ic["max_adverse"], adverse)
            ic["max_favorable"] = max(ic["max_favorable"], favorable)
        cb.setdefault("entry_latency", Counter())[latency_state] += 1
        fixed_cost = cost_reference(row, fixed_exit, day, slippage)
        trail_cost = cost_reference(row, trail.get("exit_reference") if trail_ref is not None else None,
                                    day, slippage)
        planned_t1 = cost_reference(row, targets[0] if targets else row.get("target"), day, slippage)
        planned_stop = cost_reference(row, row.get("stop"), day, slippage)
        for label, estimate in (("FIXED_T1", fixed_cost), ("TRAILING", trail_cost)):
            key = (policy, group, label)
            acc = modeled.setdefault(key, {"total_signals": 0, "priced": 0, "positive": 0,
                                           "gross": Decimal(0), "fees": Decimal(0), "net": Decimal(0)})
            acc["total_signals"] += 1
            if estimate is not None:
                acc["priced"] += 1
                acc["positive"] += int(estimate["net_inr"] > 0)
                acc["gross"] += estimate["gross_inr"]
                acc["fees"] += estimate["estimated_charges_inr"]
                acc["net"] += estimate["net_inr"]
        emit("SIGNAL", {key: row.get(key) for key in (
            "underlying", "symbol", "side", "lot_size", "strike", "expiry", "entry",
            "stop", "targets", "target_reached", "outcome_state", "exit_reference",
            "target_first_observed_ms", "min_observed_bid", "max_observed_bid",
            "coverage_end_reason", "outcome_evidence_version", "signal_policy",
            "entry_bid", "entry_buy_vwap", "entry_sell_vwap", "entry_worst_spread",
            "entry_stop_buffer", "entry_history_span_ms", "entry_latest_leg_ms",
            "entry_first_leg_velocity", "entry_acceleration", "entry_directional_stock_return",
            "entry_volume_delta", "entry_bid_change", "entry_two_rising_legs", "trailing_reference",
            "entry_stock_continuation", "entry_confirmation_shadow", "entry_latency_reference"
        )} | {"time_ist": clock(row["timestamp_ms"]), "outcome_time_ist": clock(row.get("outcome_at_ms")),
              "class": category, "hypothetical_one_lot_T1_gross_inr": ref,
              "hypothetical_one_lot_trailing_gross_inr": trail_ref,
              "fixed_cost_reference": fixed_cost, "trailing_cost_reference": trail_cost,
              "planned_t1_cost_reference_not_outcome": planned_t1,
              "planned_stop_cost_reference_not_outcome": planned_stop})
    resolved = classes["T1_OBSERVED"] + classes["STOP_BEFORE_T1"]
    result = {
        "total_signals": len(rows), "observed_targets": {str(i): levels[str(i)] for i in range(1, 5)},
        "outcome_states": dict(states), "outcome_classes": dict(classes),
        "evidence_versions": dict(cohorts), "coverage_interruption_reasons": dict(coverage_ends),
        "resolved_reference_count": resolved,
        "unresolved_count": len(rows) - resolved,
        "gross_reference_inr_resolved_only": gross if resolved else None,
        "actual_fills_and_realized_pnl": "UNKNOWN"
    }
    if cost is not None and resolved:
        result["illustrative_flat_round_trip_cost_inr"] = cost
        result["illustrative_net_reference_inr_resolved_only"] = gross - cost * resolved
    emit("SUMMARY", result)
    for (symbol, expiry), bucket in sorted(instrument_coverage.items()):
        classes_for_instrument = bucket["classes"]
        resolved_for_instrument = classes_for_instrument["T1_OBSERVED"] + classes_for_instrument["STOP_BEFORE_T1"]
        n = bucket["observed_excursion_count"]
        emit("INSTRUMENT_COVERAGE", {
            "symbol": symbol, "expiry": expiry, "signals": bucket["total"],
            "outcome_classes": dict(classes_for_instrument),
            "resolved": resolved_for_instrument,
            "unresolved": bucket["total"] - resolved_for_instrument,
            "coverage_interruption_reasons": dict(bucket["coverage_end_reasons"]),
            "entry_latency": dict(bucket["entry_latency"]),
            "confirmation": dict(bucket["confirmation"]),
            "observed_excursion_samples": n,
            "max_observed_adverse_points": bucket["max_adverse"] if n else None,
            "max_observed_favorable_points": bucket["max_favorable"] if n else None,
            "warning": "Observed bid extrema only; censored paths can understate excursions."
        })
    for (policy, state), count in sorted(latency_groups.items()):
        emit("ENTRY_LATENCY_COHORT", {"entry_policy": policy, "state": state, "count": count,
                                     "warning": "Delayed quote price support only; not fillability or measured latency."})
    emit("TRAILING_COMPARISON", {
        "states": dict(trail_classes),
        "resolved_trailing": sum(trail_classes[k] for k in
                                 ("TRAIL_STOP_OBSERVED", "INITIAL_STOP_OBSERVED", "T4_CAP_OBSERVED")),
        "gross_trailing_reference_inr": trail_gross if any(
            trail_classes[k] for k in ("TRAIL_STOP_OBSERVED", "INITIAL_STOP_OBSERVED", "T4_CAP_OBSERVED")) else None,
        "paired_count": paired_count,
        "paired_fixed_t1_gross_inr": paired_fixed if paired_count else None,
        "paired_trailing_gross_inr": paired_trail if paired_count else None,
        "paired_difference_inr": paired_trail - paired_fixed if paired_count else None,
        "selection_warning": "Paired resolved subset only; excludes censored outcomes; not actual P&L."
    })
    for (policy, group, exit_policy), acc in sorted(modeled.items()):
        priced = acc["priced"]
        emit("COST_COHORT", {"entry_policy": policy, "confirmation": group,
                             "exit_policy": exit_policy, "total_signals": acc["total_signals"],
                             "priced_resolved": priced,
                             "unpriced_or_unresolved": acc["total_signals"] - priced,
                             "positive_net_references": acc["positive"] if priced else None,
                             "gross_inr_resolved_only": acc["gross"] if priced else None,
                             "estimated_charges_inr_resolved_only": acc["fees"] if priced else None,
                             "net_inr_resolved_only": acc["net"] if priced else None,
                             "cost_schedule": COST_SCHEDULE_VERSION_V2,
                             "extra_slippage_points_per_leg": slippage,
                             "warning": "Model estimate, not broker contract-note reconciliation."})
    for (policy, shadow_policy, group), bucket in sorted(confirmation_groups.items()):
        result = {"entry_policy": policy, "shadow_policy": shadow_policy, "group": group,
                  "total": bucket["total"], "classes": dict(bucket["classes"]),
                  "resolved": bucket["resolved"],
                  "unresolved": bucket["total"] - bucket["resolved"],
                  "rapid_stops_within_20_seconds": bucket["rapid_stops_20s"],
                  "entry_latency": dict(bucket.get("entry_latency", {})),
                  "gross_reference_inr_resolved_only": bucket["gross"] if bucket["resolved"] else None}
        if cost is not None and bucket["resolved"]:
            result["illustrative_net_reference_inr_resolved_only"] = bucket["gross"] - cost * bucket["resolved"]
        emit("ENTRY_CONFIRMATION_COHORT", result)
    for policy, bucket in sorted(policy_results.items()):
        emit("POLICY_COHORT", {"policy": policy, "total": bucket["total"],
                               "classes": dict(bucket["classes"]),
                               "resolved": bucket["resolved"],
                               "gross_reference_inr_resolved_only":
                                   bucket["gross_reference"] if bucket["resolved"] else None})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    parser.add_argument("--illustrative-cost", type=Decimal, default=None,
                        help="Optional assumed INR round-trip cost per one-lot reference, not actual fees.")
    parser.add_argument("--slippage-per-leg", type=Decimal, default=Decimal("0"),
                        help="Extra adverse points per buy and sell beyond the displayed depth reference.")
    args = parser.parse_args()
    if not args.slippage_per_leg.is_finite() or args.slippage_per_leg < 0:
        parser.error("slippage must be finite and nonnegative")
    if args.illustrative_cost is not None and (
            not args.illustrative_cost.is_finite() or args.illustrative_cost < 0):
        parser.error("illustrative cost must be finite and nonnegative")
    now_ms = int(datetime.now(IST).timestamp() * 1000)
    day = args.date.isoformat()
    with closing(readonly(db._DB_PATH)) as accounts:
        registry = accounts.execute("""
            SELECT a.id,a.user_id,a.is_paper,a.is_active,u.is_active AS owner_active
            FROM kite_accounts a JOIN users u ON a.user_id=u.id ORDER BY a.id
        """).fetchall()
    real = [r for r in registry if not r["is_paper"] and not is_sim_account(
        SimpleNamespace(id=r["id"], user_id=r["user_id"]))]
    with closing(readonly(state_path("data/apex-signals.sqlite3"))) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "apex_signals" not in tables:
            raise SystemExit("Apex signal ledger unavailable; coverage unknown")
        for i, acct in enumerate(real, 1):
            if not acct["owner_active"]:
                continue
            scope = scope_key(acct["user_id"], acct["id"])
            print(f"ACCOUNT {i} DATE {day} ACTIVE {bool(acct['is_active'])}")
            if "apex_signal_progress" in tables:
                records = conn.execute("""
                    SELECT s.payload AS original,p.payload AS progress FROM apex_signals s
                    LEFT JOIN apex_signal_progress p ON p.scope=s.scope AND p.signal_id=s.signal_id
                    WHERE s.scope=? AND s.session_date=? ORDER BY s.timestamp_ms,s.signal_id
                """, (scope, day)).fetchall()
            else:
                records = conn.execute("""
                    SELECT payload AS original,NULL AS progress FROM apex_signals
                    WHERE scope=? AND session_date=? ORDER BY timestamp_ms,signal_id
                """, (scope, day)).fetchall()
            rows = [{**json.loads(r["original"]), **json.loads(r["progress"] or "{}")} for r in records]
            summarize(rows, now_ms, args.illustrative_cost, args.date, args.slippage_per_leg)
            if "apex_session_runs" not in tables:
                print("COVERAGE UNKNOWN")
                continue
            runs = conn.execute("""
                SELECT updated_ms,payload FROM apex_session_runs
                WHERE scope=? AND session_date=? ORDER BY updated_ms,run_id
            """, (scope, day)).fetchall()
            if not runs:
                print("COVERAGE UNKNOWN")
            for j, run in enumerate(runs, 1):
                p = json.loads(run["payload"])
                emit("RUN", {"run": j, "updated_ist": clock(run["updated_ms"]),
                             **{k: p.get(k) for k in ("phase", "reason", "frames",
                                 "rejected", "stocks", "contracts", "diagnostics")}})
    print("Quote reference only; no actual fills, no realized P&L, no complete-session or profitability claim.")
    print("No broker calls, orders, database writes or service changes.")


if __name__ == "__main__":
    main()
