"""Unit and API tests for StepUp V4 engine, Kite service hydration, and read-only endpoints."""
from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient

from app.core.auth import UserContext
from app.engines.stepup import (
    STEPUP_UNIVERSE_42,
    StepUpLadderEngine,
    compute_level,
    compute_quote_display,
    compute_stop_distance,
    project_row,
    sort_stepup_rows,
)
from app.services import stepup_signals, stepup_tape
from tests.feature_grants import grant_kite
from tests.route_surface import routes_under


@pytest.fixture(autouse=True)
def _reset_stepup_state(tmp_path, monkeypatch):
    # These existing numeric regressions intentionally exercise the legacy V4 profile.
    from app.engines.stepup import php_directional
    monkeypatch.setattr(php_directional, "DEFAULT_PROFILE", "frozen")
    monkeypatch.setattr(stepup_tape, "_TAPE_DIR_OVERRIDE", tmp_path)
    stepup_signals.clear()
    yield
    stepup_signals.clear()


def test_stepup_v4_formulas_and_banknifty_high3_fix():
    assert len(STEPUP_UNIVERSE_42) == 42
    # V4 index[+3] + stock[+3] + stock[-5] verified live benchmarks
    assert str(compute_level("546", 3, "stock")) == "561"
    assert str(compute_level("1343.4", -5, "stock")) == "1280"
    assert str(compute_stop_distance("NIFTY", "25937.9")) == "25"
    assert str(compute_stop_distance("BANKNIFTY", "64196.7")) == "60"
    assert str(compute_stop_distance("MARUTI", "13498")) == "18"

    # BANKNIFTY Dec 9 cold path: hits high2 64492, peaks 64570.75 (not high3), reverses 64432
    eng = StepUpLadderEngine()
    eng.seed_from_open_bar(symbol="BANKNIFTY", session_date="2026-12-09", session_open="64196.7", bar0_close="64300", ts="09:15:20")
    st, _, _ = eng.on_tick(symbol="BANKNIFTY", ltp="64570.75", session_open="64196.7", session_date="2026-12-09", ts="09:42:00")
    assert st is not None and st.active
    assert st.entry_label == "high2"
    assert st.target_label == "high3"


def test_stepup_fail_closed_persists_abstained_state():
    eng = StepUpLadderEngine()
    eng.seed_from_open_bar(symbol="NIFTY", session_date="2026-12-09", session_open="25937.9", bar0_close="25950", ts="09:15:20")
    st, events, diag = eng.on_tick(symbol="NIFTY", ltp="26500", session_open="25937.9", session_date="2026-12-09", ts="10:00:00")
    assert st is None
    assert "unavailable_reason" in diag
    assert len(events) >= 1
    assert eng.get_state("NIFTY") is not None
    assert eng.get_state("NIFTY").active is False

    # Subsequent tick stays fail-closed rather than resuming stale ladder state
    st2, _, _ = eng.on_tick(symbol="NIFTY", ltp="26000", session_open="25937.9", session_date="2026-12-09", ts="10:01:00")
    assert st2 is None


def test_quote_display_and_dual_table_sorting_match_ymad5new_rules():
    assert compute_quote_display(1604.6, 1555.0) == {"ltp": 1604.6, "chg": 49.6, "pct_chg": 3.09}
    assert compute_quote_display(25963.35, 25935.35) == {"ltp": 25963.35, "chg": 28.0, "pct_chg": 0.11}

    sample = [
        {"symbol": "INFY", "direction": "BUY", "pct_chg": 1.91},
        {"symbol": "NIFTY", "direction": "BUY", "pct_chg": 0.11},
        {"symbol": "SENSEX", "direction": "BUY", "pct_chg": 0.12},
        {"symbol": "HCLTECH", "direction": "BUY", "pct_chg": 3.09},
        {"symbol": "PAYTM", "direction": "SELL", "pct_chg": -2.56},
        {"symbol": "INDUSINDBK", "direction": "SELL", "pct_chg": 4.14},
    ]
    buy, sell, pending = sort_stepup_rows([dict(row, active=True) for row in sample])
    assert [r["symbol"] for r in buy] == ["NIFTY", "SENSEX", "HCLTECH", "INFY"]
    assert [r["rank"] for r in buy] == [1, 2, 3, 4]
    assert [r["symbol"] for r in sell] == ["PAYTM", "INDUSINDBK"]
    assert pending == []


