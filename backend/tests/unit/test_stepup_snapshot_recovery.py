from datetime import datetime, timedelta

import pytest

from scripts.research_stepup_snapshot_recovery import SnapshotBook

DAY = "2026-12-10"
START = datetime.fromisoformat(DAY+"T11:32:00+05:30")


def observe(book, seconds, price, *, age=0):
    t = START + timedelta(seconds=seconds)
    book.observe({"INFY": {"last_price": price,
                           "exchange_timestamp": (t-timedelta(seconds=age)).isoformat()}}, t)
    return book.rows(t)["INFY"]


def warm(book):
    for i in range(12):
        assert observe(book, i*15, 1000+(i%2)*2)["status"] == "WAIT"


def test_midday_breakout_uses_prior_range_and_future_confirmation():
    book = SnapshotBook(DAY)
    warm(book)
    first = observe(book, 180, 1003)
    assert first["status"] == "WAIT"
    assert first["transitions"] == 1
    later = observe(book, 195, 1003.05)
    assert later["status"] == "WATCH"
    assert later["direction"] == "BUY"
    assert later["stop"] < later["ltp"] < later["target"]
    assert book.audit["confirmed_breakout"] == 1


def test_missing_opening_not_required_but_gap_requires_new_warmup():
    book = SnapshotBook(DAY)
    warm(book)
    assert observe(book, 180, 1003)["transitions"] == 1
    assert observe(book, 240, 1004)["status"] == "WAIT"
    assert book.states["INFY"].signal is None
    assert book.audit["gap_reset"] == 1


def test_stale_and_future_quotes_do_not_qualify():
    book = SnapshotBook(DAY)
    assert not observe(book, 0, 1000, age=31)["data_eligible"]
    assert not observe(book, 15, 1000, age=-1)["data_eligible"]
    assert not book.states["INFY"].history


def test_duplicate_quote_cannot_confirm_breakout():
    book = SnapshotBook(DAY)
    warm(book)
    observe(book, 180, 1003)
    assert observe(book, 195, 1003, age=15)["status"] == "WAIT"
    assert book.audit["duplicate_snapshot"] == 1


def test_reverse_breakout_and_session_cutoff():
    book = SnapshotBook(DAY)
    warm(book)
    assert observe(book, 180, 999)["status"] == "WAIT"
    row = observe(book, 195, 998.95)
    assert row["status"] == "WATCH" and row["direction"] == "SELL"
    assert book.rows(datetime.fromisoformat(DAY+"T15:00:00+05:30"))["INFY"]["status"] == "WAIT"


def test_nonmonotonic_receipt_refused():
    book = SnapshotBook(DAY)
    observe(book, 15, 1000)
    with pytest.raises(ValueError, match="noncausal"):
        observe(book, 0, 1000)


def test_missing_frame_clears_pending_signal_and_requires_warmup():
    book = SnapshotBook(DAY)
    warm(book)
    observe(book, 180, 1003)
    generation = book.states["INFY"].generation
    book.missing_frame()
    assert book.states["INFY"].generation == generation+1
    assert observe(book, 195, 1003.05)["status"] == "WAIT"
    assert not book.states["INFY"].signal


def test_trade_time_expiry_even_when_exchange_snapshot_is_fresh():
    book = SnapshotBook(DAY)
    t = START+timedelta(seconds=30)
    book.observe({"INFY": {"last_price":1000,
                          "exchange_timestamp":t.isoformat(),
                          "last_trade_time":START.isoformat()}}, t)
    assert book.rows(t)["INFY"]["data_eligible"]
    assert not book.rows(t+timedelta(seconds=1))["INFY"]["data_eligible"]


def capture_metadata():
    summary = {"live_execution": False, "probe": False,
               "option_capture_requested": True, "started": DAY+"T11:30:00+05:30",
               "ended": DAY+"T15:30:00+05:30", "account_scope": "a"*24}
    universe = {"selected_at": DAY+"T11:32:00+05:30", "account_scope": "a"*24}
    return summary, universe


def test_matching_capture_metadata():
    from scripts.research_stepup_snapshot_recovery import capture_provenance
    summary, universe = capture_metadata()
    assert capture_provenance(summary, universe, START.date()) == "MATCHED_CAPTURE_METADATA"


@pytest.mark.parametrize("missing", ["summary", "universe", "both"])
def test_missing_legacy_scope_requires_explicit_opt_in(missing):
    from scripts.research_stepup_snapshot_recovery import capture_provenance
    summary, universe = capture_metadata()
    if missing in ("summary", "both"):
        summary.pop("account_scope")
    if missing in ("universe", "both"):
        universe.pop("account_scope")
    with pytest.raises(ValueError, match="CAPTURE_ACCOUNT_SCOPE_MISSING"):
        capture_provenance(summary, universe, START.date())
    assert capture_provenance(summary, universe, START.date(),
                              allow_unverified_legacy=True) == "UNVERIFIED_LEGACY_CAPTURE"


@pytest.mark.parametrize("scope,reason", [("b"*24, "CONFLICT"), ("bad", "MALFORMED")])
def test_legacy_mode_cannot_override_bad_identity(scope, reason):
    from scripts.research_stepup_snapshot_recovery import capture_provenance
    summary, universe = capture_metadata()
    universe["account_scope"] = scope
    with pytest.raises(ValueError, match="CAPTURE_ACCOUNT_SCOPE_"+reason):
        capture_provenance(summary, universe, START.date(), allow_unverified_legacy=True)


def test_legacy_mode_cannot_override_wrong_session_or_live_flag():
    from scripts.research_stepup_snapshot_recovery import capture_provenance
    summary, universe = capture_metadata()
    summary["live_execution"] = True
    with pytest.raises(ValueError, match="CAPTURE_LIVE_EXECUTION"):
        capture_provenance(summary, universe, START.date(), allow_unverified_legacy=True)
    summary["live_execution"] = False
    universe["selected_at"] = "2026-12-09T11:32:00+05:30"
    with pytest.raises(ValueError, match="CAPTURE_SESSION_DATE_MISMATCH"):
        capture_provenance(summary, universe, START.date(), allow_unverified_legacy=True)
