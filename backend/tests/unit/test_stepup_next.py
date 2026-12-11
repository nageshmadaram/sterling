from datetime import datetime
from types import SimpleNamespace

from app.services.stepup_next import StepUpNextBook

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


def test_closed_session_retains_last_qualified_observation_without_live_watch():
    book = StepUpNextBook(DAY)
    for clock, price in [("09:15:20", 1000.1), ("09:15:25", 1009.1),
                         ("09:15:28", 1009.2), ("09:15:31", 1009.3)]:
        book.observe("INFY", tick(clock, price))
    result = book.snapshot(dt("15:31:00"), market_open=False)
    assert result["watch_count"] == 0
    history = result["historical_watches"]
    assert len(history) == 1
    assert history[0]["symbol"] == "INFY"
    assert history[0]["status"] == "HISTORICAL"
    assert history[0]["watch_side"] == "CE"
    assert history[0]["data_eligible"] is False
    assert history[0]["qualified_at"].startswith(DAY + "T09:15:31")


def test_history_recovery_uses_receipt_order_and_never_restores_live_admission():
    from app.services.stepup_tape import LoadedSessionTape, SymbolTape, TapeTick
    ticks = []
    for i, (clock, price) in enumerate([
        ("09:15:20", 1000.1), ("09:15:25", 1009.1),
        ("09:15:28", 1009.2), ("09:15:31", 1009.3)
    ]):
        t = tick(clock, price)
        ticks.append(TapeTick(t.ts_s, t.hms, t.ltp, t.session_open,
                              causal=True, source="ticker",
                              received_ms=t.received_ms, observation_id=str(i)))
    book = StepUpNextBook(DAY)
    book.restore_history(LoadedSessionTape({"INFY": SymbolTape(ticks=list(reversed(ticks)) + [ticks[-1]])}, [], 5))
    result = book.snapshot(dt("09:15:32"), market_open=True)
    assert result["observed_symbols"] == 0 and result["watch_count"] == 0
    assert result["historical_watches"][0]["replayed"] is True
    assert result["historical_watches"][0]["status"] == "HISTORICAL"


def test_history_recovery_never_invents_qualification_from_quotes_or_late_tape():
    from dataclasses import replace
    from app.services.stepup_tape import LoadedSessionTape, SymbolTape, TapeTick
    t = tick("09:15:20", 1000.1)
    anchor = TapeTick(t.ts_s, t.hms, t.ltp, t.session_open, causal=True,
                      source="quote", received_ms=t.received_ms, observation_id="quote")
    late = tick("09:16:01", 1009.1)
    late_tape = replace(anchor, ts_s=late.ts_s, hms=late.hms, ltp=late.ltp,
                        received_ms=late.received_ms, source="ticker", observation_id="late")
    book = StepUpNextBook(DAY)
    book.restore_history(LoadedSessionTape({"INFY": SymbolTape(ticks=[anchor, late_tape])}, [], 2))
    assert not book.snapshot(dt("15:31:00"), market_open=False)["historical_watches"]


def test_signal_ledger_is_first_qualification_per_transition_and_tracks_outcome():
    book = StepUpNextBook(DAY)
    events = []
    book.signal_sink = lambda record: events.append(dict(record))
    for clock, price in [("09:15:20", 1000.1), ("09:15:25", 1009.1),
                         ("09:15:28", 1009.2), ("09:15:31", 1009.3),
                         ("09:15:32", 1009.4)]:
        book.observe("INFY", tick(clock, price))
    assert len(events) == 1
    assert events[0]["qualified_at"].startswith(DAY + "T09:15:31")
    assert events[0]["outcome"] == "PENDING"
    book.observe("INFY", tick("09:15:36", 1019.0))
    result = book.snapshot(dt("15:31:00"), market_open=False)
    assert len(result["signal_ledger"]) == 1
    assert result["signal_ledger"][0]["outcome"] == "TARGET_OBSERVED"
    assert events[-1]["signal_id"] == events[0]["signal_id"]
    assert result["watch_count"] == 0


def test_durable_signal_record_is_retained_without_opening_tape(monkeypatch, tmp_path):
    from app.services import stepup_tape
    monkeypatch.setattr(stepup_tape, "_TAPE_DIR_OVERRIDE", tmp_path)
    writer = stepup_tape.SessionTickTape(DAY, "owner", "account")
    book = StepUpNextBook(DAY)
    book.signal_sink = writer.record_next_signal
    for clock, price in [("09:15:20", 1000.1), ("09:15:25", 1009.1),
                         ("09:15:28", 1009.2), ("09:15:31", 1009.3)]:
        book.observe("INFY", tick(clock, price))
    writer.flush_and_close(timeout_s=5)
    loaded = stepup_tape.load_session_tape(DAY, "owner", "account")
    assert len(loaded.signal_records) == 1
    restored = StepUpNextBook(DAY)
    restored.restore_history(loaded)
    result = restored.snapshot(dt("15:31:00"), market_open=False)
    assert result["watch_count"] == 0 and result["observed_symbols"] == 0
    assert result["signal_ledger"][0]["evidence_kind"] == "TICKER_QUALIFICATION"
    assert result["signal_ledger"][0]["outcome"] == "UNRESOLVED_CLOSE"
    assert not stepup_tape.load_session_tape(DAY, "different-owner", "account").signal_records