def test_stepup_service_isolates_simulation_and_hydrates_live_broker(monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat("2026-12-09T09:17:05+05:30").astimezone(tz)
    monkeypatch.setattr(stepup_signals, "datetime", FixedDateTime)
    monkeypatch.setattr(stepup_signals, "_resolve_session_date", lambda now: date(2026, 12, 9))
    monkeypatch.setattr(stepup_signals, "session_phase", lambda *a, **kw: "continuous")
    sim_user = UserContext(user_id="sim:default", role="operator", view="simulation", owner_uid="default")
    sim_res = asyncio.run(stepup_signals.get_signals(sim_user))
    assert sim_res["reason"] == "REAL_WORKSPACE_REQUIRED"
    assert sim_res["live_execution"] is False

    acct = SimpleNamespace(
        id="acc-1", user_id="default", is_paper=False, connected=True,
        token_is_live=True, last_login_at_ms=1700000000000,
    )

    class _FakeKiteClient:
        def __init__(self):
            self.hist_tokens: list[int] = []

        async def get_quote(self, keys):
            day_s = stepup_signals._resolve_session_date(stepup_signals.datetime.now(stepup_signals.IST)).isoformat()
            return {
                k: (
                    {
                        "last_price": 25945.0,
                        "ohlc": {"open": 25937.9, "high": 25960.0, "low": 25920.0, "close": 25935.0},
                        "timestamp": f"{day_s} 09:17:03",
                    }
                    if k == "NSE:NIFTY 50"
                    else {
                        "last_price": 1005.0,
                        "ohlc": {"open": 1000.0, "high": 1010.0, "low": 995.0, "close": 990.0},
                        "last_trade_time": f"{day_s} 09:17:03",
                    }
                )
                for k in keys
            }

        async def get_pcr_instrument_master(self, exch):
            if exch == "NSE":
                rows = [
                    {"tradingsymbol": "NIFTY 50", "segment": "INDICES", "instrument_token": 256265},
                    {"tradingsymbol": "NIFTY BANK", "segment": "INDICES", "instrument_token": 260105},
                ]
                for idx, s in enumerate(STEPUP_UNIVERSE_42[3:], 1000):
                    rows.append({"tradingsymbol": s, "segment": "NSE", "instrument_token": idx})
                return rows
            return [{"tradingsymbol": "SENSEX", "segment": "INDICES", "instrument_token": 265}]

        async def get_historical(self, token, interval, frm, to, continuous=False, oi=False):
            self.hist_tokens.append(token)
            day_s = frm.split()[0]
            if token == 256265:
                return {
                    "candles": [
                        [f"{day_s}T09:15:00+05:30", 25937.9, 25950.0, 25935.0, 25942.0, 0],
                        [f"{day_s}T09:16:00+05:30", 25942.0, 25948.0, 25936.0, 25945.0, 0],
                    ]
                }
            return {
                "candles": [
                    [f"{day_s}T09:15:00+05:30", 1000.0, 1004.0, 999.0, 1002.0, 100],
                    [f"{day_s}T09:16:00+05:30", 1002.0, 1005.0, 1001.0, 1004.0, 120],
                ]
            }

    fake_client = _FakeKiteClient()
    monkeypatch.setattr(stepup_signals.accounts, "get_active", lambda uid: acct if uid == "default" else None)
    monkeypatch.setattr(stepup_signals.accounts, "is_sim_account", lambda a: False)
    monkeypatch.setattr(stepup_signals.accounts, "client_is_current", lambda c, user_id=None: user_id == "default")
    async def _acq(_acct):
        return fake_client
    monkeypatch.setattr(stepup_signals.accounts, "acquire_client", _acq)
    monkeypatch.setattr(stepup_signals, "_HISTORICAL_INTERVAL_DELAY_S", 0.0)

    async def _run():
        real_user = UserContext(user_id="default", role="operator", view="live")
        first = await stepup_signals.get_signals(real_user)
        assert first["account_id"] == "acc-1"
        assert first["live_execution"] is False
        runner = stepup_signals._runners[("default", "acc-1")]
        if runner.hydrate_task is not None:
            await runner.hydrate_task
        # Push a passive WebSocket tick on NIFTY threshold breakout matching active session
        day_s = stepup_signals._resolve_session_date(stepup_signals.datetime.now(stepup_signals.IST)).isoformat()
        tick_ms = int(datetime.fromisoformat(f"{day_s}T09:17:04+05:30").timestamp() * 1000)
        stepup_signals.on_ticker_ticks("default", "acc-1", [{"instrument_token": 256265, "last_price": 26005.0, "exchange_timestamp": f"{day_s}T09:17:04+05:30"}], unix_ms=tick_ms)
        done = await stepup_signals.get_signals(real_user)
        assert done["provenance"]["synthetic"] is False
        assert done["provenance"]["live_ticks_applied"] >= 1
        assert len(fake_client.hist_tokens) == 42
        assert done["hydrated_count"] == 42
        assert done["hydrating"] is False
        assert done["buy_count"] + done["sell_count"] + len(done["pending_rows"]) == 42
        return done

    res = asyncio.run(_run())
    assert res["reason"] is None


def test_stepup_signal_endpoints_are_read_only_with_explicit_universe_preference_write():
    from main import create_app

    grant_kite("default")
    app = create_app()
    stepup_routes = routes_under(app, "/api/v1/stepup")
    assert {path for path, _ in stepup_routes} == {"/api/v1/stepup/"+name for name in ("signals","contract","paper-history","universe","dynamic-scan","classification","classification-url","unified-history","next-observed-history","next-observed-history-range","next-legacy-records","next-runtime-status","dynamic-minute-history","dynamic-minute-history/recover")}
    for path, methods in stepup_routes:
        allowed = {"GET", "HEAD", "OPTIONS", "PUT"} if path.endswith(("/universe","/classification")) else {"POST","OPTIONS"} if path.endswith(("/classification-url","/dynamic-minute-history/recover")) else {"GET", "HEAD", "OPTIONS"}
        assert methods <= allowed, path

    with TestClient(app) as client:
        c_res = client.get("/api/v1/stepup/contract")
        assert c_res.status_code == 200
        body = c_res.json()
        assert body["strategy"] == "stepup"
        assert body["live_execution"] is False
        assert len(body["universe"]) == 42



DAY = "2026-12-09"


def _runner():
    return stepup_signals.SessionRunner("default", "acc-1", 1, DAY)


def _at(hms):
    return datetime.fromisoformat(f"{DAY}T{hms}+05:30")


def _bar(hms, o=25937.9, h=25950.0, l=25930.0, c=25942.0):
    return [f"{DAY}T{hms}+05:30", o, h, l, c, 100]


def _empty_tape():
    return stepup_tape.LoadedSessionTape({}, [], 0)


def test_opening_bar_must_be_complete_and_close_stamped():
    runner = _runner()
    candles = [_bar("09:15:00")]
    assert not stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", candles, _empty_tape(), {}, _at("09:15:59"))
    assert runner.engine.get_state("NIFTY") is None
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", candles, _empty_tape(), {}, _at("09:16:00"))
    state = runner.engine.get_state("NIFTY")
    assert state.signal_time == "09:16:00"
    assert state.last_ts == "09:16:00"


def test_close_proxy_does_not_invent_intrabar_order_or_use_incomplete_bar():
    runner = _runner()
    candles = [_bar("09:15:00"),
               _bar("09:16:00", 25942, 26050, 25800, 25945),
               _bar("09:17:00", 25945, 26500, 25940, 26500)]
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", candles, _empty_tape(), {}, _at("09:17:20"))
    state = runner.engine.get_state("NIFTY")
    assert state.direction == "BUY"
    assert state.entry_label == "open"
    assert state.last_ts == "09:17:00"
    assert runner.data_sources["NIFTY"] == "backfill_1m"


def test_missing_symbol_history_cannot_be_covered_by_global_online_windows():
    runner = _runner()
    tape = stepup_tape.LoadedSessionTape({}, [
        (int(_at("09:15:00").timestamp()), int(_at("09:17:00").timestamp()))], 99)
    assert not stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00")], tape, {}, _at("09:17:00"))
    assert "NIFTY" not in runner.hydrated
    assert runner.data_sources["NIFTY"] == "incomplete_history"
    assert not stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00"), _bar("09:15:00")],
        tape, {}, _at("09:17:00"))


