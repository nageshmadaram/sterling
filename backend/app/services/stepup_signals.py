"""Read-only Sterling StepUp V4 signal runtime powered by active Kite data.

Streams 42-instrument real-time KiteTicker ticks, persists today's observed
ticks cleanly per tenant/account (`stepup_tape`), and replays recorded live
ticks with gap-only 1-minute Kite historical backfill for missed downtime.
Never submits orders or reads synthetic/external feeds.
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
import logging
import time as _time
from typing import Any, Mapping, Optional
from zoneinfo import ZoneInfo

from app.core.auth import UserContext
from app.engines.stepup import (
    KITE_SYMBOL_MAP,
    STEPUP_UNIVERSE_42,
    StepUpLadderEngine,
    project_row,
    sort_stepup_rows,
)
from app.services import db, stepup_tape
from app.services.exchanges.kite import accounts, ticker_manager
from app.services.exchanges.kite.errors import KiteError, KiteNetworkError, KitePermissionError, KiteTokenError
from app.services.kite_engine.market_hours import is_trading_day, session_phase

IST = ZoneInfo("Asia/Kolkata")
_log = logging.getLogger(__name__)
_HISTORICAL_INTERVAL_DELAY_S = 0.36
_HISTORICAL_CONCURRENCY = 2
_MAX_LIVE_TICKS = 20_000
_STEPUP_TICKER_OWNER = "stepup"


@dataclass
class SessionRunner:
    """In-memory per-account, per-session StepUp engine, tape, and market-data cache."""

    user_id: str
    account_id: str
    login_stamp: int
    session_date: str
    engine: StepUpLadderEngine = field(
        default_factory=lambda: StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
    )
    tokens: dict[str, int] = field(default_factory=dict)
    token_to_sym: dict[int, str] = field(default_factory=dict)
    quotes: dict[str, dict[str, Any]] = field(default_factory=dict)
    hydrated: set[str] = field(default_factory=set)
    live_open_seeded: set[str] = field(default_factory=set)
    data_sources: dict[str, str] = field(default_factory=dict)
    close_settled_labels: dict[str, tuple[str, str]] = field(default_factory=dict)
    last_bar_ts_s: dict[str, int] = field(default_factory=dict)
    tick_queue: deque[tuple[int, float, str, int, bool, Optional[str]]] = field(
        default_factory=lambda: deque(maxlen=_MAX_LIVE_TICKS)
    )
    hydrate_task: Optional[asyncio.Task[None]] = None
    hydrate_error: Optional[str] = None
    last_updated_hms: Optional[str] = None
    prebar_retry_after: float = 0.0
    ticker_subscribed: bool = False
    tick_tape: Optional[stepup_tape.SessionTickTape] = None
    backfill_1m_bars_used: int = 0
    recorded_ticks_used: int = 0
    live_ticks_applied: int = 0


_runners: dict[tuple[str, str], SessionRunner] = {}
_lock = asyncio.Lock()


def _close_runner_resources(runner: SessionRunner) -> None:
    if runner.hydrate_task is not None and not runner.hydrate_task.done():
        runner.hydrate_task.cancel()
    if runner.tick_tape is not None:
        runner.tick_tape.flush_and_close()
        runner.tick_tape = None


def clear() -> None:
    """Cancel background tasks, flush session tick tapes, and clear cached state."""
    for runner in list(_runners.values()):
        _close_runner_resources(runner)
    _runners.clear()


async def stop() -> None:
    """Release KiteTicker StepUp subscriptions gracefully and clear state."""
    for runner in list(_runners.values()):
        if runner.ticker_subscribed and runner.tokens:
            try:
                await ticker_manager.release(
                    runner.user_id,
                    list(runner.tokens.values()),
                    owner=_STEPUP_TICKER_OWNER,
                )
            except Exception:  # noqa: BLE001 - best-effort shutdown cleanup
                pass
    clear()


def _resolve_session_date(now_ist: datetime) -> date:
    """Return active trading session date (falling back prior to 09:15 or holidays)."""
    d = now_ist.date()
    try:
        today_open = is_trading_day(d, "NSE")
    except Exception:
        today_open = d.weekday() < 5
    if today_open and now_ist.time() >= time(9, 15):
        return d
    for offset in range(1, 14):
        cand = d - timedelta(days=offset)
        try:
            if is_trading_day(cand, "NSE"):
                return cand
        except Exception:
            if cand.weekday() < 5:
                return cand
    return d


def _parse_ts(val: object) -> Optional[datetime]:
    """Parse Kite ISO string, space-separated timestamp, or datetime into IST."""
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.astimezone(IST) if val.tzinfo else val.replace(tzinfo=IST)
    try:
        dt = datetime.fromisoformat(str(val).strip())
    except ValueError:
        return None
    return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)


def _quote_key(sym: str) -> str:
    exch, tsym, _ = KITE_SYMBOL_MAP[sym]
    return f"{exch}:{tsym}"


def _connection_reason(user: UserContext) -> tuple[Optional[Any], Optional[str]]:
    """Validate user workspace and return active real broker account or block reason."""
    if user.view == "simulation" or not user.user_id:
        return None, "REAL_WORKSPACE_REQUIRED"
    acct = accounts.get_active(user.user_id)
    if acct is None or acct.user_id != user.user_id or acct.is_paper or accounts.is_sim_account(acct):
        return None, "MARKET_DATA_ACCOUNT_REQUIRED"
    if not acct.connected or getattr(acct, "token_is_live", None) is not True:
        return acct, "MARKET_DATA_LOGIN_REQUIRED"
    stamp = getattr(acct, "last_login_at_ms", None)
    if type(stamp) is not int or stamp <= 0:
        return acct, "MARKET_DATA_LOGIN_REQUIRED"
    return acct, None


def _account_matches(user_id: str, account_id: str, stamp: int, client: Any = None) -> bool:
    acct = accounts.get_active(user_id)
    if (
        acct is None
        or acct.user_id != user_id
        or str(acct.id) != account_id
        or acct.is_paper
        or accounts.is_sim_account(acct)
        or not acct.connected
        or getattr(acct, "token_is_live", None) is not True
        or getattr(acct, "last_login_at_ms", None) != stamp
    ):
        return False
    if client is not None and not accounts.client_is_current(client, user_id=user_id):
        return False
    return True


def _hms_to_epoch(session_date: str, hms: str) -> int:
    return int(datetime.fromisoformat(f"{session_date}T{hms}+05:30").timestamp())


def on_ticker_ticks(
    user_id: str,
    account_id: Optional[str],
    ticks: list[dict[str, Any]],
    *,
    unix_ms: int,
) -> None:
    """Non-blocking passive hook called from KiteTicker fan-out thread/task."""
    if not account_id or not ticks:
        return
    runner = _runners.get((user_id, str(account_id)))
    if runner is None:
        return
    fallback_dt = datetime.fromtimestamp(unix_ms / 1000.0, tz=IST)
    fallback_hms = fallback_dt.strftime("%H:%M:%S")
    fallback_same_day = fallback_dt.date().isoformat() == runner.session_date
    for tick in ticks:
        tok = tick.get("instrument_token")
        ltp = tick.get("last_price")
        if type(tok) is not int or tok not in runner.token_to_sym or not isinstance(ltp, (int, float)) or ltp <= 0:
            continue
        ltt_dt = _parse_ts(tick.get("last_trade_time"))
        ex_ts = _parse_ts(tick.get("exchange_timestamp"))
        # Drop stale ticks explicitly tagged with a non-session date (e.g. previous day's cache)
        if ltt_dt is not None and ltt_dt.date().isoformat() != runner.session_date:
            if ex_ts is None or ex_ts.date().isoformat() != runner.session_date:
                continue
        elif ex_ts is not None and ex_ts.date().isoformat() != runner.session_date:
            continue
        elif (ltt_dt is None and ex_ts is None) and (not fallback_same_day or fallback_hms < "09:15:00"):
            continue
        hms, ts_s, note, post_close_tick = _extract_quote_timing(
            tick, runner.session_date, fallback_hms
        )
        runner.tick_queue.append((tok, float(ltp), hms, ts_s, post_close_tick, note))


async def _resolve_tokens(client: Any) -> dict[str, int]:
    """Resolve Kite numeric instrument tokens for all 42 StepUp instruments."""
    by_exch_sym: dict[tuple[str, str], int] = {}

    for exch in ("NSE", "BSE"):
        rows: list[dict[str, Any]] = []
        try:
            rows = await client.get_pcr_instrument_master(exch)
        except Exception:
            rows = []
        if not rows:
            try:
                rows = await client.search_instruments("", exch, limit=1_000_000)
            except Exception:
                rows = []
        for row in rows or ():
            tsym = str(row.get("tradingsymbol") or "").upper()
            seg = str(row.get("segment") or "").upper()
            tok = row.get("instrument_token")
            if tsym and type(tok) is int and seg in {exch, "INDICES", f"{exch}-INDICES"}:
                by_exch_sym.setdefault((exch, tsym), tok)

    tokens: dict[str, int] = {}
    for sym in STEPUP_UNIVERSE_42:
        exch, tsym, _ = KITE_SYMBOL_MAP[sym]
        tok = by_exch_sym.get((exch, tsym.upper()))
        if tok is not None:
            tokens[sym] = tok
            continue
        try:
            hits = await client.search_instruments(tsym, exch, limit=20)
        except Exception:
            hits = []
        for row in hits or ():
            if str(row.get("tradingsymbol") or "").upper() == tsym.upper() and type(row.get("instrument_token")) is int:
                tokens[sym] = int(row["instrument_token"])
                break
    return tokens


async def _ensure_ticker_subscription(runner: SessionRunner) -> None:
    """Subscribe all resolved StepUp tokens on KiteTicker when real account is registered."""
    if runner.ticker_subscribed or not runner.tokens:
        return
    if accounts.get(runner.user_id, runner.account_id) is None:
        return
    try:
        res = await ticker_manager.subscribe(
            runner.user_id,
            list(runner.tokens.values()),
            mode="quote",
            owner=_STEPUP_TICKER_OWNER,
        )
        runner.ticker_subscribed = bool(res.get("ok"))
    except Exception as exc:  # noqa: BLE001 - polling still functions if socket unavailable
        _log.debug("StepUp ticker subscribe skipped/failed (%s): %s", runner.user_id, exc)


def _extract_quote_timing(
    q: Mapping[str, Any],
    session_date: str,
    default_hms: str,
) -> tuple[str, int, Optional[str], bool]:
    """Extract (engine_hms, ts_s, note_or_none, is_post_close_snapshot)."""
    ltt_dt = _parse_ts(q.get("last_trade_time"))
    if ltt_dt is not None and ltt_dt.date().isoformat() == session_date:
        hms = ltt_dt.strftime("%H:%M:%S")
        if hms > "16:00:00":
            return (
                "15:40:00",
                _hms_to_epoch(session_date, "15:40:00"),
                f"Settled after 15:30 market close (Kite feed {hms})",
                True,
            )
        note = f"NSE post-close session fill at {hms}" if hms > "15:40:00" else None
        return hms, int(ltt_dt.timestamp()), note, False

    ts_raw = q.get("exchange_timestamp") if q.get("exchange_timestamp") is not None else q.get("timestamp")
    ts_dt = _parse_ts(ts_raw)
    if ts_dt is not None and ts_dt.date().isoformat() == session_date:
        hms = ts_dt.strftime("%H:%M:%S")
        if ts_dt.time() > time(15, 40, 0):
            return (
                "15:40:00",
                _hms_to_epoch(session_date, "15:40:00"),
                f"Settled after 15:30 market close (Kite feed {hms})",
                True,
            )
        return hms, int(ts_dt.timestamp()), None, False

    if default_hms > "15:40:00":
        return (
            "15:40:00",
            _hms_to_epoch(session_date, "15:40:00"),
            f"Settled after 15:30 market close (Kite feed {default_hms})",
            True,
        )
    return default_hms, _hms_to_epoch(session_date, default_hms), None, False


def _update_close_settled_label(
    runner: SessionRunner,
    sym: str,
    engine_hms: str,
    post_close_idx: bool,
    note: Optional[str],
) -> None:
    """Record clean close-settlement label/tooltip or clear override on normal intraday trigger."""
    if post_close_idx:
        runner.close_settled_labels[sym] = (
            "15:30+ Close",
            note or "Settled after 15:30 market close",
        )
    elif note:
        runner.close_settled_labels[sym] = (engine_hms, note)
    else:
        runner.close_settled_labels.pop(sym, None)


def _ensure_tape_writer(runner: SessionRunner) -> stepup_tape.SessionTickTape:
    if runner.tick_tape is None:
        runner.tick_tape = stepup_tape.SessionTickTape(
            runner.session_date, runner.user_id, runner.account_id
        )
    return runner.tick_tape


def _apply_quote_sample(runner: SessionRunner, sym: str, q: Mapping[str, Any], default_hms: str) -> None:
    """Feed latest quote LTP onto already-hydrated symbols cleanly without skipping 09:15 replay."""
    if not q or sym not in runner.hydrated:
        return
    ltp = q.get("last_price")
    ohlc = q.get("ohlc") if isinstance(q.get("ohlc"), Mapping) else {}
    s_open = ohlc.get("open")
    if not isinstance(ltp, (int, float)) or ltp <= 0 or not isinstance(s_open, (int, float)) or s_open <= 0:
        return

    engine_hms, ts_s, note, post_close_idx = _extract_quote_timing(q, runner.session_date, default_hms)
    st = runner.engine.get_state(sym)
    if st is None or not st.active:
        return
    if st.last_ts and engine_hms < st.last_ts:
        engine_hms = st.last_ts
        ts_s = max(ts_s, _hms_to_epoch(runner.session_date, engine_hms))

    try:
        _, events, _ = runner.engine.on_tick(
            symbol=sym,
            ltp=ltp,
            session_open=st.session_open,
            session_date=runner.session_date,
            ts=engine_hms,
            day_high=ohlc.get("high"),
            day_low=ohlc.get("low"),
        )
    except ValueError:
        return

    if events:
        _update_close_settled_label(runner, sym, engine_hms, post_close_idx, note)

    if "09:15:00" <= engine_hms <= "16:00:00":
        tape = _ensure_tape_writer(runner)
        tape.record_tick(
            sym=sym,
            ltp=float(ltp),
            hms=engine_hms,
            ts_s=ts_s,
            session_open=float(st.session_open),
            post_close_feed=post_close_idx,
            close_note=note,
        )


def _drain_live_ticks(runner: SessionRunner) -> None:
    """Apply buffered KiteTicker live ticks chronologically onto hydrated states & persist to tape."""
    tape = _ensure_tape_writer(runner) if runner.hydrated else None
    while runner.tick_queue:
        tok, ltp, hms, ts_s, post_close_tick, c_note = runner.tick_queue.popleft()
        sym = runner.token_to_sym.get(tok)
        if not sym or sym not in runner.hydrated:
            continue
        st = runner.engine.get_state(sym)
        if st is None or not st.active:
            continue
        if st.last_ts and hms < st.last_ts:
            hms = st.last_ts
            ts_s = max(ts_s, _hms_to_epoch(runner.session_date, hms))
        try:
            _, events, _ = runner.engine.on_tick(
                symbol=sym,
                ltp=ltp,
                session_open=st.session_open,
                session_date=runner.session_date,
                ts=hms,
            )
            runner.live_ticks_applied += 1
            if runner.data_sources.get(sym) == "backfill_1m":
                runner.data_sources[sym] = "hybrid_tape_and_1m"
            if events:
                _update_close_settled_label(runner, sym, hms, post_close_tick, c_note)
            if tape is not None and "09:15:00" <= hms <= "16:00:00":
                tape.record_tick(
                    sym=sym,
                    ltp=ltp,
                    hms=hms,
                    ts_s=ts_s,
                    session_open=float(st.session_open),
                    post_close_feed=post_close_tick,
                    close_note=c_note,
                )
        except ValueError:
            pass


def _parse_1m_candles(session_date: str, candles: list[Any]) -> list[tuple[int, str, float, float, float, float]]:
    parsed: list[tuple[int, str, float, float, float, float]] = []
    for raw in candles or ():
        if not isinstance(raw, (list, tuple)) or len(raw) < 5:
            continue
        dt = _parse_ts(raw[0])
        if dt is None or dt.date().isoformat() != session_date:
            continue
        if dt.time() < time(9, 15) or dt.time() > time(15, 35):
            continue
        parsed.append((
            int(dt.timestamp()),
            dt.strftime("%H:%M:%S"),
            float(raw[1]),
            float(raw[2]),
            float(raw[3]),
            float(raw[4]),
        ))
    parsed.sort(key=lambda item: item[0])
    return parsed


def _replay_symbol_hybrid(
    runner: SessionRunner,
    sym: str,
    candles: list[Any],
    loaded_tape: stepup_tape.LoadedSessionTape,
    quote: Mapping[str, Any],
    now_ist: datetime,
) -> bool:
    """Replay persisted real ticks plus gap-only 1m OHLC backfill cleanly without losing live ticks."""
    parsed_1m = _parse_1m_candles(runner.session_date, candles)
    sym_tape = loaded_tape.by_symbol.get(sym)
    ohlc = quote.get("ohlc") if isinstance(quote.get("ohlc"), Mapping) else {}
    q_open = ohlc.get("open")
    q_ltp = quote.get("last_price")

    has_live_open = bool(sym_tape and sym_tape.open_anchor and sym_tape.open_anchor.live_open)
    if sym in runner.live_open_seeded and runner.engine.get_state(sym) is not None:
        return True

    if has_live_open and sym_tape and sym_tape.open_anchor:
        anchor = sym_tape.open_anchor
        session_open = float(q_open) if isinstance(q_open, (int, float)) and q_open > 0 else anchor.session_open
        local_engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
        local_engine.seed_from_open_bar(
            symbol=sym,
            session_date=runner.session_date,
            session_open=session_open,
            bar0_close=anchor.ltp,
            ts=anchor.hms,
        )
        runner.live_open_seeded.add(sym)
        bar0_covered_live = True
        min_tick_ts = anchor.ts_s
    elif parsed_1m:
        bar0_ts, _, bar0_o, bar0_h, bar0_l, bar0_c = parsed_1m[0]
        session_open = float(q_open) if isinstance(q_open, (int, float)) and q_open > 0 else bar0_o
        local_engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
        local_engine.seed_from_open_bar(
            symbol=sym,
            session_date=runner.session_date,
            session_open=session_open,
            bar0_close=bar0_c,
            ts="09:15:20",
            day_high=bar0_h,
            day_low=bar0_l,
        )
        runner.backfill_1m_bars_used += 1
        bar0_covered_live = False
        min_tick_ts = bar0_ts + 59
    else:
        # Inside live opening minute before 09:16:15 when zero closed 1m bars exist yet
        if (
            now_ist.date().isoformat() == runner.session_date
            and time(9, 15, 20) <= now_ist.time() < time(9, 16, 15)
            and isinstance(q_ltp, (int, float)) and q_ltp > 0
            and isinstance(q_open, (int, float)) and q_open > 0
        ):
            hms = now_ist.strftime("%H:%M:%S")
            local_engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
            local_engine.seed_from_open_bar(
                symbol=sym,
                session_date=runner.session_date,
                session_open=float(q_open),
                bar0_close=float(q_ltp),
                ts=hms,
                day_high=ohlc.get("high"),
                day_low=ohlc.get("low"),
            )
            st = local_engine.get_state(sym)
            if st is not None:
                runner.engine._states[sym] = st  # noqa: SLF001
            # Started at the very beginning of the opening minute: preserve live tick stream
            if now_ist.time() <= time(9, 15, 35):
                runner.live_open_seeded.add(sym)
                runner.hydrated.add(sym)
                runner.data_sources[sym] = "live_open"
                _ensure_tape_writer(runner).record_open(
                    sym=sym,
                    session_open=float(q_open),
                    ltp=float(q_ltp),
                    hms=hms,
                    ts_s=int(now_ist.timestamp()),
                    live_open=True,
                )
                return True
            return False
        return False

    # Merge chronologically: real recorded ticks + ONLY 1m bars outside continuous online tape windows
    events_stream: list[tuple[int, int, int, str, tuple[float, ...], Optional[float], Optional[float], bool, Optional[str]]] = []
    seq = 0
    gap_bars = 0
    ticks_replayed = 0
    run_high: Optional[float] = None
    run_low: Optional[float] = None

    for idx, (ts_s, hms, o, h, l, c) in enumerate(parsed_1m):
        if idx == 0:
            run_high, run_low = h, l
            continue
        # Skip 1m bar when Sterling was continuously online recording real ticks for that minute
        if loaded_tape.online_windows and stepup_tape.timestamp_covered(loaded_tape.online_windows, ts_s + 30):
            continue
        run_high = h if run_high is None else max(run_high, h)
        run_low = l if run_low is None else min(run_low, l)
        events_stream.append((ts_s, 0, seq, hms, (o, h, l, c), run_high, run_low, False, None))
        seq += 1
        gap_bars += 1

    if sym_tape:
        for tick in sym_tape.ticks:
            if tick.ts_s <= min_tick_ts and not bar0_covered_live:
                continue
            events_stream.append((
                tick.ts_s, 1, seq, tick.hms, (tick.ltp,), None, None,
                tick.from_post_close_feed, tick.close_note,
            ))
            seq += 1
            ticks_replayed += 1

    events_stream.sort(key=lambda item: (item[0], item[1], item[2]))

    last_ts_s = min_tick_ts
    last_hms = local_engine.get_state(sym).last_ts if local_engine.get_state(sym) else "09:15:20"
    for ts_s, kind_pri, _, hms, prices, dh, dl, post_close_tick, c_note in events_stream:
        use_hms = hms if (last_hms is None or hms >= last_hms) else last_hms
        for px in prices:
            _, evs, _ = local_engine.on_tick(
                symbol=sym,
                ltp=px,
                session_open=session_open,
                session_date=runner.session_date,
                ts=use_hms,
                day_high=dh,
                day_low=dl,
            )
            if evs and kind_pri == 1:
                _update_close_settled_label(runner, sym, use_hms, post_close_tick, c_note)
        last_hms = use_hms
        last_ts_s = ts_s

    replayed = local_engine.get_state(sym)
    if replayed is not None:
        runner.engine._states[sym] = replayed  # noqa: SLF001
    runner.last_bar_ts_s[sym] = last_ts_s
    runner.hydrated.add(sym)
    runner.backfill_1m_bars_used += gap_bars
    runner.recorded_ticks_used += ticks_replayed
    if ticks_replayed > 0 and gap_bars == 0 and (bar0_covered_live or not parsed_1m):
        runner.data_sources[sym] = "live_ticks"
    elif ticks_replayed > 0:
        runner.data_sources[sym] = "hybrid_tape_and_1m"
    else:
        runner.data_sources[sym] = "backfill_1m"
    return True


async def _hydrate_session(runner: SessionRunner, client: Any) -> None:
    """Hydrate all StepUp symbols from real recorded tick tape + gap-only 1m Kite candles."""
    sem = asyncio.Semaphore(_HISTORICAL_CONCURRENCY)
    frm = f"{runner.session_date} 09:15:00"
    to = f"{runner.session_date} 15:35:00"
    loaded_tape = await asyncio.to_thread(
        stepup_tape.load_session_tape, runner.session_date, runner.user_id, runner.account_id
    )
    tape_writer = _ensure_tape_writer(runner)
    tape_writer.seed_existing_keys(loaded_tape)

    now_ist = datetime.now(IST)
    session_start_s = _hms_to_epoch(runner.session_date, "09:15:00")
    provisional_seen = False

    async def _one(sym: str) -> None:
        nonlocal provisional_seen
        if sym in runner.hydrated:
            return
        sym_tape = loaded_tape.by_symbol.get(sym)
        has_live_open = bool(sym_tape and sym_tape.open_anchor and sym_tape.open_anchor.live_open)
        candles: list[Any] = []
        # Skip REST historical completely only when Sterling continuously recorded live from 09:15
        need_hist = True
        if has_live_open and loaded_tape.online_windows:
            first_w_start, last_w_end = loaded_tape.online_windows[0][0], loaded_tape.online_windows[-1][1]
            # Check single unbroken window from <= 09:15:35 up to closed/current time
            target_end = min(int(now_ist.timestamp()), _hms_to_epoch(runner.session_date, "15:29:00"))
            if len(loaded_tape.online_windows) == 1 and first_w_start <= session_start_s + 35 and last_w_end >= target_end - 75:
                need_hist = False

        if need_hist:
            tok = runner.tokens.get(sym)
            if tok is None:
                return
            async with sem:
                if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                    return
                await asyncio.sleep(_HISTORICAL_INTERVAL_DELAY_S)
                try:
                    resp = await client.get_historical(tok, "minute", frm, to, continuous=False, oi=False)
                except (KiteTokenError, KitePermissionError):
                    raise
                except (KiteNetworkError, KiteError, Exception) as exc:
                    _log.warning("StepUp 1m fetch failed for %s (%s): %s", sym, runner.user_id, exc)
                    runner.hydrate_error = "HISTORICAL_DATA_PARTIAL"
                    return
                if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                    return
                candles = resp.get("candles", []) if isinstance(resp, dict) else []

        quote = runner.quotes.get(_quote_key(sym), {})
        if not _replay_symbol_hybrid(runner, sym, candles, loaded_tape, quote, datetime.now(IST)):
            now_cur = datetime.now(IST)
            if (
                now_cur.date().isoformat() == runner.session_date
                and time(9, 15, 20) <= now_cur.time() < time(9, 16, 15)
            ):
                provisional_seen = True

    try:
        if not runner.tokens:
            tokens = await _resolve_tokens(client)
            if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                return
            runner.tokens = tokens
            runner.token_to_sym = {tok: sym for sym, tok in tokens.items()}
        await _ensure_ticker_subscription(runner)
        runner.hydrate_error = None
        await asyncio.gather(*(_one(sym) for sym in STEPUP_UNIVERSE_42), return_exceptions=False)
        runner.prebar_retry_after = (_time.monotonic() + 15.0) if provisional_seen else 0.0
        now_hms = datetime.now(IST).strftime("%H:%M:%S")
        _drain_live_ticks(runner)
        for sym in STEPUP_UNIVERSE_42:
            _apply_quote_sample(runner, sym, runner.quotes.get(_quote_key(sym), {}), now_hms)
    except asyncio.CancelledError:
        raise
    except (KiteTokenError, KitePermissionError):
        runner.hydrate_error = "BROKER_SESSION_EXPIRED"
    except (KiteNetworkError, KiteError, Exception) as exc:
        _log.warning("StepUp background hydration partial/failed for %s: %s", runner.user_id, exc)
        runner.hydrate_error = "HISTORICAL_DATA_PARTIAL"


async def supervise() -> None:
    """Keep active real Kite StepUp runners subscribed to KiteTicker and recording ticks."""
    while True:
        sleep_s = 15.0
        try:
            if db.is_initialized():
                now_ist = datetime.now(IST)
                in_window = (
                    is_trading_day(now_ist.date(), "NSE")
                    and time(9, 14, 0) <= now_ist.time() <= time(16, 5, 0)
                )
                if in_window:
                    live_accts = [
                        a for a in accounts.live_accounts()
                        if not a.is_paper and a.connected and getattr(a, "token_is_live", None) is True
                    ]
                    if live_accts:
                        sleep_s = 2.0
                    for acct in live_accts:
                        user = UserContext(user_id=acct.user_id)
                        key = (acct.user_id, str(acct.id))
                        runner = _runners.get(key)
                        if runner is None or len(runner.hydrated) < len(STEPUP_UNIVERSE_42):
                            await get_signals(user, account_id=str(acct.id))
                        else:
                            await _ensure_ticker_subscription(runner)
                            _drain_live_ticks(runner)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - background supervisor must stay resilient
            _log.debug("StepUp supervise cycle error: %s", exc)
            sleep_s = 15.0
        await asyncio.sleep(sleep_s)


async def get_signals(
    user: UserContext,
    *,
    account_id: Optional[str] = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Return read-only StepUp signals, quotes, and BUY/SELL tables for the active Kite session."""
    now_ist = datetime.now(IST)
    session_dt = _resolve_session_date(now_ist)
    session_str = session_dt.isoformat()
    phase = session_phase(now_ist, exchange="NSE")
    market_open = phase in ("continuous", "special_continuous")

    base: dict[str, Any] = {
        "mode": "SIGNALS",
        "live_execution": False,
        "account_id": None,
        "session_date": session_str,
        "session_phase": phase,
        "market_open": market_open,
        "updated_time": now_ist.strftime("%H:%M:%S"),
        "hydrated_count": 0,
        "total_count": len(STEPUP_UNIVERSE_42),
        "hydrating": False,
        "reason": None,
        "hydrate_error": None,
        "provenance": {
            "source": "zerodha_kite",
            "synthetic": False,
            "ticker_subscribed": False,
            "live_open_symbols": 0,
            "live_tick_symbols": 0,
            "recorded_ticks_replayed": 0,
            "live_ticks_applied": 0,
            "backfill_1m_bars": 0,
        },
        "buy_count": 0,
        "sell_count": 0,
        "abstained_count": 0,
        "buy_rows": [],
        "sell_rows": [],
        "pending_rows": [],
    }

    acct, block_reason = _connection_reason(user)
    if block_reason is not None or acct is None:
        return {**base, "reason": block_reason}

    acct_id = str(acct.id)
    if account_id is not None and account_id != acct_id:
        return {**base, "reason": "ACCOUNT_CHANGED"}
    stamp = acct.last_login_at_ms
    base["account_id"] = acct_id

    try:
        client = await accounts.acquire_client(acct)
        if not _account_matches(user.user_id, acct_id, stamp, client):
            return {**base, "reason": "ACCOUNT_CHANGED"}
        keys = [_quote_key(sym) for sym in STEPUP_UNIVERSE_42]
        quotes_raw = await client.get_quote(keys)
    except KiteTokenError:
        return {**base, "reason": "BROKER_SESSION_EXPIRED_OR_UNKNOWN"}
    except KitePermissionError:
        return {**base, "reason": "BROKER_MARKET_DATA_PERMISSION_REQUIRED"}
    except (KiteNetworkError, KiteError, Exception) as exc:
        _log.warning("StepUp quote fetch failed: %s", exc)
        return {**base, "reason": "BROKER_QUOTE_UNAVAILABLE"}

    if not _account_matches(user.user_id, acct_id, stamp, client):
        return {**base, "reason": "ACCOUNT_CHANGED"}

    key = (user.user_id, acct_id)
    async with _lock:
        runner = _runners.get(key)
        if (
            refresh
            or runner is None
            or runner.login_stamp != stamp
            or runner.session_date != session_str
        ):
            prev_tokens = list(runner.tokens.values()) if (runner and runner.ticker_subscribed) else []
            prev_uid = runner.user_id if runner else None
            if runner is not None:
                _close_runner_resources(runner)
            runner = SessionRunner(
                user_id=user.user_id,
                account_id=acct_id,
                login_stamp=stamp,
                session_date=session_str,
            )
            _runners[key] = runner
            if prev_tokens and prev_uid and prev_uid != user.user_id:
                try:
                    await ticker_manager.release(prev_uid, prev_tokens, owner=_STEPUP_TICKER_OWNER)
                except Exception:  # noqa: BLE001
                    pass

        if isinstance(quotes_raw, Mapping):
            runner.quotes = dict(quotes_raw)
        now_hms = datetime.now(IST).strftime("%H:%M:%S")
        runner.last_updated_hms = now_hms

        _drain_live_ticks(runner)
        for sym in STEPUP_UNIVERSE_42:
            _apply_quote_sample(runner, sym, runner.quotes.get(_quote_key(sym), {}), now_hms)

        need_hydrate = (
            len(runner.hydrated) < len(STEPUP_UNIVERSE_42)
            and (refresh or _time.monotonic() >= runner.prebar_retry_after)
        )
        if need_hydrate and (runner.hydrate_task is None or runner.hydrate_task.done()):
            runner.hydrate_task = asyncio.create_task(
                _hydrate_session(runner, client),
                name=f"stepup-hydrate-{user.user_id}",
            )

    rows = []
    for sym in STEPUP_UNIVERSE_42:
        close_override = runner.close_settled_labels.get(sym)
        rows.append(
            project_row(
                sym,
                runner.engine.get_state(sym),
                runner.quotes.get(_quote_key(sym)),
                signal_time_override=close_override[0] if close_override else None,
                signal_time_note=close_override[1] if close_override else None,
                data_source=runner.data_sources.get(sym),
            )
        )
    buy_rows, sell_rows, pending_rows = sort_stepup_rows(rows)
    abstained = sum(
        1 for sym in STEPUP_UNIVERSE_42
        if (st := runner.engine.get_state(sym)) is not None and not st.active
    )
    hydrating = bool(runner.hydrate_task is not None and not runner.hydrate_task.done())
    live_tick_syms = sum(
        1 for src in runner.data_sources.values()
        if src in ("live_open", "live_ticks", "hybrid_tape_and_1m")
    )
    return {
        **base,
        "updated_time": runner.last_updated_hms or base["updated_time"],
        "hydrated_count": len(runner.hydrated),
        "hydrating": hydrating,
        "hydrate_error": runner.hydrate_error,
        "provenance": {
            "source": "zerodha_kite",
            "synthetic": False,
            "ticker_subscribed": runner.ticker_subscribed,
            "live_open_symbols": len(runner.live_open_seeded),
            "live_tick_symbols": live_tick_syms,
            "recorded_ticks_replayed": runner.recorded_ticks_used,
            "live_ticks_applied": runner.live_ticks_applied,
            "backfill_1m_bars": runner.backfill_1m_bars_used,
        },
        "buy_count": len(buy_rows),
        "sell_count": len(sell_rows),
        "abstained_count": abstained,
        "buy_rows": buy_rows,
        "sell_rows": sell_rows,
        "pending_rows": pending_rows,
    }
