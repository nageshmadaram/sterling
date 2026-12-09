from datetime import datetime
from types import SimpleNamespace

from app.services.stepup_research_book import StepUpNextBook

DAY = "2026-12-10"


def dt(clock):
    return datetime.fromisoformat(f"{DAY}T{clock}+05:30")


def tick(clock, price, *, opening=1000.0, lag_ms=100, source="ticker", post=False):
    epoch = int(dt(clock).timestamp())
    return SimpleNamespace(source=source, from_post_close_feed=post, received_ms=epoch * 1000 + lag_ms,
                           ts_s=epoch, ltp=price, hms=clock, session_open=opening)


def row(book, clock, sym="INFY", market_open=True, feed_blocked=False):
    return next(r for r in book.snapshot(dt(clock), market_open=market_open,
                                        feed_blocked=feed_blocked)["rows"] if r["symbol"] == sym)


def test_genuine_opening_and_target_confirmation_yield_research_watch():
    book = StepUpNextBook(DAY)
    book.observe("INFY", tick("09:15:20", 1000.1))
    assert row(book, "09:15:21")["status"] == "WAIT"
    book.observe("INFY", tick("09:15:25", 1009.1))
    assert row(book, "09:15:26")["trigger_price"] == 1009.1
    assert row(book, "09:15:26")["status"] == "WAIT"
    book.observe("INFY", tick("09:15:28", 1009.2))
    book.observe("INFY", tick("09:15:31", 1009.3))
    r = row(book, "09:15:32")
    assert r["trigger_time"] == "09:15:25"
    # Remaining reward/risk is computed at the observation, not ideal ladder fill.
    assert r["reward_risk"] == round((1019.0 - 1009.3) / (1009.3 - 1003.0), 3)
    assert r["status"] == "WATCH" and r["watch_side"] == "CE"
    assert book.snapshot(dt("09:15:32"), market_open=True)["live_execution"] is False


def test_no_seed_from_historical_or_postclose_data_and_no_late_reconstruction():
    book = StepUpNextBook(DAY)
    book.observe("INFY", tick("09:15:20", 1001.0, source="quote"))
    book.observe("INFY", tick("09:15:20", 1001.0, lag_ms=9000))
    book.observe("INFY", tick("15:38:00", 1009.0, post=True))
    assert row(book, "09:15:25")["direction"] is None
    book.observe("INFY", tick("09:16:01", 1009.0))
    r = row(book, "09:16:02")
    assert r["status"] == "WAIT" and "Opening observation missing" in r["reason"]


def test_gap_and_market_close_never_admit_watch():
    book = StepUpNextBook(DAY)
    book.observe("INFY", tick("09:15:20", 1000.1))
    book.observe("INFY", tick("09:16:40", 1009.1))
    assert "gap exceeded" in row(book, "09:16:41")["reason"]
    assert row(book, "15:31:00", market_open=False)["watch_side"] is None


def test_no_stale_or_invalid_feed_watch_and_no_price_clock_rewrite():
    book = StepUpNextBook(DAY)
    book.observe("INFY", tick("09:15:20", 1000.1))
    book.observe("INFY", tick("09:15:25", 1009.1))
    book.observe("INFY", tick("09:15:23", 999.0))
    assert row(book, "09:15:26")["ltp"] == 1009.1
    assert row(book, "09:15:40")["reason"] == "Current observation stale"
    assert row(book, "09:15:26", feed_blocked=True)["reason"] == "Observation integrity unavailable"


def test_standalone_opening_minute_does_not_change_frozen_baseline():
    from datetime import time
    original = StepUpNextBook(DAY)
    challenger = StepUpNextBook(DAY, seed_end=time(9, 16), include_initial=True)
    for book in (original, challenger):
        book.observe("INFY", tick("09:15:45", 1000.1))
    assert "INFY" in original.invalid
    observed = row(challenger, "09:15:46")
    assert observed["data_eligible"] is True
    assert observed["transitions"] == 1
    assert observed["trigger_time"] == "09:15:45"
    assert observed["status"] == "WAIT"
    late = StepUpNextBook(DAY, seed_end=time(9, 16), include_initial=True)
    late.observe("INFY", tick("09:16:01", 1000.1))
    assert "INFY" in late.invalid