def test_postclose_timestamps_preserved_and_not_applied():
    hms, epoch, note, post = stepup_signals._extract_quote_timing(
        {"timestamp": f"{DAY}T17:35:05+05:30"}, DAY, "17:36:00")
    assert hms == "17:35:05"
    assert epoch == int(_at("17:35:05").timestamp())
    assert post is True
    runner = _runner()
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00")], _empty_tape(), {}, _at("09:16:01"))
    st = runner.engine.get_state("NIFTY")
    before = (st.direction, st.entry_label, st.last_ts)
    stepup_signals._apply_quote_sample(runner, "NIFTY", {
        "last_price": 26500.0, "ohlc": {"open": 25937.9},
        "timestamp": f"{DAY}T17:35:05+05:30"}, "17:36:00")
    assert (st.direction, st.entry_label, st.last_ts) == before


@pytest.mark.parametrize("quote", [{}, {"timestamp": "bogus"},
    {"timestamp": "2026-12-08T15:29:00+05:30"},
    {"last_trade_time": "2026-12-08T15:29:00+05:30",
     "exchange_timestamp": "2026-12-09T09:16:01+05:30"}])
def test_missing_invalid_or_previous_session_clock_rejected(quote):
    with pytest.raises(ValueError):
        stepup_signals._extract_quote_timing(quote, DAY, "09:16:02")


def test_stale_ticks_and_quotes_cannot_change_newer_state():
    runner = _runner()
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00"), _bar("09:16:00")],
        _empty_tape(), {}, _at("09:17:00"))
    st = runner.engine.get_state("NIFTY")
    before = (st.direction, st.entry_label, st.last_ts)
    stepup_signals._apply_quote_sample(runner, "NIFTY", {
        "last_price": 26500.0, "ohlc": {"open": 25937.9},
        "timestamp": f"{DAY}T09:16:30+05:30"}, "09:17:01")
    runner.token_to_sym[256265] = "NIFTY"
    runner.tick_queue.append((256265, stepup_tape.TapeTick(
        ts_s=int(_at("09:16:30").timestamp()), hms="09:16:30",
        ltp=26500.0, session_open=None, causal=True)))
    stepup_signals._drain_live_ticks(runner)
    assert (st.direction, st.entry_label, st.last_ts) == before
    assert runner.live_ticks_applied == 0


def test_previous_session_and_invalid_engine_clock_do_not_poison_state():
    eng = StepUpLadderEngine()
    st = eng.seed_from_open_bar(symbol="NIFTY", session_date=DAY,
                               session_open=25937.9, bar0_close=25942, ts="09:16:00")
    for day, hms in (("2026-12-08", "15:29:00"), (DAY, "bad"), (DAY, "9:17:00")):
        with pytest.raises(ValueError):
            eng.on_tick(symbol="NIFTY", session_date=day, ltp=26500,
                        session_open=25937.9, ts=hms)
        assert st.active and st.last_ts == "09:16:00"


def test_collapsed_rounded_ladder_abstains_and_clears_actionable_row():
    eng = StepUpLadderEngine()
    st = eng.seed_from_open_bar(symbol="PAYTM", session_date=DAY,
                               session_open=60, bar0_close=61, ts="09:16:00")
    assert not st.active
    row = project_row("PAYTM", st)
    for key in ("direction", "entry", "exit", "stoploss", "signal_time", "last_signal"):
        assert row[key] is None
    buy, sell, pending = sort_stepup_rows([row])
    assert not buy and not sell and len(pending) == 1
    assert sort_stepup_rows([dict(row, direction="BUY")])[2]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), "invalid"])
def test_quote_projection_strict_json(bad):
    row = project_row("NIFTY", None, {"last_price": bad,
        "ohlc": {"open": bad, "high": bad, "low": bad, "close": bad}})
    assert all(row[k] is None for k in ("ltp", "chg", "pct_chg", "open", "high", "low"))
    json.dumps(row, allow_nan=False)


