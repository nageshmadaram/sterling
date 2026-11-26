from datetime import date, timedelta

import pytest

from app.engines.backtest.research_economics import diagnose_fold, summarize_holdout_family, _holm


def fold(pnls, fees=None):
    fees = fees if fees is not None else [1.0]*len(pnls)
    days = [(date(2026, 5, 1)+timedelta(days=i)).isoformat() for i in range(len(pnls))]
    capital = 10000.
    trades, equity = [], []
    for day, pnl, fee in zip(days, pnls, fees):
        trades.append(dict(entry_time=day+"T10:00:00", exit_time=day+"T11:00:00",
                           net_pnl=pnl, friction_cost=fee))
        capital += pnl
        equity.append(dict(timestamp=day+"T15:15:00", equity=capital))
    return dict(fold=1, selected_candidate_index=0, holdout_sessions=days,
                holdout=dict(trades=trades, starting_capital=10000., ending_capital=capital,
                             equity_curve=equity, metrics=dict(total_trades=len(trades))))


def test_cost_stress_and_tail_concentration():
    report = diagnose_fold(fold([100., -10., 0.], [5., 5., 5.]))
    assert report["expectancy_inr"] == 30.
    assert report["expectancy_2x_modelled_fees_inr"] == 25.
    assert report["expectancy_3x_modelled_fees_inr"] == 20.
    assert report["expectancy_without_top_winners_inr"] == -5.
    assert report["day_cluster_bootstrap_lower_95_inr"] is None
    assert report["promotion_eligible"] is False


def test_drawdown_uses_initial_allocation_and_opening_peak():
    result = diagnose_fold(fold([-1000., 500.]))
    assert result["drawdown_pct_of_initial_allocation"] == 10.
    assert result["reference_checks"]["modelled_drawdown_within_10pct_allocation"]


def test_holm_reserves_missing_fold_slots():
    adjusted = _holm([.01, .04, None])
    assert adjusted[:2] == pytest.approx([.03, .08])
    assert adjusted[2] is None


def test_all_positive_replay_cannot_promote():
    result = summarize_holdout_family([fold([100.]*60)])
    assert result["promotion_eligible"] is False
    assert result["authoritative_verdict"] == "INCONCLUSIVE"
    assert result["folds"][0]["day_cluster_bootstrap_lower_95_inr"] is None
    assert result["folds"][0]["session_sign_p"] < .05


@pytest.mark.parametrize("mutation", ["negative_fee", "wrong_capital", "wrong_session"])
def test_invalid_economic_evidence_is_not_scored(mutation):
    sample = fold([10., 20.])
    if mutation == "negative_fee":
        sample["holdout"]["trades"][0]["friction_cost"] = -1
    elif mutation == "wrong_capital":
        sample["holdout"]["ending_capital"] += 100
    else:
        sample["holdout"]["trades"][0]["exit_time"] = "2026-05-20T11:00:00"
    result = diagnose_fold(sample)
    assert result["status"] == "INCONCLUSIVE"
    assert result["expectancy_inr"] is None
    assert result["session_sign_p"] is None


@pytest.mark.parametrize('shape', ['open_positions', 'legacy_terminal_trade'])
def test_unresolved_terminal_marks_cannot_enter_completed_economics(shape):
    sample = fold([100., 200.])
    if shape == 'open_positions':
        sample['holdout']['open_positions'] = [{'qty':1, 'modelled_equity_pnl_inr':200.}]
    else:
        sample['holdout']['trades'][-1]['exit_reason'] = 'END_OF_DATA'
    report = diagnose_fold(sample)
    assert report['status'] == 'INCONCLUSIVE'
    assert report['completed_trades'] is None
    assert report['expectancy_inr'] is None
    assert 'terminal' in report['reason'].lower()