def test_minute_proxy_requires_complete_grid_and_is_never_live():
    from app.services.stepup_next import replay_completed_minutes
    start = int(dt("09:15:00").timestamp())
    complete = [(start + 60*i, "", 1000.0, 1000.1, 999.9, 1000.1) for i in range(375)]
    assert replay_completed_minutes("INFY", DAY, complete[:-1]) is None
    assert replay_completed_minutes("INFY", DAY, complete) == []


def test_intraday_minute_replay_uses_only_completed_contiguous_bars():
    from app.services.stepup_next import replay_completed_minutes
    start=int(dt("09:15:00").timestamp())
    bars=[(start+60*i,"",1000.,1001.,999.,1000.) for i in range(20)]
    assert replay_completed_minutes("INFY",DAY,bars,as_of=dt("09:18:30"))==[]
    assert replay_completed_minutes("INFY",DAY,[bars[0],bars[2]],as_of=dt("09:18:30")) is None
    assert replay_completed_minutes("INFY",DAY,bars,as_of=dt("09:15:30")) is None


def test_opening_blocker_is_distinct_from_no_qualified_signal():
    book=StepUpNextBook(DAY)
    result=book.snapshot(dt("12:32:00"),market_open=True)
    assert result["opening_window_missed"] is True
    assert result["watch_count"]==0
    assert result["live_execution"] is False


def minute_candidate_book(received_at):
    """Use the production replay schema, including its stable signal identity."""
    from app.services.stepup_next import replay_completed_minutes
    start = int(dt("09:15:00").timestamp())
    closes = (1000.1, 1009.1, 1009.3)
    bars = [(start + 60*i, "", 1000., max(1000., px), min(1000., px), px)
            for i, px in enumerate(closes)]
    records = replay_completed_minutes("INFY", DAY, bars, as_of=dt(received_at))
    assert records is not None and len(records) == 1
    assert records[0]["signal_id"].startswith(DAY + ":INFY:minute:")
    assert records[0]["outcome"] == "PENDING"
    book = StepUpNextBook(DAY)
    book.minute_proxy["INFY"] = records
    book.minute_proxy_as_of["INFY"] = DAY + "T09:18:00+05:30"
    book.minute_proxy_received_at["INFY"] = dt(received_at).isoformat()
    return book


def test_current_minute_candidate_expires_and_remains_non_actionable():
    book = minute_candidate_book("09:18:05")
    r = book.snapshot(dt("09:18:10"), market_open=True)
    assert len(r["minute_candidates"]) == 1
    assert r["minute_candidates"][0]["data_eligible"] is False
    assert r["minute_candidates"][0]["signal_id"] == r["minute_proxy_signals"][0]["signal_id"]
    assert r["watch_count"] == 0
    assert book.snapshot(dt("09:19:00"), market_open=True)["minute_candidates"] == []


def test_intraday_replay_can_generate_a_real_qualified_close_without_opening_ticks():
    from app.services.stepup_next import replay_completed_minutes
    start=int(dt("09:15:00").timestamp())
    closes=(1000.1,1009.1,1009.3,1019.0)
    bars=[(start+60*i,"",1000.,max(1000.,px),min(1000.,px),px)
          for i,px in enumerate(closes)]
    records=replay_completed_minutes("INFY",DAY,bars,as_of=dt("09:18:05"))
    assert len(records)==1
    assert records[0]["watch_side"]=="CE"
    assert records[0]["qualified_at"]==DAY+"T09:18:00+05:30"
    assert records[0]["outcome"]=="PENDING"
    assert records[0]["data_eligible"] is False
    later=replay_completed_minutes("INFY",DAY,bars,as_of=dt("09:19:05"))
    assert later[0]["outcome"]=="TARGET_CLOSE_PROXY"


def test_fresh_minute_candidate_excluded_after_replay_failure():
    book = minute_candidate_book("09:18:40")
    assert len(book.snapshot(dt("09:18:45"), market_open=True)["minute_candidates"]) == 1
    book.minute_proxy_errors["INFY"] = "Incomplete completed-minute grid"
    result = book.snapshot(dt("09:18:45"), market_open=True)
    assert result["minute_candidates"] == []
    assert len(result["minute_proxy_signals"]) == 1
    assert result["watch_count"] == 0