def test_tape_preserves_equal_prices_and_retries_open_after_failed_enqueue(monkeypatch):
    writer = stepup_tape.SessionTickTape(DAY, "default", "acc-1")
    real_enqueue = writer._enqueue
    monkeypatch.setattr(writer, "_enqueue", lambda record: False)
    kwargs = dict(sym="NIFTY", session_open=25937.9, ltp=25942,
                  hms="09:15:22", ts_s=int(_at("09:15:22").timestamp()), live_open=True)
    writer.record_open(**kwargs)
    assert "NIFTY" not in writer._open_written
    monkeypatch.setattr(writer, "_enqueue", real_enqueue)
    writer.record_open(**kwargs)
    for hms in ("09:16:01", "09:16:02"):
        writer.record_tick(sym="NIFTY", ltp=25942, hms=hms,
                           ts_s=int(_at(hms).timestamp()), session_open=25937.9)
    writer.flush_and_close(timeout_s=5)
    bucket = stepup_tape.load_session_tape(DAY, "default", "acc-1").by_symbol["NIFTY"]
    assert bucket.open_anchor is not None
    assert len(bucket.ticks) == 2
    assert all(t.causal for t in bucket.ticks)


def test_replay_uses_only_causal_tail_after_completed_bar():
    runner = _runner()
    writer = stepup_tape.SessionTickTape(DAY, "default", "acc-1")
    for hms, price in (("09:15:50", 26500), ("09:16:05", 26005)):
        writer.record_tick(sym="NIFTY", ltp=price, hms=hms,
                           ts_s=int(_at(hms).timestamp()), session_open=25937.9)
    writer.flush_and_close(timeout_s=5)
    tape = stepup_tape.load_session_tape(DAY, "default", "acc-1")
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00")], tape, {}, _at("09:16:10"))
    st = runner.engine.get_state("NIFTY")
    assert st.entry_label == "high1"
    assert st.last_ts == "09:16:05"
    assert runner.recorded_ticks_used == 1
    assert runner.data_sources["NIFTY"] == "hybrid_tape_and_1m"


@pytest.mark.parametrize("symbol,opening,direction,rung,ltp,expected", [
    ("NIFTY", 25937.9, "SELL", 0, 25963.35, ("BUY", 25937.9, 25998, 25912.9)),
    ("BSE", 4050, "SELL", 1, 4114.5, ("BUY", 4088, 4126, 4078)),
    ("COFORGE", 2269.4, "SELL", 0, 2278, ("BUY", 2269.4, 2291, 2261.4)),
    ("BHARTIARTL", 2033.8, "SELL", -1, 2030.9, ("BUY", 2015, 2033.8, 2007)),
    ("HINDZINC", 546, "BUY", 1, 556, ("BUY", 556, 561, 553)),
    ("MCX", 4103, "BUY", 0, 4146.9, ("BUY", 4141, 4180, 4131)),
    ("TVSMOTOR", 4355.5, "BUY", 0, 4404.1, ("BUY", 4396, 4437, 4386)),
    ("RELIANCE", 1322.1, "BUY", -1, 1324.9, ("BUY", 1322.1, 1334, 1316.1)),
])
def test_reported_closing_price_crossings_do_not_mutate_session(
        monkeypatch, symbol, opening, direction, rung, ltp, expected):
    # Prices which previously triggered a post-close transition must now
    # remain audit-only, even if a fully hydrated state exists.
    from decimal import Decimal
    from app.engines.stepup import resolve_instrument_type
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(f"{DAY}T23:34:08+05:30").astimezone(tz)
    monkeypatch.setattr(stepup_signals, "datetime", FixedClock)
    runner = _runner()
    runner.hydrated.add(symbol)
    engine = runner.engine
    engine._states[symbol] = engine._build_state(
        symbol, resolve_instrument_type(symbol), DAY, Decimal(str(opening)),
        direction, rung, "14:00:00", None, "15:30:00", None, None)
    q = {"last_price": ltp, "ohlc": {"open": opening},
         "last_trade_time": f"{DAY}T15:29:59+05:30",
         "timestamp": f"{DAY}T17:35:05+05:30"}
    st = engine.get_state(symbol)
    before = vars(st).copy()
    stepup_signals._apply_quote_sample(runner, symbol, q, "23:34:08")
    assert engine.get_state(symbol) is st and vars(st) == before
    assert runner.settlement_observations[symbol] == ("17:35:05", ltp, "quote")
    assert symbol not in runner.close_settled_labels
    stepup_signals._apply_quote_sample(runner, symbol, q, "23:34:09")
    assert engine.get_state(symbol) is st and vars(st) == before


def test_intraminute_recorded_tick_changes_state_before_completed_close():
    runner = _runner()
    writer = stepup_tape.SessionTickTape(DAY, "default", "acc-1")
    writer.record_tick(sym="NIFTY", ltp=26005, hms="09:16:20",
                       ts_s=int(_at("09:16:20").timestamp()), session_open=25937.9)
    writer.flush_and_close(timeout_s=5)
    tape = stepup_tape.load_session_tape(DAY, "default", "acc-1")
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00"),
                         _bar("09:16:00", 25942, 26005, 25940, 25995)],
        tape, {}, _at("09:17:05"))
    st = runner.engine.get_state("NIFTY")
    assert st.entry_label == "high1"
    assert st.signal_time == "09:16:20"
    assert st.last_ts == "09:17:00"
    assert runner.recorded_ticks_used == 1


def test_settlement_observation_survives_restart_without_legacy_clock():
    writer = stepup_tape.SessionTickTape(DAY, "default", "acc-1")
    writer.record_tick(sym="NIFTY", ltp=25963.35, hms="17:35:05",
                       ts_s=int(_at("17:35:05").timestamp()),
                       session_open=25937.9, post_close_feed=True,
                       close_note="Broker closing observation")
    writer.flush_and_close(timeout_s=5)
    tape = stepup_tape.load_session_tape(DAY, "default", "acc-1")
    assert tape.by_symbol["NIFTY"].ticks[0].hms == "17:35:05"
    assert tape.by_symbol["NIFTY"].ticks[0].causal


