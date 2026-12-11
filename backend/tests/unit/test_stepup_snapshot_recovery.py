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


def test_breadth_majority_and_tie_rules():
    from scripts.research_stepup_snapshot_recovery import majority_shortlist
    buys = list("ABCDEFG")
    sells = list("XYZ")
    assert majority_shortlist(buys, sells) == ("BUY", tuple("ABCDE"))
    assert majority_shortlist(sells, buys) == ("SELL", tuple("ABCDE"))
    assert majority_shortlist(["A"], ["B"]) == (None, ())
    assert majority_shortlist([], []) == (None, ())


def watch(sym, direction, rr=2):
    return {"symbol": sym, "direction": direction, "status": "WATCH",
            "data_eligible": True, "reward_risk": rr}


def test_next_top5_only_winning_direction_and_preserves_protection_data():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    book = BreadthFilter("next_top5", START.date())
    rows = {str(i): watch(str(i), "BUY", i+1) for i in range(7)}
    rows["PE"] = watch("PE", "SELL", 99)
    filtered = book.entry_rows(rows, int(START.timestamp()*1000))
    assert {s for s, r in filtered.items() if r["status"] == "WATCH"} == set("23456")
    assert filtered["PE"]["data_eligible"] is True
    assert rows["PE"]["status"] == "WATCH"


def test_next_tie_blocks_new_entries():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    book = BreadthFilter("next_top5", START.date())
    rows = {"A": watch("A", "BUY"), "B": watch("B", "SELL")}
    assert all(r["status"] == "WAIT" for r in
               book.entry_rows(rows, int(START.timestamp()*1000)).values())


def reference(receipt, *, complete=True):
    from app.engines.stepup import STEPUP_UNIVERSE_42
    syms = list(STEPUP_UNIVERSE_42)
    rows = {}
    for i, sym in enumerate(syms):
        direction = "BUY" if i < 25 else "SELL"
        rank = 25-i if i < 25 else i-24
        rows[sym] = {"direction": direction, "raw_cells": [f"{rank}.{sym}"]}
    return {"response_received": receipt.isoformat(), "complete": complete, "rows": rows}, syms


def test_reference_top5_respects_capture_clock_and_display_rank():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    book = BreadthFilter("php_top5", START.date())
    source, syms = reference(START+timedelta(seconds=2))
    book.queue_source(source)
    assert book.shortlist({}, int(START.timestamp()*1000)) == (None, ())
    assert book.shortlist({}, int((START+timedelta(seconds=2)).timestamp()*1000)) == (
        "BUY", tuple(reversed(syms[20:25])))
    assert book.shortlist({}, int((START+timedelta(seconds=33)).timestamp()*1000)) == (None, ())


def test_reference_incomplete_supersedes_previous_complete_frame():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    book = BreadthFilter("php_top5", START.date())
    source, _ = reference(START)
    incomplete, _ = reference(START+timedelta(seconds=1), complete=False)
    book.queue_source(source)
    book.queue_source(incomplete)
    assert book.shortlist({}, int(START.timestamp()*1000))[0] == "BUY"
    assert book.shortlist({}, int((START+timedelta(seconds=1)).timestamp()*1000)) == (None, ())


def test_reference_filter_excludes_opposite_direction_even_if_ranked():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    book = BreadthFilter("php_top5", START.date())
    source, syms = reference(START)
    book.queue_source(source)
    rows = {s: watch(s, "BUY") for s in syms}
    rows[syms[24]] = watch(syms[24], "SELL")
    filtered = book.entry_rows(rows, int(START.timestamp()*1000))
    assert {s for s, r in filtered.items() if r["status"] == "WATCH"} == set(syms[20:24])


def test_breadth_threshold_boundary_and_top_n():
    from scripts.research_stepup_snapshot_recovery import majority_shortlist
    assert majority_shortlist(list("ABCDEF"), list("WXYZ"), threshold=60, top_n=3) == ("BUY", tuple("ABC"))
    assert majority_shortlist(list("ABCDE"), list("WXYZ"), threshold=60, top_n=3) == (None, ())
    assert majority_shortlist(list("AB"), list("WXYZ"), threshold=60, top_n=1) == ("SELL", ("W",))


def test_persistent_breadth_survives_watch_expiry_but_not_gap():
    book = SnapshotBook(DAY)
    warm(book)
    observe(book, 180, 1003)
    assert observe(book, 195, 1003.05)["breadth_direction"] == "BUY"
    for seconds in (210,225,240,255,270,285):
        row = observe(book, seconds, 1003.05)
    assert row["status"] == "WAIT" and row["breadth_direction"] == "BUY"
    assert observe(book, 345, 1003)["breadth_direction"] is None


def test_persistent_breadth_stop_invalidates_direction():
    book = SnapshotBook(DAY)
    warm(book)
    observe(book, 180, 1003)
    observe(book, 195, 1003.05)
    assert observe(book, 210, 1001)["breadth_direction"] is None


def test_persistent_breadth_requires_minimum_universe_coverage():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    from app.engines.stepup import STEPUP_UNIVERSE_42
    b = BreadthFilter("persistent_top5", START.date())
    rows = {s: {**watch(s,"BUY"), "status":"WAIT",
               "breadth_direction":"BUY", "breadth_change":0.01}
            for s in list(STEPUP_UNIVERSE_42)[:20]}
    at = int(START.timestamp()*1000)
    assert b.shortlist(rows, at) == (None, ())
    rows = {s:{**watch(s,"BUY"), "status":"WAIT",
              "breadth_direction":"BUY" if i<25 else "SELL", "breadth_change":0.01}
            for i,s in enumerate(STEPUP_UNIVERSE_42)}
    side, shortlist = b.shortlist(rows, at+1)
    assert side=="BUY" and len(shortlist)==5
    assert all(r["status"]=="WAIT" for r in b.entry_rows(rows,at+1).values())


def test_breadth_persistence_restarts_after_tie_or_gap():
    from scripts.research_stepup_snapshot_recovery import BreadthFilter
    b = BreadthFilter("next_top5", START.date(), persistence_seconds=60)
    rows = {"A":watch("A","BUY"),"B":watch("B","BUY")}
    at = int(START.timestamp()*1000)
    assert b.shortlist(rows,at)==(None,())
    assert b.shortlist(rows,at+30000)==(None,())
    assert b.shortlist(rows,at+60000)[0]=="BUY"
    assert b.shortlist({},at+61000)==(None,())
    assert b.shortlist(rows,at+62000)==(None,())
    assert b.shortlist(rows,at+130000)==(None,())


def test_matrix_plans_are_unique_and_frozen():
    from scripts.research_stepup_breadth_matrix import plans
    configs = list(plans())
    assert len(configs)==32
    assert len({n for n,_ in configs})==32
    assert len({str(sorted(c.items())) for _,c in configs})==32
