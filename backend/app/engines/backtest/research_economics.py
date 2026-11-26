"""Exploratory holdout economics; never authoritative promotion evidence.

The numerical reference floors mirror docs/evidence/PROMOTION_POLICY.md. Only
observed replay dates and modelled P&L are available here, not independently
complete sessions, actual fill costs, or an attested frozen trading identity.
"""
from __future__ import annotations

from datetime import date
import math

import numpy as np

from app.core.lane_promotion import MIN_SESSIONS, MIN_TRADES
from app.engines.backtest import unified_engine as engine


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Missing or nonfinite research economics")
    return float(value)


def _positive_sign_tail(wins: int, count: int) -> float | None:
    """Exact one-sided fair-coin tail, conditional on nonzero session signs."""
    if not count:
        return None
    return sum(math.comb(count, k) for k in range(wins, count + 1)) / 2**count


def _holm(pvalues: list[float | None]) -> list[float | None]:
    """Adjust the declared family; missing tests occupy slots at p=1."""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i] if pvalues[i] is not None else 1.0)
    adjusted = [None] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(order):
        p = pvalues[i]
        running = max(running, min(1.0, (len(order) - rank) * (p if p is not None else 1.0)))
        if p is not None:
            adjusted[i] = running
    return adjusted


def diagnose_fold(fold: dict) -> dict:
    out = {
        "fold": fold["fold"], "selected_candidate_index": fold["selected_candidate_index"],
        "evidence_class": "modelled_replay", "promotion_eligible": False,
        "status": "INCONCLUSIVE", "observed_sessions": len(fold["holdout_sessions"]),
        "completed_trades": None, "trade_day_clusters": None,
        "expectancy_inr": None, "expectancy_2x_modelled_fees_inr": None,
        "expectancy_3x_modelled_fees_inr": None, "expectancy_without_top_winners_inr": None,
        "day_cluster_bootstrap_lower_95_inr": None, "session_sign_p": None,
        "session_sign_p_holm": None, "drawdown_pct_of_initial_allocation": None,
        "reference_checks": {},
    }
    report = fold["holdout"]
    if report is None:
        out["reason"] = "NO_ELIGIBLE_VALIDATION_CANDIDATE"
        return out
    try:
        trades = report["trades"]
        if report.get("open_positions") or any(isinstance(trade, dict) and trade.get("exit_reason") == "END_OF_DATA"
                for trade in trades):
            out["reason"] = "UNRESOLVED_TERMINAL_REPLAY_EXPOSURE"
            return out
        days = fold["holdout_sessions"]
        if len(set(days)) != len(days) or any(date.fromisoformat(d).isoformat() != d for d in days):
            raise ValueError("Invalid holdout sessions")
        by_day = {d: [] for d in days}
        pnls, fees = [], []
        for trade in trades:
            day = engine._bar_date(trade["entry_time"])
            exit_day = engine._bar_date(trade["exit_time"])
            if day is None or exit_day != day or day.isoformat() not in by_day:
                raise ValueError("Trade outside intraday holdout")
            pnl, fee = _number(trade["net_pnl"]), _number(trade["friction_cost"])
            if fee < 0:
                raise ValueError("Negative modelled fees")
            pnls.append(pnl)
            fees.append(fee)
            by_day[day.isoformat()].append(pnl)
        if report["metrics"]["total_trades"] != len(pnls):
            raise ValueError("Trade count mismatch")
        initial = _number(report["starting_capital"])
        ending = _number(report["ending_capital"])
        if initial <= 0 or not math.isclose(math.fsum(pnls), ending-initial, abs_tol=0.011, rel_tol=0.0):
            raise ValueError("Inconsistent capital evidence")
        equity = report["equity_curve"]
        if not equity:
            raise ValueError("Missing modelled equity")
        equity_days = {engine._bar_date(p["timestamp"]).isoformat() for p in equity}
        if equity_days != set(days):
            raise ValueError("Equity dates do not match holdout")
        equity_values = np.asarray([initial, *[_number(p["equity"]) for p in equity]])
        if not math.isclose(equity_values[-1], ending, abs_tol=0.011, rel_tol=0.0):
            raise ValueError("Terminal equity mismatch")
        dd = float(np.max(np.maximum.accumulate(equity_values) - equity_values) / initial * 100)
        count = len(pnls)
        active = [values for values in by_day.values() if values]
        out.update(completed_trades=count, trade_day_clusters=len(active),
                   drawdown_pct_of_initial_allocation=dd)
        # A sign test measures the probability of a positive nonzero session,
        # not mean profitability. Inactive and break-even sessions are omitted
        # from that test, but still count as observed dates, not complete dates.
        day_totals = [math.fsum(values) for values in by_day.values()]
        nonzero = [p for p in day_totals if p != 0]
        out["session_sign_p"] = _positive_sign_tail(sum(p > 0 for p in nonzero), len(nonzero))
        if count:
            p, f = np.asarray(pnls), np.asarray(fees)
            out["expectancy_inr"] = float(p.mean())
            out["expectancy_2x_modelled_fees_inr"] = float((p-f).mean())
            out["expectancy_3x_modelled_fees_inr"] = float((p-2*f).mean())
            remove_n = max(3 if count >= MIN_TRADES else 1, math.ceil(count*0.01))
            removed = min(remove_n, int((p > 0).sum()))
            remaining = np.sort(p)[:count-removed]
            if len(remaining):
                out["expectancy_without_top_winners_inr"] = float(remaining.mean())
        # No IID-trade fallback. The sample floor is a reference policy floor,
        # not a proof that observed clusters are independent or complete.
        if len(active) >= MIN_SESSIONS and count >= MIN_TRADES:
            sums = np.asarray([math.fsum(v) for v in active])
            sizes = np.asarray([len(v) for v in active])
            indices = np.random.default_rng(42).integers(0, len(active), size=(2000, len(active)))
            means = sums[indices].sum(axis=1) / sizes[indices].sum(axis=1)
            out["day_cluster_bootstrap_lower_95_inr"] = float(np.percentile(means, 2.5))
        out["reference_checks"] = {
            "observed_sessions_ge_policy_floor": len(days) >= MIN_SESSIONS,
            "modelled_trades_ge_policy_floor": count >= MIN_TRADES,
            "trade_day_clusters_ge_policy_floor": len(active) >= MIN_SESSIONS,
            "modelled_drawdown_within_10pct_allocation": dd <= 10,
            **{k+"_positive": out[k] > 0 if out[k] is not None else None for k in (
                "expectancy_inr", "expectancy_2x_modelled_fees_inr",
                "expectancy_3x_modelled_fees_inr", "expectancy_without_top_winners_inr",
                "day_cluster_bootstrap_lower_95_inr")},
        }
        out["status"] = "RESEARCH_DIAGNOSTICS_ONLY"
        out["reason"] = "NO_AUTHORITATIVE_FORWARD_EVIDENCE"
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        out["reason"] = "UNREADABLE_OR_INCONSISTENT_MODELLED_ECONOMICS"
        # Never present a partly computed invalid sample as a valid test.
        for key in ("expectancy_inr", "expectancy_2x_modelled_fees_inr",
                    "expectancy_3x_modelled_fees_inr", "expectancy_without_top_winners_inr",
                    "day_cluster_bootstrap_lower_95_inr", "session_sign_p",
                    "drawdown_pct_of_initial_allocation", "completed_trades", "trade_day_clusters"):
            out[key] = None
        out["reference_checks"] = {}
    return out


def summarize_holdout_family(folds: list[dict]) -> dict:
    reports = [diagnose_fold(f) for f in folds]
    for report, adjusted in zip(reports, _holm([r["session_sign_p"] for r in reports])):
        report["session_sign_p_holm"] = adjusted
    return {
        "promotion_eligible": False,
        "authoritative_verdict": "INCONCLUSIVE",
        "policy_reference": {"complete_sessions": MIN_SESSIONS, "authoritative_trades": MIN_TRADES,
                             "max_drawdown_pct_of_allocation": 10},
        "tested_family_size": len(folds),
        "folds": reports,
        "limitations": [
            "Per-fold modelled economics only; distinct selected candidates are not pooled.",
            "Cost stress multiplies recorded modelled fees, not additional slippage or actual costs.",
            "Cluster bootstrap requires the reference floor; independent session clusters are not attested.",
            "Holm adjustment covers planned holdout folds only, not repeated research or external selection.",
            "Sign p-values assume independent nonzero session signs; not evidence of positive mean return.",
            "Quote coverage, complete sessions, frozen lane identity and unresolved broker exposure are unknown.",
        ],
    }