def test_runner_rollover_checks_date_and_login_even_when_fully_hydrated():
    runner = _runner()
    runner.hydrated.update(STEPUP_UNIVERSE_42)
    assert not stepup_signals._runner_needs_refresh(runner, DAY, 1)
    assert stepup_signals._runner_needs_refresh(runner, "2026-12-10", 1)
    assert stepup_signals._runner_needs_refresh(runner, DAY, 2)
    assert stepup_signals._runner_needs_refresh(None, DAY, 1)


def test_ticker_ingress_persists_before_hydration_and_preserves_receipt():
    runner = _runner()
    runner.token_to_sym[256265] = "NIFTY"
    stepup_signals._runners[("default", "acc-1")] = runner
    writer = stepup_signals._ensure_tape_writer(runner)
    clock = int(_at("09:15:22").timestamp()) * 1000 + 123
    for price in (25942.0, 25943.0, 25943.0):
        stepup_signals.on_ticker_ticks(
            "default", "acc-1",
            [{"instrument_token": 256265, "last_price": price,
              "exchange_timestamp": f"{DAY}T09:15:22+05:30",
              "ohlc": {"open": 25937.9}}], unix_ms=clock)
    assert not runner.hydrated and len(runner.tick_queue) == 3
    writer.flush_and_close(timeout_s=5)
    tape = stepup_tape.load_session_tape(DAY, "default", "acc-1")
    ticks = tape.by_symbol["NIFTY"].ticks
    assert [t.ltp for t in ticks] == [25942.0, 25943.0, 25943.0]
    assert all(t.source == "ticker" and t.received_ms == clock and t.causal for t in ticks)
    assert len({t.observation_id for t in ticks}) == 3
    assert [t.observation_id for t in ticks] == [t.observation_id for _, t in runner.tick_queue]


def test_hydration_consumed_observation_is_not_reapplied():
    runner = _runner()
    assert stepup_signals._replay_symbol_hybrid(
        runner, "NIFTY", [_bar("09:15:00")], _empty_tape(), {}, _at("09:16:00"))
    runner.token_to_sym[256265] = "NIFTY"
    sample = stepup_tape.TapeTick(
        ts_s=int(_at("09:16:00").timestamp()), hms="09:16:00",
        ltp=26005.0, session_open=25937.9, causal=True,
        source="ticker", received_ms=int(_at("09:16:00").timestamp()) * 1000,
        observation_id="already-replayed")
    runner.tick_queue.append((256265, sample))
    runner.replayed_observation_ids.add(sample.observation_id)
    state = runner.engine.get_state("NIFTY")
    stepup_signals._drain_live_ticks(runner)
    assert runner.engine.get_state("NIFTY") is state
    assert state.entry_label == "open"
    assert not runner.tick_queue and not runner.replayed_observation_ids
    assert runner.live_ticks_applied == 0


def test_runtime_session_warms_today_before_open_without_changing_historical_resolver(monkeypatch):
    monkeypatch.setattr(stepup_signals, "is_trading_day", lambda d, exchange: d.weekday() < 5)
    assert stepup_signals._resolve_session_date(_at("09:10:00")) == date(2026, 12, 8)
    assert stepup_signals._runtime_session_date(_at("09:09:59")) == date(2026, 12, 8)
    assert stepup_signals._runtime_session_date(_at("09:10:00")) == date(2026, 12, 9)
    assert stepup_signals._runtime_session_date(_at("09:15:00")) == date(2026, 12, 9)
    holiday = datetime.fromisoformat("2026-12-12T09:10:00+05:30")
    assert stepup_signals._runtime_session_date(holiday) == date(2026, 12, 11)


def test_preopen_hydration_subscribes_without_historical_calls_and_captures_opening(monkeypatch):
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(f"{DAY}T09:10:30+05:30").astimezone(tz)
    monkeypatch.setattr(stepup_signals, "datetime", FixedClock)
    runner = _runner()
    runner.tokens["NIFTY"] = 256265
    runner.token_to_sym[256265] = "NIFTY"
    stepup_signals._runners[(runner.user_id, runner.account_id)] = runner

    async def subscribe(r):
        r.ticker_subscribed = True

    class NoHistory:
        async def get_historical(self, *args, **kwargs):
            pytest.fail("Historical request before opening")

    async def resolve_missing(client):
        return {"NIFTY": 256265, "INFY": 408065}

    monkeypatch.setattr(stepup_signals, "_resolve_tokens", resolve_missing)
    monkeypatch.setattr(stepup_signals, "_ensure_ticker_subscription", subscribe)
    monkeypatch.setattr(stepup_signals, "_account_matches", lambda *a: True)
    asyncio.run(stepup_signals._hydrate_session(runner, NoHistory()))
    assert runner.ticker_subscribed and runner.tick_tape is not None
    assert runner.tokens == {"NIFTY": 256265, "INFY": 408065}
    assert runner.token_to_sym[408065] == "INFY"
    assert not runner.hydrated
    for clock in ("09:14:59", "09:15:22"):
        stepup_signals.on_ticker_ticks(
            runner.user_id, runner.account_id,
            [{"instrument_token": 256265, "last_price": 25942.0,
              "exchange_timestamp": f"{DAY}T{clock}+05:30",
              "ohlc": {"open": 25937.9}}],
            unix_ms=int(_at(clock).timestamp()) * 1000 + 123)
    assert len(runner.next_queue) == 1
    stepup_signals._drain_next_ticks(runner)
    assert "NIFTY" in runner.next_book.symbols
    runner.tick_tape.flush_and_close(timeout_s=5)
    tape = stepup_tape.load_session_tape(DAY, runner.user_id, runner.account_id)
    assert [t.hms for t in tape.by_symbol["NIFTY"].ticks] == ["09:15:22"]


