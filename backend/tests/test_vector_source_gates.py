"""Source-rule boundary fixtures; synthetic inputs, not performance evidence."""
from dataclasses import replace
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.engines.vector import Candidate, Fact, Play, Regime, evaluate
from app.engines.vector.option_reference import ContractQuote, Policy, choose

NOW = datetime(2026, 12, 3, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
COMMON = ("causal_data regime_confirmed active_universe location_valid context_valid "
          "nature_valid trigger_confirmed structural_stop room_for_trade not_chasing").split()


def candidate(play=Play.ORB, extra=(), **kwargs):
    fields = dict(underlying="FIXTURE", asset="STOCK", play=play, as_of=NOW,
                  regime=Regime.BULL, trigger=100, invalidation=99,
                  facts={k: Fact(True, NOW, "synthetic fixture") for k in (*COMMON, *extra)})
    fields.update(kwargs)
    return Candidate(**fields)


def orb():
    return candidate(extra=("prior_base", "fresh_expansion", "orb_context"),
                     opening_range_minutes=3)


def test_orb_requires_prior_base_and_valid_range():
    c = orb()
    assert evaluate(c).option_side == "CE"
    facts = dict(c.facts)
    del facts["prior_base"]
    assert not evaluate(replace(c, facts=facts)).eligible
    assert not evaluate(replace(c, opening_range_minutes=5)).eligible


def test_future_and_unknown_evidence_cannot_pass():
    c = orb()
    for fact in (Fact(True, NOW+timedelta(seconds=1), "fixture"),
                 Fact(False, NOW, "fixture"), Fact(True, NOW, "")):
        assert not evaluate(replace(c, facts={**c.facts, "prior_base": fact})).eligible
    assert not evaluate(replace(c, regime=Regime.UNKNOWN)).eligible
    assert not evaluate(replace(c, asset="INDEX")).eligible


def test_followthrough_uses_20_day_rvol_and_4_percent():
    c = candidate(Play.FOLLOW_FLAG, ("leader", "prompt_flag", "near_original_pivot",
                  "ema_flag", "flag_break"), gain_pct=4, rvol20=2, flag_minutes=15)
    assert evaluate(c).eligible
    assert not evaluate(replace(c, rvol20=None, rvol30=10)).eligible
    assert not evaluate(replace(c, gain_pct=3.99)).eligible


def test_midmarket_rvol30_and_structural_stop():
    c = candidate(Play.MID_VCP, ("fresh_base", "near_avwap", "no_near_resistance"),
                  rvol30=2, base_minutes=150)
    assert evaluate(c).eligible
    assert not evaluate(replace(c, base_minutes=151)).eligible
    assert not evaluate(replace(c, invalidation=98)).eligible
    assert not evaluate(replace(c, rvol30=None, rvol20=10)).eligible


def test_fade_is_buyer_side_pe_with_structural_confirmation():
    c = candidate(Play.FADE, ("earnings_reaction", "upward_reaction", "major_resistance",
                   "bearish_structure_near_or_below_vwap"),
                  regime=Regime.BEAR, invalidation=101)
    assert evaluate(c).option_side == "PE"
    assert evaluate(c).reduced_risk
    assert not evaluate(replace(c, invalidation=99)).eligible
    facts = dict(c.facts)
    del facts["bearish_structure_near_or_below_vwap"]
    assert not evaluate(replace(c, facts=facts)).eligible


def test_swing_needs_history_and_room():
    c = candidate(Play.SWING, ("leader", "fresh_base", "fresh_expansion", "linear_nature",
                  "historical_continuation", "stock_upside_room", "weekly_location_valid",
                  "market_upside_room"), weekly_bases_reviewed=3)
    assert evaluate(c).horizon == "SWING"
    assert not evaluate(replace(c, weekly_bases_reviewed=1)).eligible
    facts = dict(c.facts)
    del facts["market_upside_room"]
    assert not evaluate(replace(c, facts=facts)).eligible


@pytest.mark.parametrize("play", [Play.BTST, Play.PEAD])
def test_incomplete_playbooks_are_not_signals(play):
    assert not evaluate(candidate(play)).eligible


def quote(**kwargs):
    data = dict(token=1, underlying="FIXTURE", symbol="FIXTURE-CE", side="CE",
                strike=100, expiry=date(2026,12,31), lot_size=25, bid=9.9, ask=10,
                bid_quantity=25, ask_quantity=25, observed_at=NOW, exchange_at=NOW)
    data.update(kwargs)
    return ContractQuote(**data)


def policy():
    return Policy("synthetic-v1", 5, 2, 1000, 5, NOW.date(), 1)


def test_reference_is_not_fill_and_uses_ask_bid():
    result = choose(orb(), 100, (quote(),), policy())
    assert result and result.research_only
    assert result.entry_reference == 10 and result.exit_reference == 9.9
    assert result.estimated_entry_cost == 250


@pytest.mark.parametrize("changes", [
    {"side": "PE"}, {"underlying": "OTHER"}, {"bid": 10}, {"ask_quantity": 24},
    {"exchange_at": NOW-timedelta(seconds=6)}, {"exchange_at": NOW+timedelta(seconds=1)},
    {"expiry": date(2026,12,2)}, {"strike": 120}, {"ask": float("nan")},
])
def test_invalid_books_are_rejected(changes):
    assert choose(orb(), 100, (quote(**changes),), policy()) is None


def test_duplicate_tokens_and_unqualified_setup_block_contract_selection():
    assert choose(orb(), 100, (quote(), quote()), policy()) is None
    assert choose(replace(orb(), regime=Regime.UNKNOWN), 100, (quote(),), policy()) is None
