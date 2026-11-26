"""Chronological SuperTrend research. This module cannot promote a strategy.

All candidates and boundaries are specified before evaluation. Prior bars warm
indicators only; validation and holdout each begin flat with identical capital.
The holdout is not certified untouched across separate requests or researchers.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

import pandas as pd

from app.schemas.backtest import UnifiedWalkForwardRequest
from app.engines.backtest import unified_engine as engine
from app.engines.backtest.research_economics import summarize_holdout_family


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def run_supertrend_walk_forward(candles: list[dict], plan: UnifiedWalkForwardRequest, *,
                                data_source_label: str | None = None,
                                register_exposure=None) -> dict:
    plan = UnifiedWalkForwardRequest.model_validate(plan.model_dump())
    if not candles:
        raise ValueError("No historical bars for walk-forward")
    raw_times = pd.Series([row.get("timestamp", row.get("date")) for row in candles])
    clock = engine._exchange_clock(raw_times)
    if clock.isna().any() or clock.duplicated().any() or not clock.is_monotonic_increasing:
        raise ValueError("Walk-forward requires ordered unique timestamps")
    days = clock.dt.date.tolist()
    sessions = list(dict.fromkeys(days))
    first = {}
    for index, day in enumerate(days):
        first.setdefault(day, index)
    width = plan.warmup_sessions + plan.validation_sessions + plan.embargo_sessions + plan.holdout_sessions
    if len(sessions) < width * plan.folds:
        raise ValueError("Insufficient observed sessions for the requested disjoint folds")
    # Use explicit earliest disjoint folds; no tail selection based on outcomes.
    candidates = [(i, c.model_dump()) for i, c in enumerate(plan.candidates)]
    plan_hash = _digest(plan.model_dump(mode="json"))
    # Canonical provider-returned rows; provenance/completeness still not independently attested.
    data_hash = _digest(candles)
    results = []
    # Bound the repeated full-prefix replay cost before any computation.
    estimated_bar_evaluations = 0
    holdout_dates = []
    for fold in range(plan.folds):
        start = fold * width
        val_end = start + plan.warmup_sessions + plan.validation_sessions
        hold = val_end + plan.embargo_sessions
        end = hold + plan.holdout_sessions
        begin_index = first[sessions[start]]
        val_end_index = first[sessions[val_end]]
        end_index = first[sessions[end]] if end < len(sessions) else len(candles)
        estimated_bar_evaluations += len(candidates) * (val_end_index - begin_index) + end_index - begin_index
        holdout_dates.extend(d.isoformat() for d in sessions[hold:end])
    if estimated_bar_evaluations > 500_000:
        raise ValueError("Walk-forward replay exceeds research computation budget")
    if register_exposure is not None:
        register_exposure(plan_hash=plan_hash, data_hash=data_hash,
                          start=sessions[0].isoformat(), end=sessions[width * plan.folds - 1].isoformat(),
                          holdout_dates=holdout_dates)

    def run(candidate: dict, prefix_start: int, score_start: int, score_end: int):
        req = plan.replay.model_copy(update={"strategy_params": candidate})
        begin = first[sessions[prefix_start]]
        end = first[sessions[score_end]] if score_end < len(sessions) else len(candles)
        active = first[sessions[score_start]]
        if active - begin < max(50, candidate["period1"], candidate["period2"], engine._SIGNAL_WARMUP_BARS):
            raise ValueError("Insufficient indicator warmup bars")
        return engine.run_unified_backtest(
            candles[begin:end], req, data_source_label=data_source_label,
            evaluation_start=sessions[score_start])

    for fold in range(plan.folds):
        start = fold * width
        val = start + plan.warmup_sessions
        val_end = val + plan.validation_sessions
        hold = val_end + plan.embargo_sessions
        end = hold + plan.holdout_sessions
        validation = []
        for index, candidate in candidates:
            replay = run(candidate, start, val, val_end)
            validation.append({"candidate_index": index, "parameters": candidate,
                               "metrics": replay.metrics.model_dump(),
                               "funding_rejections": replay.funding_rejections,
                               "eligible": replay.metrics.total_trades >= plan.min_validation_trades})
        # Net P&L selection on validation only. Ties resolved by frozen grid order.
        eligible = [v for v in validation if v["eligible"]]
        winner = max(eligible, key=lambda v: (v["metrics"]["net_pnl_inr"], -v["candidate_index"])) if eligible else None
        report = None
        if winner is not None:
            report = run(winner["parameters"], start, hold, end).model_dump(mode="json")
        results.append({
            "fold": fold + 1,
            "warmup_sessions": [d.isoformat() for d in sessions[start:val]],
            "validation_sessions": [d.isoformat() for d in sessions[val:val_end]],
            "embargo_sessions": [d.isoformat() for d in sessions[val_end:hold]],
            "holdout_sessions": [d.isoformat() for d in sessions[hold:end]],
            "validation": validation,
            "selected_candidate_index": winner["candidate_index"] if winner is not None else None,
            "holdout": report,
        })
    selected_indices = [f["selected_candidate_index"] for f in results if f["selected_candidate_index"] is not None]
    selection_counts = {str(i): selected_indices.count(i) for i, _ in candidates}
    return {
        "scope": "research_only",
        "economic_diagnostics": summarize_holdout_family(results),
        "selection_counts": selection_counts,
        "selection_eligible_folds": len(selected_indices),
        "dominant_selection_fraction": (max(selection_counts.values()) / len(selected_indices)
                                        if selected_indices else None),
        "estimated_bar_evaluations": estimated_bar_evaluations,
        "promotion_authorized": False,
        "holdout_independence_attested": False,
        "selection_rule": "max_validation_net_pnl_then_grid_order",
        "plan_sha256": plan_hash,
        "dataset_sha256": data_hash,
        "candidate_count": len(candidates),
        "observed_sessions": len(sessions),
        "unused_trailing_sessions": len(sessions) - width * plan.folds,
        "data_source": data_source_label,
        "folds": results,
        "limitations": [
            "Observed sessions are not independently attested complete. Modelled execution is not live parity.",
            "Validation selection is subject to multiple testing; repeated requests may contaminate holdout.",
            "No statistical significance, independent economic acceptance, or live promotion is claimed.",
            "Each score window starts flat with identical capital; terminal liquidation is modelled.",
        ],
    }