def test_next_minute_refresh_finishes_session_and_stops_after_full_coverage():
    runner = _runner()
    assert stepup_signals._next_minute_refresh_due(runner,_at("15:31:00"))
    runner.next_book.minute_proxy_as_of.update({
        sym:DAY+"T15:30:00+05:30" for sym in STEPUP_UNIVERSE_42})
    assert not stepup_signals._next_minute_refresh_due(runner,_at("15:31:00"))
    assert stepup_signals._next_minute_refresh_due(runner,_at("12:00:00"))
    assert not stepup_signals._next_minute_refresh_due(runner,_at("16:06:00"))


def test_history_request_gate_spaces_concurrent_request_starts(monkeypatch):
    monkeypatch.setattr(stepup_signals, "_HISTORICAL_INTERVAL_DELAY_S", 0.015)

    async def run():
        starts = []

        async def caller():
            await stepup_signals._pace_historical_request()
            starts.append(asyncio.get_running_loop().time())

        await asyncio.gather(*(caller() for _ in range(6)))
        assert len(starts) == 6
        assert all(b - a >= 0.014 for a, b in zip(starts, starts[1:]))

    asyncio.run(run())
    asyncio.run(run())


@pytest.mark.parametrize("complete", [True, False])
def test_history_distinguishes_partial_or_missing_candle_coverage(monkeypatch, complete, tmp_path):
    import os
    from app.services import stepup_minute_history_cache as cache

    # Every parametrized case needs its own durable archive. Otherwise the
    # successful case persists coverage which the missing-data case reuses.
    archive = tmp_path / 'minute-cache'
    archive.mkdir(mode=0o700)
    monkeypatch.setattr(cache, '_open', lambda scope, create=False: os.open(archive, os.O_RDONLY | os.O_DIRECTORY))
    monkeypatch.setattr(cache, 'MIN_FREE', 0)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat("2026-12-10T15:40:00+05:30").astimezone(tz)

    acct = SimpleNamespace(id="acc-1", user_id="default", is_paper=False,
                           connected=True, token_is_live=True, last_login_at_ms=1)
    day = "2026-12-09"
    symbol = STEPUP_UNIVERSE_42[0]

    class Client:
        async def get_historical(self, *args, **kwargs):
            return {"candles": []}

    async def acquire(_acct):
        return Client()

    async def tokens(_client):
        return {symbol: 1}

    monkeypatch.setattr(stepup_signals, "datetime", FixedDateTime)
    monkeypatch.setattr(cache, "datetime", FixedDateTime)
    assert cache.load(stepup_tape.scope_digest("default", "acc-1"), day) is None
    monkeypatch.setattr(stepup_signals, "is_trading_day", lambda *a: True)
    monkeypatch.setattr(stepup_signals.accounts, "get_active", lambda uid: acct)
    monkeypatch.setattr(stepup_signals.accounts, "is_sim_account", lambda a: False)
    monkeypatch.setattr(stepup_signals.accounts, "acquire_client", acquire)
    monkeypatch.setattr(stepup_signals, "_account_matches", lambda *a: True)
    monkeypatch.setattr(stepup_signals, "_resolve_tokens", tokens)
    monkeypatch.setattr(stepup_signals, "_HISTORICAL_INTERVAL_DELAY_S", 0.0)
    # Empty list means complete coverage with no qualifying signals, not missing data.
    monkeypatch.setattr(stepup_signals, "replay_completed_minutes",
                        lambda *a, **kw: [] if complete else None)
    user = UserContext(user_id="default", role="operator", view="live")
    response = asyncio.run(stepup_signals.get_history(user, day))
    assert response["reason"] == ("HISTORICAL_BROKER_DATA_PARTIAL" if complete
                                  else "HISTORICAL_BROKER_DATA_UNAVAILABLE")
    result = response["next_strategy"]
    assert result["minute_proxy_symbols"] == int(complete)
    assert len(result["minute_proxy_errors"]) == 42 - int(complete)
    assert not result["minute_proxy_signals"]
    assert result["live_execution"] is False


