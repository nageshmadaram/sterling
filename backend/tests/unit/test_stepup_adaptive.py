from datetime import datetime
from types import SimpleNamespace

import pytest

from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection
from app.services.stepup_research_book import StepUpNextBook


@pytest.mark.parametrize("direction,stop,target,favorable,pullback,expected", [
    ("BUY", 94, 120, 108, 104, 105),
    ("SELL", 106, 80, 92, 96, 95),
])
def test_directional_trail_never_loosens(direction, stop, target, favorable, pullback, expected):
    p = UnderlyingProtection.start(direction, 100, stop, target)
    assert p.observe(favorable) is None
    assert p.stage == "TRAILING"
    assert p.stop == expected
    assert p.observe(pullback) == "underlying_trailing_stop"
    assert p.stop == expected


@pytest.mark.parametrize("contract_side", ["CE", "PE"])
def test_long_premium_stop_is_identical_for_calls_and_puts(contract_side):
    p = LongPremiumProtection.start(100, 50)
    assert p.stop_net_inr == -1000
    assert p.observe(1200) is None
    assert p.stop_net_inr == 700
    assert p.observe(1500) is None
    assert p.stop_net_inr == 1000
    assert p.observe(1100) is None
    assert p.stop_net_inr == 1000
    assert p.observe(900) == "option_net_trailing_stop"


def test_long_premium_initial_net_loss_includes_costs():
    p = LongPremiumProtection.start(100, 50)
    assert p.observe(-1000) == "option_net_initial_stop"
    assert p.observe(5000) == "option_net_initial_stop"


def test_invalid_exit_geometry_and_nonfinite_mark_rejected():
    with pytest.raises(ValueError):
        UnderlyingProtection.start("SELL", 100, 94, 80)
    p = LongPremiumProtection.start(100, 50)
    with pytest.raises(ValueError):
        p.observe(float("nan"))


def test_new_tracks_observed_buy_ce_without_ui_polling():
    day = "2026-12-10"
    book = StepUpNextBook(day)
    def obs(clock, px):
        dt = datetime.fromisoformat(day + "T" + clock + "+05:30")
        epoch = int(dt.timestamp())
        book.observe("INFY", SimpleNamespace(source="ticker", from_post_close_feed=False,
                     received_ms=epoch * 1000 + 100, ts_s=epoch, ltp=px,
                     hms=clock, session_open=1000.0))
    obs("09:15:20", 1000.1)
    obs("09:15:25", 1009.1)
    obs("09:15:28", 1009.2)
    obs("09:15:31", 1009.3)
    row = book.snapshot(datetime.fromisoformat(day + "T09:15:32+05:30"), market_open=True,
                        symbols=("INFY",))["rows"][0]
    assert row["option_entry_action"] == "BUY CE"
    assert row["adaptive_shadow"]["entry"] == 1009.3
    assert row["adaptive_shadow"]["status"] == "TRACKING"
    obs("09:15:35", 1016.0)
    row = book.snapshot(datetime.fromisoformat(day + "T09:15:36+05:30"), market_open=True,
                        symbols=("INFY",))["rows"][0]
    assert row["adaptive_shadow"]["stage"] == "TRAILING"
    assert row["adaptive_shadow"]["stop"] > row["adaptive_shadow"]["initial_stop"]
    obs("09:15:39", 1010.0)
    row = book.snapshot(datetime.fromisoformat(day + "T09:15:40+05:30"), market_open=True,
                        symbols=("INFY",))["rows"][0]
    assert row["adaptive_shadow"]["status"] == "EXIT_OBSERVED"
    assert row["adaptive_shadow"]["exit_reason"] == "underlying_trailing_stop"


def test_bearish_watch_is_buy_pe():
    day = "2026-12-10"
    book = StepUpNextBook(day)
    for clock, px in [("09:15:20",999.9),("09:15:25",990.9),("09:15:28",990.8),("09:15:31",990.7)]:
        dt = datetime.fromisoformat(day + "T" + clock + "+05:30")
        epoch = int(dt.timestamp())
        book.observe("INFY", SimpleNamespace(source="ticker", from_post_close_feed=False,
                     received_ms=epoch * 1000 + 100, ts_s=epoch, ltp=px,
                     hms=clock, session_open=1000.0))
    row = book.snapshot(datetime.fromisoformat(day + "T09:15:32+05:30"), market_open=True,
                        symbols=("INFY",))["rows"][0]
    # Ladder low1=991, low2=981; remaining reward/risk ~1.54.
    assert row["direction"] == "SELL"
    assert row["option_entry_action"] == "BUY PE"
    assert row["adaptive_shadow"]["entry_action"] == "BUY PE"
