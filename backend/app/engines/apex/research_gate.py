"""Offline calibration and economic admission experiment; never an order gate.

A fixed threshold, holdout date and execution scenario must be declared
before examining the holdout. Target observation is not profitable execution.
This evaluates original signal cohorts, not a counterfactual portfolio.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from contextlib import closing
import json

from .experiment import require_same

from .calibration import Trial as LabelTrial
from .dataset import ResearchRow
from .labels import Mark, first_passage
from .model_comparison import compare_option_side
from .policy_comparison import Path, Scenario, _trial
from .replay_paths import journal_paths


@dataclass(frozen=True)
class Specification:
    test_start: date
    probability_floor: Decimal
    min_train_sessions: int
    min_test_sessions: int
    min_train_known: int
    min_side_known: int
    prior_strength: int
    min_selected_signals: int
    min_selected_sessions: int

    def __post_init__(self):
        if (type(self.test_start) is not date
                or not isinstance(self.probability_floor, Decimal)
                or not self.probability_floor.is_finite()
                or not 0 < self.probability_floor < 1):
            raise ValueError("invalid frozen threshold or date")
        for n in (self.min_train_sessions, self.min_test_sessions, self.min_train_known,
                  self.min_side_known, self.prior_strength,
                  self.min_selected_signals, self.min_selected_sessions):
            if type(n) is not int or n < 1:
                raise ValueError("invalid support requirement")


def fit_selection(paths, sides, spec: Specification):
    """Fit on earlier sessions only; return the fixed holdout admission set."""
    paths = tuple(paths)
    if not 1 <= len(paths) <= 3000 or not isinstance(spec, Specification):
        raise ValueError("invalid bounded cohort or specification")
    if any(not isinstance(p, Path) or not p.identity for p in paths):
        raise ValueError("invalid path")
    identities = {p.identity for p in paths}
    if len(identities) != len(paths) or set(sides) != identities:
        raise ValueError("inconsistent cohort identity")
    if sum(len(p.quotes) for p in paths) > 1_000_000:
        raise ValueError("research cohort quote bound exceeded")
    rows = []
    for p in paths:
        side = sides[p.identity]
        if side not in {"CE", "PE"}:
            raise ValueError("invalid option side")
        if any(q.token != p.token for q in p.quotes):
            raise ValueError("cross-contract quote")
        label = first_passage(p.plan, marks=[Mark(q.time_ms, q.sell_vwap, q.epoch)
                                             for q in p.quotes],
                              entry_ms=p.signal_ms, horizon_ms=p.policy.horizon_ms,
                              max_gap_ms=p.policy.max_gap_ms, epoch=p.epoch)
        rows.append(ResearchRow(LabelTrial(p.identity, p.session, label.outcome),
                                p.token, {"option_type": side}, "UNRESOLVED"))
    comparison = compare_option_side(rows, test_start=spec.test_start,
        min_train_sessions=spec.min_train_sessions, min_test_sessions=spec.min_test_sessions,
        min_train_known=spec.min_train_known, min_side_known=spec.min_side_known,
        prior_strength=spec.prior_strength)
    test = [p for p in paths if p.session >= spec.test_start]
    selected = [p for p in test if
                comparison.side_train_known[sides[p.identity]] >= spec.min_side_known
                and comparison.side_probabilities[sides[p.identity]] >= spec.probability_floor]
    return comparison, test, selected


def evaluate(paths, sides, scenario: Scenario, spec: Specification):
    """Descriptive fixed-cohort comparison, not a calibrated order gate."""
    if not isinstance(scenario, Scenario):
        raise ValueError("invalid scenario")
    comparison, test, selected = fit_selection(paths,sides,spec)
    ids = {p.identity for p in selected}
    # Same fixed policy on all original test signals versus its gated subset.
    trials = [_trial(p, scenario) for p in test]
    accepted = [t for t in trials if t.identity in ids]
    unknown = sum(t.status == "UNRESOLVED" for t in trials)
    accepted_unknown = sum(t.status == "UNRESOLVED" for t in accepted)
    def net(ts):
        return sum((t.net_inr for t in ts if t.status == "CLOSED"), Decimal(0))
    all_net = net(trials)
    selected_net = net(accepted)
    selected_days = len({p.session for p in selected})
    failures = []
    if comparison.paired_delta_bounds[1] >= 0:
        failures.append("MODEL_SUPERIORITY_NOT_ESTABLISHED")
    if len(selected) < spec.min_selected_signals or selected_days < spec.min_selected_sessions:
        failures.append("INSUFFICIENT_SELECTED_SUPPORT")
    if unknown:
        failures.append("UNRESOLVED_HOLDOUT_EXECUTIONS")
    if selected_net <= 0:
        failures.append("NONPOSITIVE_OBSERVED_SELECTED_NET")
    if selected_net <= all_net:
        failures.append("NO_OBSERVED_NET_IMPROVEMENT")
    return {
        "scenario": scenario.name, "test_start": spec.test_start.isoformat(),
        "probability_floor": str(spec.probability_floor),
        "side_probability": {k: str(v) for k,v in comparison.side_probabilities.items()},
        "side_train_known": comparison.side_train_known,
        "paired_brier_delta_bounds": [str(v) for v in comparison.paired_delta_bounds],
        "holdout_signals": len(test), "selected_signals": len(selected),
        "selected_sessions": selected_days, "unresolved": unknown,
        "selected_unresolved": accepted_unknown,
        "all_observed_net_inr": str(all_net),
        "selected_observed_net_inr": str(selected_net),
        "net_delta_inr": str(selected_net-all_net) if not unknown else None,
        "gated_net_per_original_signal_inr": str(selected_net/len(test)) if not accepted_unknown else None,
        "failures": failures, "descriptive_gate_pass": not failures,
        "calibrated": False, "portfolio_validated": False, "live_eligible": False,
    }


def evaluate_runs(journal, runs, owner, account, scenario, spec):
    """Bind signals to recorded instrument metadata and one experiment identity."""
    runs = tuple(runs)
    if not 1 <= len(runs) <= 30 or len(set(runs)) != len(runs):
        raise ValueError("distinct bounded runs required")
    paths, sides, experiment = [], {}, None
    for run in runs:
        with closing(journal.connect()) as db:
            if journal.authorize(db, run, owner, account) != "CLOSED":
                raise ValueError("normally closed run required")
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?", (run,)).fetchone()[0])
        experiment = require_same(experiment, cfg)
        token_sides = {c["token"]: c["option_type"] for c in cfg["contracts"]}
        batch = journal_paths(journal, run, owner, account)
        paths.extend(batch)
        if len(paths) > 3000:
            raise ValueError("comparison signal bound exceeded")
        sides.update({p.identity: token_sides[p.token] for p in batch})
    return evaluate(paths, sides, scenario, spec)