def test_current_history_reports_expired_login_not_missing_runner(monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat("2026-12-10T12:00:00+05:30").astimezone(tz)

    acct = SimpleNamespace(id="acc-1", user_id="default", is_paper=False,
                           connected=False, token_is_live=False, last_login_at_ms=1)
    monkeypatch.setattr(stepup_signals, "datetime", FixedDateTime)
    monkeypatch.setattr(stepup_signals, "is_trading_day", lambda *a: True)
    monkeypatch.setattr(stepup_signals.accounts, "get_active", lambda uid: acct)
    monkeypatch.setattr(stepup_signals.accounts, "is_sim_account", lambda a: False)
    user = UserContext(user_id="default", role="operator", view="live")
    response = asyncio.run(stepup_signals.get_history(user, "2026-12-10"))
    assert response["reason"] == "MARKET_DATA_LOGIN_REQUIRED"
    assert response["next_strategy"] is None


def test_current_history_does_not_mark_preopen_as_market_open(monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat("2026-12-10T09:00:00+05:30").astimezone(tz)

    acct = SimpleNamespace(id="acc-1", user_id="default", is_paper=False,
                           connected=True, token_is_live=True, last_login_at_ms=1)
    runner = stepup_signals.SessionRunner("default", "acc-1", 1, "2026-12-10")
    seen = []
    def snapshot(now, *, market_open, feed_blocked):
        seen.append(market_open)
        return {"live_execution": False}
    monkeypatch.setattr(runner.next_book, "snapshot", snapshot)
    monkeypatch.setattr(stepup_signals, "_runners", {("default", "acc-1"): runner})
    monkeypatch.setattr(stepup_signals, "datetime", FixedDateTime)
    monkeypatch.setattr(stepup_signals, "is_trading_day", lambda *a: True)
    monkeypatch.setattr(stepup_signals, "session_phase", lambda *a, **kw: "preopen")
    monkeypatch.setattr(stepup_signals.accounts, "get_active", lambda uid: acct)
    monkeypatch.setattr(stepup_signals.accounts, "is_sim_account", lambda a: False)
    user = UserContext(user_id="default", role="operator", view="live")
    response = asyncio.run(stepup_signals.get_history(user, "2026-12-10"))
    assert response["reason"] is None
    assert seen == [False]

def test_completed_minute_cache_avoids_broker_and_tape(monkeypatch):
    from app.services import stepup_minute_history_cache as cache

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat("2026-12-14T00:50:00+05:30").astimezone(tz)

    acct=SimpleNamespace(id="acc-1",user_id="default",is_paper=False,
                         connected=True,token_is_live=True,last_login_at_ms=1)
    monkeypatch.setattr(stepup_signals,"datetime",FixedDateTime)
    monkeypatch.setattr(stepup_signals,"is_trading_day",lambda *a:True)
    monkeypatch.setattr(stepup_signals.accounts,"get_active",lambda uid:acct)
    monkeypatch.setattr(stepup_signals.accounts,"is_sim_account",lambda a:False)
    def forbidden(*a,**kw):
        pytest.fail("completed cached history must not acquire broker or replay ticker tape")
    monkeypatch.setattr(stepup_signals.accounts,"acquire_client",forbidden)
    monkeypatch.setattr(stepup_tape,"load_session_tape",forbidden)
    empty={s:[] for s in STEPUP_UNIVERSE_42}
    monkeypatch.setattr(cache,"load",lambda *a:{"records":empty,"gate_audit":empty})
    user=UserContext(user_id="default",role="operator",view="live")
    result=asyncio.run(stepup_signals.get_history(user,"2026-12-11",minute_only=True))
    assert result["reason"] is None
    assert result["next_strategy"]["minute_proxy_symbols"]==42
    assert result["next_strategy"]["minute_cache_status"]=="RETAINED"
    assert result["next_strategy"]["minute_proxy_signals"]==[]
    assert result["next_strategy"]["minute_proxy_gate_audit"]["unified_qualified"] is False


def test_partial_minute_cache_only_fetches_missing_on_explicit_retry(monkeypatch):
    from app.services import stepup_minute_history_cache as cache
    class FixedDateTime(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls.fromisoformat("2026-12-14T00:50:00+05:30").astimezone(tz)
    acct=SimpleNamespace(id="acc-1",user_id="default",is_paper=False,
                         connected=True,token_is_live=True,last_login_at_ms=1)
    covered,missing=STEPUP_UNIVERSE_42[:2]
    calls=[]
    class Client:
        async def get_historical(self,token,*a,**kw):
            calls.append(token)
            return {"candles":[]}
    async def acquire(acct): return Client()
    async def tokens(client): return {covered:1,missing:2}
    monkeypatch.setattr(stepup_signals,"datetime",FixedDateTime)
    monkeypatch.setattr(stepup_signals,"is_trading_day",lambda *a:True)
    monkeypatch.setattr(stepup_signals.accounts,"get_active",lambda uid:acct)
    monkeypatch.setattr(stepup_signals.accounts,"is_sim_account",lambda a:False)
    monkeypatch.setattr(stepup_signals.accounts,"acquire_client",acquire)
    monkeypatch.setattr(stepup_signals,"_account_matches",lambda *a:True)
    monkeypatch.setattr(stepup_signals,"_resolve_tokens",tokens)
    monkeypatch.setattr(stepup_signals,"_HISTORICAL_INTERVAL_DELAY_S",0)
    monkeypatch.setattr(stepup_signals,"replay_completed_minutes",lambda *a,**kw:[])
    monkeypatch.setattr(cache,"load",lambda *a:{"records":{covered:[]},"gate_audit":{covered:[]}})
    monkeypatch.setattr(cache,"save",lambda scope,day,records,audit:{"records":records,"gate_audit":audit})
    user=UserContext(user_id="default",role="operator",view="live")
    first=asyncio.run(stepup_signals.get_history(user,"2026-12-11",minute_only=True))
    assert first["next_strategy"]["minute_proxy_symbols"]==1
    assert calls==[]
    second=asyncio.run(stepup_signals.get_history(user,"2026-12-11",minute_only=True,refresh=True))
    assert second["next_strategy"]["minute_proxy_symbols"]==2
    assert calls==[2]


def test_minute_cache_atomic_merge_and_policy_identity(tmp_path,monkeypatch):
    from app.services import stepup_minute_history_cache as cache
    import os
    day=(datetime.now(cache.IST).date()-timedelta(days=1)).isoformat()
    scope="a"*24
    root=tmp_path/"cache"
    root.mkdir(mode=0o700)
    # Exercise real filesystem serialization/rename, not physical card identity.
    monkeypatch.setattr(cache,"_open",lambda scope,create=False:os.open(root,os.O_RDONLY|os.O_DIRECTORY))
    monkeypatch.setattr(cache,"MIN_FREE",0)
    a,b=STEPUP_UNIVERSE_42[:2]
    assert cache.load(scope,day) is None
    first=cache.save(scope,day,{a:[]},{a:[]})
    assert first["records"]=={a:[]}
    second=cache.save(scope,day,{b:[]},{b:[]})
    assert second["records"]=={a:[],b:[]}
    assert cache.load(scope,day)==second
    assert (root/(day+".json")).stat().st_mode&0o077==0
    with pytest.raises(ValueError,match="identity"):
        cache.load("b"*24,day)
    monkeypatch.setattr(cache,"POLICY","changed")
    assert cache.load(scope,day) is None


def test_minute_cache_does_not_create_root_fallback_without_marker(tmp_path,monkeypatch):
    from app.services import stepup_minute_history_cache as cache
    monkeypatch.setattr(cache.Path,"home",classmethod(lambda cls:tmp_path))
    day=(datetime.now(cache.IST).date()-timedelta(days=1)).isoformat()
    with pytest.raises(OSError):
        cache.save("a"*24,day,{STEPUP_UNIVERSE_42[0]:[]},{STEPUP_UNIVERSE_42[0]:[]})
    assert list(tmp_path.iterdir())==[]


@pytest.mark.parametrize("hour", [0, 10])
def test_cold_minute_history_read_never_fetches_broker(monkeypatch,hour):
    from app.services import stepup_minute_history_cache as cache
    class FixedDateTime(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls(2026,12,14,hour,50,tzinfo=cache.IST).astimezone(tz)
    acct=SimpleNamespace(id="acc-1",user_id="default",is_paper=False,
                         connected=True,token_is_live=True,last_login_at_ms=1)
    monkeypatch.setattr(stepup_signals,"datetime",FixedDateTime)
    monkeypatch.setattr(stepup_signals,"is_trading_day",lambda *a:True)
    monkeypatch.setattr(stepup_signals.accounts,"get_active",lambda uid:acct)
    monkeypatch.setattr(stepup_signals.accounts,"is_sim_account",lambda a:False)
    monkeypatch.setattr(cache,"load",lambda *a:None)
    def forbidden(*a,**kw):
        pytest.fail("passive history read must not acquire broker, replay tape or write cache")
    monkeypatch.setattr(stepup_signals.accounts,"acquire_client",forbidden)
    monkeypatch.setattr(stepup_tape,"load_session_tape",forbidden)
    monkeypatch.setattr(cache,"save",forbidden)
    user=UserContext(user_id="default",role="operator",view="live")
    result=asyncio.run(stepup_signals.get_history(user,"2026-12-11",minute_only=True))
    assert result["reason"]=="HISTORICAL_RECONSTRUCTION_NOT_RETAINED"
    assert result["next_strategy"]["minute_proxy_symbols"]==0
    assert result["next_strategy"]["minute_cache_status"]=="NOT_RETAINED"
    assert result["next_strategy"]["live_execution"] is False
    if hour==10:
        retry=asyncio.run(stepup_signals.get_history(user,"2026-12-11",minute_only=True,refresh=True))
        assert retry["reason"]=="HISTORICAL_RECOVERY_DEFERRED_DURING_MARKET"



def test_php_settlement_ticker_and_replay_do_not_advance_regular_state():
    from datetime import timedelta
    candles = [_bar((_at("09:15:00") + timedelta(minutes=i)).strftime("%H:%M:%S"))
               for i in range(375)]
    late = stepup_tape.TapeTick(ts_s=int(_at("16:20:29").timestamp()),
        hms="16:20:29", ltp=26100., session_open=25937.9, causal=True,
        from_post_close_feed=True, source="ticker")
    tape = stepup_tape.LoadedSessionTape({"NIFTY": stepup_tape.SymbolTape(None, [late])}, [], 1)
    runner = _runner()
    assert stepup_signals._replay_symbol_hybrid(runner, "NIFTY", candles + [
        _bar("15:30:00", 25942., 26100., 25940., 26100.)], tape, {}, _at("17:00:00"))
    st = runner.engine.get_state("NIFTY")
    assert st.entry_label == "open" and st.last_ts == "15:30:00"
    assert runner.settlement_observations["NIFTY"] == ("16:20:29", 26100., "ticker")
    before = vars(st).copy()
    runner.token_to_sym[256265] = "NIFTY"
    runner.tick_queue.append((256265, late))
    stepup_signals._drain_live_ticks(runner)
    assert vars(st) == before and runner.engine.get_state("NIFTY") is st


def test_php_opening_tick_replay_preserves_recorded_crossing():
    def sample(hms, px):
        ts = int(_at(hms).timestamp())
        return stepup_tape.TapeTick(ts_s=ts, hms=hms, ltp=px,
            session_open=25937.9, causal=True, source="ticker", received_ms=ts*1000+123)
    ticks = [sample("09:15:01", 25942.), sample("09:15:20", 26005.)]
    tape = stepup_tape.LoadedSessionTape({"NIFTY": stepup_tape.SymbolTape(None, ticks)}, [], 2)
    runner = _runner()
    assert stepup_signals._replay_symbol_hybrid(runner, "NIFTY", [
        _bar("09:15:00", 25937.9, 26005., 25930., 25995.)], tape, {}, _at("09:16:00"))
    st = runner.engine.get_state("NIFTY")
    assert st.entry_label == "high1" and st.signal_time == "09:15:20"
    assert runner.live_open_seeded == {"NIFTY"}
    assert runner.recorded_ticks_used == 2


def test_php_bse_geometry_discrepancy_is_not_silently_retuned():
    from app.engines.stepup import compute_level
    # 14-Dec report, one unsynchronized observation; not a calibration dataset.
    assert compute_level(4090, 1, "stock") == 4128
    assert compute_level(4090, 1, "stock") != 4135
