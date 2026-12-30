"""Read-only Sterling StepUp V4 signal runtime powered by active Kite data.

Streams 42-instrument real-time KiteTicker ticks, persists today's observed
ticks cleanly per tenant/account (`stepup_tape`), and replays recorded live
ticks with gap-only 1-minute Kite historical backfill for missed downtime.
Never submits orders or reads synthetic/external feeds.
"""
from __future__ import annotations

from app.services.scan_scheduler import scheduler as scan_scheduler
import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
import logging
import math
import time as _time
from typing import Any, Mapping, Optional
from zoneinfo import ZoneInfo
from uuid import uuid4
from weakref import WeakValueDictionary

from app.core.auth import UserContext
from app.engines.stepup import (
    KITE_SYMBOL_MAP,
    STEPUP_UNIVERSE_42,
    StepUpLadderEngine,
    project_row,
    sort_stepup_rows,
)
from app.engines.stepup.php_directional import create_php_engine
from app.services import db, stepup_tape
from app.services.stepup_next import StepUpNextBook, replay_completed_minutes
from app.services.exchanges.kite import accounts, ticker_manager
from app.services.exchanges.kite.errors import KiteError, KiteNetworkError, KitePermissionError, KiteTokenError
from app.services.kite_engine.market_hours import is_trading_day, session_phase

from app.engines.stepup.hybrid_exit import HybridExitBook

IST = ZoneInfo("Asia/Kolkata")
_log = logging.getLogger(__name__)
_HISTORICAL_INTERVAL_DELAY_S = 0.36
_HISTORICAL_CONCURRENCY = 2
_NEXT_MINUTE_REFRESH_SECONDS = 60.0
_NEXT_MINUTE_SETTLE_SECONDS = 5.0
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
        default_factory=lambda: create_php_engine()
    )
    tokens: dict[str, int] = field(default_factory=dict)
    token_to_sym: dict[int, str] = field(default_factory=dict)
    quotes: dict[str, dict[str, Any]] = field(default_factory=dict)
    hydrated: set[str] = field(default_factory=set)
    live_open_seeded: set[str] = field(default_factory=set)
    data_sources: dict[str, str] = field(default_factory=dict)
    close_settled_labels: dict[str, tuple[str, str]] = field(default_factory=dict)
    settlement_observations: dict[str, tuple[str, float, str]] = field(default_factory=dict)
    last_bar_ts_s: dict[str, int] = field(default_factory=dict)
    tick_queue: deque[tuple[int, stepup_tape.TapeTick]] = field(
        default_factory=lambda: deque(maxlen=_MAX_LIVE_TICKS)
    )
    replayed_observation_ids: set[str] = field(default_factory=set)
    quote_received_ms: Optional[int] = None
    hydrate_task: Optional[asyncio.Task[None]] = None
    hydrate_error: Optional[str] = None
    last_updated_hms: Optional[str] = None
    prebar_retry_after: float = 0.0
    ticker_subscribed: bool = False
    tick_tape: Optional[stepup_tape.SessionTickTape] = None
    backfill_1m_bars_used: int = 0
    recorded_ticks_used: int = 0
    live_ticks_applied: int = 0
    live_observed_symbols: set[str] = field(default_factory=set)
    tick_queue_overflow: bool = False
    hybrid_exit_book: HybridExitBook = field(init=False)
    next_book: StepUpNextBook = field(init=False)
    next_history_loaded: bool = False
    next_minute_retry_after: float = 0.0
    next_queue: deque[tuple[str, stepup_tape.TapeTick]] = field(
        default_factory=lambda: deque(maxlen=_MAX_LIVE_TICKS)
    )

    def __post_init__(self) -> None:
        self.next_book = StepUpNextBook(self.session_date)
        self.hybrid_exit_book = HybridExitBook(self.session_date)


_runners: dict[tuple[str, str], SessionRunner] = {}
_lock = asyncio.Lock()
_historical_loop: asyncio.AbstractEventLoop | None = None
_historical_start_lock: asyncio.Lock | None = None
_historical_next_start = 0.0


async def _pace_historical_request() -> None:
    """Share request-start pacing across live hydration and date lookup tasks.

    The production service uses one event loop; reset the gate for a new loop
    (including isolated test loops). This limits StepUp requests, not other
    strategies or separate processes sharing the broker entitlement.
    """
    global _historical_loop, _historical_start_lock, _historical_next_start
    loop = asyncio.get_running_loop()
    if _historical_loop is not loop:
        _historical_loop = loop
        _historical_start_lock = asyncio.Lock()
        _historical_next_start = 0.0
    async with _historical_start_lock:
        await asyncio.sleep(max(0.0, _historical_next_start - loop.time()))
        _historical_next_start = loop.time() + _HISTORICAL_INTERVAL_DELAY_S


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


def _runtime_session_date(now_ist: datetime) -> date:
    """Prepare today's runner before the first genuine opening observation."""
    if time(9, 10) <= now_ist.time() < time(9, 15) and is_trading_day(now_ist.date(), "NSE"):
        return now_ist.date()
    return _resolve_session_date(now_ist)


def _parse_ts(val: object) -> Optional[datetime]:
    """Normalize Kite REST ISO clocks and binary WebSocket Unix seconds to IST."""
    if val is None or val == "" or isinstance(val, bool):
        return None
    if isinstance(val, datetime):
        return val.astimezone(IST) if val.tzinfo else val.replace(tzinfo=IST)
    # ticker.parse_packet decodes full-mode clocks as unsigned 32-bit seconds.
    # Never interpret a missing clock as receipt time or guess milliseconds.
    if type(val) is int:
        if not 0 < val <= 0xFFFFFFFF:
            return None
        try:
            return datetime.fromtimestamp(val, tz=IST)
        except (ValueError, OverflowError, OSError):
            return None
    if not isinstance(val, str):
        return None
    try:
        dt = datetime.fromisoformat(val.strip())
    except (ValueError, TypeError, OverflowError):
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
    receipt = datetime.fromtimestamp(unix_ms / 1000.0, tz=IST)
    if receipt.date().isoformat() != runner.session_date:
        return
    for tick in ticks:
        tok = tick.get("instrument_token")
        ltp = tick.get("last_price")
        if type(tok) is not int or tok not in runner.token_to_sym or not _valid_price(ltp):
            continue
        try:
            hms, ts_s, note, post_close_tick = _extract_quote_timing(
                tick, runner.session_date, receipt.strftime("%H:%M:%S"))
        except ValueError:
            continue
        if ts_s > int(receipt.timestamp()) or hms < "09:15:00":
            continue
        ohlc = tick.get("ohlc") or {}
        opening = ohlc.get("open") if isinstance(ohlc, Mapping) else None
        sample = stepup_tape.TapeTick(
            ts_s=ts_s, hms=hms, ltp=float(ltp),
            session_open=float(opening) if _valid_price(opening) else None,
            from_post_close_feed=post_close_tick, close_note=note, causal=True,
            source="ticker", received_ms=unix_ms, observation_id=uuid4().hex)
        # Persist at ingress, before hydration or queue draining. Writer
        # is created before the runner is exposed to the broadcaster.
        tape = runner.tick_tape
        if tape is not None:
            tape.record_tick(sym=runner.token_to_sym[tok], ltp=sample.ltp,
                             hms=hms, ts_s=ts_s, session_open=sample.session_open,
                             post_close_feed=post_close_tick, close_note=note,
                             source=sample.source, received_ms=unix_ms,
                             observation_id=sample.observation_id)
        else:
            runner.tick_queue_overflow = True
        if len(runner.tick_queue) == runner.tick_queue.maxlen:
            runner.tick_queue_overflow = True
        runner.tick_queue.append((tok, sample))
        # Independent challenger is processed during the normal drain, not in
        # the passive ticker hook. Never delay the protective order monitor.
        if not post_close_tick and not runner.next_book.overflow:
            if len(runner.next_queue) == runner.next_queue.maxlen:
                runner.next_book.overflow = True
            else:
                runner.next_queue.append((runner.token_to_sym[tok], sample))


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
            mode="full",
            owner=_STEPUP_TICKER_OWNER,
        )
        runner.ticker_subscribed = bool(res.get("ok"))
    except Exception as exc:  # noqa: BLE001 - polling still functions if socket unavailable
        _log.debug("StepUp ticker subscribe skipped/failed (%s): %s", runner.user_id, exc)


def _valid_price(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def _extract_quote_timing(
    q: Mapping[str, Any],
    session_date: str,
    default_hms: str,
) -> tuple[str, int, Optional[str], bool]:
    """Use actual broker clocks. A late quote is a settlement observation, not a trade time."""
    clocks = {}
    for key in ("last_trade_time", "exchange_timestamp", "timestamp"):
        raw = q.get(key)
        if raw is None or raw == "":
            continue
        dt = _parse_ts(raw)
        if dt is None or dt.date().isoformat() != session_date:
            raise ValueError("Invalid or previous-session quote timestamp")
        clocks[key] = dt
    if not clocks:
        raise ValueError("No observed source timestamp")
    trade = clocks.get("last_trade_time")
    exchange = clocks.get("exchange_timestamp") or clocks.get("timestamp")
    if trade is not None and exchange is not None and trade > exchange:
        raise ValueError("Inconsistent quote clocks")
    # During regular trading, LTP belongs to the last trade, not a newer
    # transport clock. After regular close, explicitly timestamp the broker
    # settlement snapshot at its observed exchange clock, without claiming
    # a fill, trade trigger, or the PHP publisher's observation time.
    dt = trade or exchange
    if exchange is not None and exchange.time() > time(15, 30):
        dt = exchange
    hms = dt.strftime("%H:%M:%S")
    post = hms > "15:30:00"
    note = "Broker closing observation; not an executable trade or verified source trigger time" if post else None
    return hms, int(dt.timestamp()), note, post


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
            engine_hms,
            note or "Broker closing observation; not an executable trade",
        )
    elif note:
        runner.close_settled_labels[sym] = (engine_hms, note)
    else:
        runner.close_settled_labels.pop(sym, None)


def _record_settlement(runner: SessionRunner, sym: str, hms: str, ltp: float, source: str) -> None:
    """Keep settlement evidence separate from the regular-session ladder."""
    previous = runner.settlement_observations.get(sym)
    if previous is None or hms > previous[0]:
        runner.settlement_observations[sym] = (hms, float(ltp), source)


def _ensure_tape_writer(runner: SessionRunner) -> stepup_tape.SessionTickTape:
    if runner.tick_tape is None:
        runner.tick_tape = stepup_tape.SessionTickTape(
            runner.session_date, runner.user_id, runner.account_id
        )
    runner.next_book.signal_sink = runner.tick_tape.record_next_signal
    return runner.tick_tape


def _apply_quote_sample(runner: SessionRunner, sym: str, q: Mapping[str, Any], default_hms: str) -> None:
    """Feed latest quote LTP onto already-hydrated symbols cleanly without skipping 09:15 replay."""
    if not q or sym not in runner.hydrated:
        return
    ltp = q.get("last_price")
    ohlc = q.get("ohlc") if isinstance(q.get("ohlc"), Mapping) else {}
    s_open = ohlc.get("open")
    if not _valid_price(ltp) or not _valid_price(s_open):
        return

    try:
        engine_hms, ts_s, note, post_close_idx = _extract_quote_timing(q, runner.session_date, default_hms)
    except ValueError:
        return
    if (engine_hms < "09:15:00" or ts_s > int(datetime.now(IST).timestamp())
            or (runner.quote_received_ms is not None and ts_s * 1000 > runner.quote_received_ms)):
        return
    st = runner.engine.get_state(sym)
    if st is None or not st.active:
        return
    # Keep broker settlement observations for audit/display, never as signals.
    if post_close_idx:
        previous = runner.settlement_observations.get(sym)
        if previous is not None and engine_hms <= previous[0]:
            return
        _record_settlement(runner, sym, engine_hms, ltp, "quote")
        tape = _ensure_tape_writer(runner)
        tape.record_tick(
            sym=sym, ltp=float(ltp), hms=engine_hms, ts_s=ts_s,
            session_open=float(s_open), post_close_feed=True, close_note=note,
            **({"source": "quote", "received_ms": runner.quote_received_ms,
                "observation_id": uuid4().hex}
               if runner.quote_received_ms is not None else {}),
        )
        return
    # Polling snapshots are not an ordered tick stream. Never reapply an
    # equal-time snapshot or replace the completed-bar boundary observation.
    if st.last_ts and engine_hms <= st.last_ts:
        return
    if float(st.session_open) != float(s_open):
        st.active = False
        st.unavailable_reason = "Opening price changed; resync required"
        return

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

    _observe_hybrid(runner, sym, ltp, engine_hms, events, evidence="quote")
    if events:
        _update_close_settled_label(runner, sym, engine_hms, post_close_idx, note or
            "Broker quote observation clock; reference publisher trigger time unknown")

    if "09:15:00" <= engine_hms <= "23:59:59":
        tape = _ensure_tape_writer(runner)
        tape.record_tick(
            sym=sym,
            ltp=float(ltp),
            hms=engine_hms,
            ts_s=ts_s,
            session_open=float(st.session_open),
            post_close_feed=post_close_idx,
            close_note=note,
            **({"source": "quote", "received_ms": runner.quote_received_ms,
                "observation_id": uuid4().hex}
               if runner.quote_received_ms is not None else {}),
        )


def _observe_hybrid(runner, sym, price, ts, events=(), *, evidence="ticker", seed=False):
    try:
        state = runner.engine.get_state(sym)
        runner.hybrid_exit_book.observe(state, events, price, ts, evidence=evidence,
            seed=seed, exchange=KITE_SYMBOL_MAP[sym][0])
    except Exception:
        runner.hybrid_exit_book.invalidate(sym, "HYBRID_OBSERVER_FAILED")
        _log.exception("PHP hybrid observer unavailable; PHP state unaffected")


def _drain_next_ticks(runner: SessionRunner) -> None:
    """Bound research work and fail it closed independently of the original engine."""
    book = runner.next_book
    if book.overflow:
        runner.next_queue.clear()
        return
    try:
        # Keep each drain bounded even during a burst.
        for _ in range(min(len(runner.next_queue), 512)):
            sym, sample = runner.next_queue.popleft()
            book.observe(sym, sample)
    except Exception:
        book.overflow = True
        runner.next_queue.clear()
        _log.exception("StepUp Next observation replay disabled")


def _drain_live_ticks(runner: SessionRunner) -> None:
    """Apply buffered KiteTicker live ticks chronologically onto hydrated states & persist to tape."""
    _drain_next_ticks(runner)
    if runner.tick_queue_overflow:
        for sym in runner.hydrated:
            runner.hybrid_exit_book.invalidate(sym, "TICK_QUEUE_OVERFLOW")
            st = runner.engine.get_state(sym)
            if st is not None:
                st.active = False
                st.unavailable_reason = "Live queue overflow; resync required"
        runner.hydrate_error = "TICK_QUEUE_OVERFLOW"
        runner.tick_queue.clear()
        runner.replayed_observation_ids.clear()
        return
    deferred = []
    # Bound the drain to a snapshot of the queue, since ticker callbacks can
    # append concurrently. Leave newly arriving observations for the next pass.
    for _ in range(len(runner.tick_queue)):
        try:
            tok, sample = runner.tick_queue.popleft()
        except IndexError:
            break
        sym = runner.token_to_sym.get(tok)
        if not sym:
            continue
        if sym not in runner.hydrated:
            deferred.append((tok, sample))
            continue
        st = runner.engine.get_state(sym)
        if st is None:
            continue
        if sample.observation_id in runner.replayed_observation_ids:
            runner.replayed_observation_ids.discard(sample.observation_id)
            continue
        hms, ltp = sample.hms, sample.ltp
        post_close_tick, c_note = sample.from_post_close_feed, sample.close_note
        if post_close_tick or hms > "15:30:00":
            _record_settlement(runner, sym, hms, ltp, "ticker")
            continue
        if sample.session_open is not None and sample.session_open != float(st.session_open):
            st.active = False
            st.unavailable_reason = "Opening price changed; resync required"
            continue
        if not st.active or (st.last_ts and hms < st.last_ts):
            continue
        try:
            _, events, _ = runner.engine.on_tick(
                symbol=sym,
                ltp=ltp,
                session_open=st.session_open,
                session_date=runner.session_date,
                ts=hms,
            )
            _observe_hybrid(runner, sym, ltp, hms, events)
            runner.live_ticks_applied += 1
            runner.live_observed_symbols.add(sym)
            if runner.data_sources.get(sym) == "backfill_1m":
                runner.data_sources[sym] = "hybrid_tape_and_1m"
            if events:
                _update_close_settled_label(runner, sym, hms, post_close_tick, c_note or
                    "Observed broker ticker clock; reference publisher trigger time unknown")
        except ValueError:
            pass
    # Retain observations for symbols whose hydration is still pending.
    if len(runner.tick_queue) + len(deferred) > _MAX_LIVE_TICKS:
        runner.tick_queue_overflow = True
    runner.tick_queue.extendleft(reversed(deferred))


def _parse_1m_candles(session_date: str, candles: list[Any]) -> list[tuple[int, str, float, float, float, float]]:
    parsed = []
    for raw in candles or ():
        if not isinstance(raw, (list, tuple)) or len(raw) < 5:
            continue
        dt = _parse_ts(raw[0])
        if (dt is None or dt.date().isoformat() != session_date
                or dt.second != 0 or dt.microsecond != 0
                or not time(9, 15) <= dt.time() < time(15, 40)):
            continue
        o, h, l, c = raw[1:5]
        if not all(_valid_price(v) for v in (o, h, l, c)) or not l <= min(o, c) <= max(o, c) <= h:
            continue
        parsed.append((int(dt.timestamp()), dt.strftime("%H:%M:%S"), float(o), float(h), float(l), float(c)))
    parsed.sort(key=lambda item: item[0])
    return parsed


def _php_replay_observations(ticks, now_ist):
    """Known-as-of market events, ordered by source clock then receipt clock.

    A tick that arrives after the replay cutoff was not known at that cutoff.
    Legacy observations without receipt clocks remain explicit historical proxies;
    they cannot prove live parity. Deduplicate by identity, never by price/time.
    """
    cutoff_ms = int(now_ist.timestamp() * 1000)
    seen = {}
    result = []
    for tick in ticks:
        if tick.ts_s * 1000 > cutoff_ms:
            continue
        if tick.received_ms is not None and (
                tick.received_ms > cutoff_ms or tick.received_ms < tick.ts_s * 1000):
            continue
        key = tick.observation_id
        if key is not None:
            if key in seen:
                if seen[key] != tick:
                    raise ValueError("Conflicting StepUp observation identity")
                continue
            seen[key] = tick
        result.append(tick)
    # Python's stable sort preserves original order for identical clocks.
    result.sort(key=lambda t: (t.ts_s, t.received_ms if t.received_ms is not None else t.ts_s * 1000))
    return result


def _replay_symbol_hybrid(
    runner: SessionRunner,
    sym: str,
    candles: list[Any],
    loaded_tape: stepup_tape.LoadedSessionTape,
    quote: Mapping[str, Any],
    now_ist: datetime,
) -> bool:
    """Completed-bar close proxy interleaved with causal ticks; never infer intrabar ordering.

    Historical source parity is unverified. Cross-symbol online windows and
    legacy tapes with rewritten clocks cannot certify per-symbol history.
    """
    start = _hms_to_epoch(runner.session_date, "09:15:00")
    stop = _hms_to_epoch(runner.session_date, "15:30:00")
    cutoff = min(int(now_ist.timestamp()), stop)
    expected = list(range(start, cutoff - 59, 60))
    if not expected:
        return False
    available = [b for b in _parse_1m_candles(runner.session_date, candles)
                 if b[0] + 60 <= int(now_ist.timestamp())]
    parsed = [b for b in available if b[0] + 60 <= cutoff]
    if [b[0] for b in parsed] != expected:
        runner.hydrate_error = "HISTORICAL_DATA_PARTIAL"
        runner.data_sources[sym] = "incomplete_history"
        return False

    # Closing-session candles cannot advance the regular-session ladder.
    # Keep valid closing observations separately; duplicate clocks are ambiguous.
    late = [b for b in available if b[0] >= stop]
    if len({b[0] for b in late}) == len(late):
        for ts_s, _, _, _, _, c in late:
            _record_settlement(runner, sym, datetime.fromtimestamp(ts_s + 60, IST).strftime("%H:%M:%S"), c, "closing_candle")
    _, _, session_open, bar0_h, bar0_l, bar0_c = parsed[0]
    local_engine = create_php_engine()
    local_hybrid = HybridExitBook(runner.session_date)
    close_ts = start + 60
    sym_tape = loaded_tape.by_symbol.get(sym)
    try:
        replay_ticks = _php_replay_observations(sym_tape.ticks if sym_tape else [], now_ist)
    except ValueError:
        runner.hydrate_error = "CONFLICTING_OBSERVATION_IDENTITY"
        runner.data_sources[sym] = "incomplete_history"
        return False
    runner.live_open_seeded.discard(sym)
    # Opening-ticker initialization is an explicitly unverified local rule.
    # Do not use a late first tick, legacy clock, or inconsistent candle price.
    opening_ticks = [
        tick for tick in replay_ticks
        if tick.causal and tick.source == "ticker" and not tick.from_post_close_feed
        and start <= tick.ts_s < close_ts
        and tick.session_open == session_open and bar0_l <= tick.ltp <= bar0_h
        and tick.received_ms is not None
        and tick.ts_s * 1000 <= tick.received_ms < (tick.ts_s + 5) * 1000
        and tick.received_ms < close_ts * 1000
    ]
    opening_ticks.sort(key=lambda tick: (tick.ts_s, tick.received_ms))
    seed = opening_ticks[0] if opening_ticks and opening_ticks[0].ts_s < start + 5 else None
    if seed is not None:
        local_engine.seed_from_open_bar(
            symbol=sym, session_date=runner.session_date, session_open=session_open,
            bar0_close=seed.ltp, ts=seed.hms)
        runner.live_open_seeded.add(sym)
        runner.close_settled_labels[sym] = (
            seed.hms, "Observed opening ticker; initial direction rule and publisher parity unverified")
    else:
        local_engine.seed_from_open_bar(
            symbol=sym, session_date=runner.session_date, session_open=session_open,
            bar0_close=bar0_c, ts=datetime.fromtimestamp(close_ts, IST).strftime("%H:%M:%S"),
            day_high=bar0_h, day_low=bar0_l)
        runner.close_settled_labels[sym] = (
            "09:16:00", "Opening-minute close proxy; actual initial trigger time unknown")
    local_hybrid.observe(local_engine.get_state(sym), [], seed.ltp if seed is not None else bar0_c,
        seed.hms if seed is not None else "09:16:00", seed=True,
        evidence="ticker" if seed is not None else "candle_proxy", exchange=KITE_SYMBOL_MAP[sym][0])
    # Merge actual timestamped observations *inside* completed candles before
    # their closing observation. Retain bar close as an explicit proxy for
    # missing tick coverage; never synthesize high/low chronology.
    run_high, run_low = bar0_h, bar0_l
    ticks_replayed = int(seed is not None)
    last_ts_s = seed.ts_s if seed is not None else close_ts
    observed_cutoff = int(now_ist.timestamp())
    events_stream = []
    if seed is not None:
        for seq, tick in enumerate(opening_ticks[1:]):
            events_stream.append((tick.ts_s, 1, seq, tick.ltp, None, None, tick))
    for ts_s, _, o, h, l, c in (parsed if seed is not None else parsed[1:]):
        events_stream.append((ts_s + 60, 0, 0, c, h, l, None))
    if sym_tape:
        for seq, tick in enumerate(replay_ticks):
            if (not tick.causal
                    or not close_ts <= tick.ts_s <= observed_cutoff
                    or (tick.session_open is not None and tick.session_open != session_open)):
                continue
            if tick.from_post_close_feed or tick.ts_s > stop:
                _record_settlement(runner, sym, tick.hms, tick.ltp, tick.source or "recorded")
                continue
            events_stream.append((tick.ts_s, 1, seq, tick.ltp, None, None, tick))
    # A candle ending at T is available at T; observed ticks at T belong
    # to the next minute. Stable tape sequence breaks ties between ticks.
    events_stream.sort(key=lambda event: event[:3])
    for ts_s, kind, _, px, h, l, tick in events_stream:
        hms = datetime.fromtimestamp(ts_s, IST).strftime("%H:%M:%S")
        if kind == 0:
            run_high, run_low = max(run_high, h), min(run_low, l)
        _, evs, _ = local_engine.on_tick(
            symbol=sym, ltp=px, session_open=session_open,
            session_date=runner.session_date, ts=hms,
            day_high=run_high, day_low=run_low)
        local_hybrid.observe(local_engine.get_state(sym), evs, px, hms,
            evidence=(tick.source if tick is not None else "candle_proxy"), exchange=KITE_SYMBOL_MAP[sym][0])
        if tick is not None:
            ticks_replayed += 1
            if evs:
                _update_close_settled_label(
                    runner, sym, hms, ts_s > stop, tick.close_note or (
                        "Observed broker ticker clock; reference publisher trigger time unknown"
                        if tick.source == "ticker" else
                        "Recorded broker observation clock; reference publisher trigger time unknown"))
        elif evs:
            start_hms = datetime.fromtimestamp(ts_s - 60, IST).strftime("%H:%M:%S")
            _update_close_settled_label(runner, sym, hms, False,
                f"Completed candle close proxy ({start_hms}–{hms}); exact trigger time unknown")
        last_ts_s = ts_s
    replayed = local_engine.get_state(sym)
    if replayed is not None:
        runner.engine._states[sym] = replayed
        runner.hybrid_exit_book.import_symbol(sym, local_hybrid)
    runner.last_bar_ts_s[sym] = last_ts_s
    runner.hydrated.add(sym)
    runner.backfill_1m_bars_used += len(parsed)
    runner.recorded_ticks_used += ticks_replayed
    runner.data_sources[sym] = "hybrid_tape_and_1m" if ticks_replayed else "backfill_1m"
    return True


async def _hydrate_session(runner: SessionRunner, client: Any) -> None:
    """Hydrate all StepUp symbols from real recorded tick tape + gap-only 1m Kite candles."""
    sem = asyncio.Semaphore(_HISTORICAL_CONCURRENCY)
    frm = f"{runner.session_date} 09:15:00"
    to = f"{runner.session_date} 15:40:00"
    # Minute-only refreshes use broker candles, not the growing ticker
    # tape. Initial hydration and historical recovery still need the tape.
    loaded_tape = None
    if not runner.next_history_loaded or len(runner.hydrated) < len(STEPUP_UNIVERSE_42):
        loaded_tape = await asyncio.to_thread(
            stepup_tape.load_session_tape, runner.session_date, runner.user_id, runner.account_id
        )
        tape_writer = _ensure_tape_writer(runner)
        tape_writer.seed_existing_keys(loaded_tape)

    provisional_seen = False
    now_for_minutes = datetime.now(IST)
    minute_due = (now_for_minutes.date().isoformat() >= runner.session_date
                  and (now_for_minutes.date().isoformat() > runner.session_date or now_for_minutes.time() >= time(9,16))
                  and _time.monotonic() >= runner.next_minute_retry_after)
    if minute_due:
        elapsed = now_for_minutes.second + now_for_minutes.microsecond / 1_000_000
        runner.next_minute_retry_after = _time.monotonic() + (
            _NEXT_MINUTE_REFRESH_SECONDS - elapsed + _NEXT_MINUTE_SETTLE_SECONDS)
    # Request starts share a gate with independent historical queries.

    async def _one(sym: str) -> None:
        nonlocal provisional_seen
        already_hydrated = sym in runner.hydrated
        if already_hydrated and (not minute_due or
                runner.next_book.minute_proxy_as_of.get(sym) == runner.session_date+"T15:30:00+05:30"):
            return
        candles: list[Any] = []
        # A global online window does not prove any individual symbol's coverage.
        tok = runner.tokens.get(sym)
        if tok is None:
            return
        async with sem:
            if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                return
            await _pace_historical_request()
            if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                return
            request_started = datetime.now(IST)
            try:
                resp = await client.get_historical(tok, "minute", frm, to, continuous=False, oi=False)
            except (KiteTokenError, KitePermissionError):
                raise
            except (KiteNetworkError, KiteError, Exception) as exc:
                _log.warning("StepUp 1m fetch failed for %s (%s): %s", sym, runner.user_id, exc)
                runner.hydrate_error = "HISTORICAL_DATA_PARTIAL"
                runner.next_book.minute_proxy_errors[sym] = "Historical request failed"
                return
            if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                return
            candles = resp.get("candles", []) if isinstance(resp, dict) else []

        # Replay only completed regular-session candles. Keep separate
        # from strict ticker watches and never fabricate opening ticks.
        now_history = datetime.now(IST)
        try:
            records = replay_completed_minutes(sym, runner.session_date,
                        _parse_1m_candles(runner.session_date, candles), as_of=request_started)
            if records is not None:
                runner.next_book.minute_proxy[sym] = records
                close = min(int(request_started.timestamp())//60*60,
                            _hms_to_epoch(runner.session_date,"15:30:00"))
                runner.next_book.minute_proxy_as_of[sym] = datetime.fromtimestamp(close,IST).isoformat()
                runner.next_book.minute_proxy_received_at[sym] = now_history.isoformat()
                runner.next_book.minute_proxy_errors.pop(sym, None)
            else:
                runner.next_book.minute_proxy_errors[sym] = "Incomplete completed-minute grid"
        except Exception:
            runner.next_book.minute_proxy_errors[sym] = "Minute replay unavailable"
            _log.exception("StepUp Next minute proxy unavailable for %s", sym)
        if already_hydrated:
            return

        quote = runner.quotes.get(_quote_key(sym), {})
        # Include observations received while history was fetched. Merge
        # the initial disk snapshot and the in-memory queue by identity.
        # The callback and this synchronous section run on the event loop.
        queued = [sample for token, sample in tuple(runner.tick_queue) if token == tok]
        bucket = loaded_tape.by_symbol.get(sym, stepup_tape.SymbolTape()) if loaded_tape is not None else stepup_tape.SymbolTape()
        merged = list(bucket.ticks)
        seen = {t.observation_id for t in merged if t.observation_id is not None}
        merged.extend(t for t in queued if t.observation_id not in seen)
        merged.sort(key=lambda t: (t.ts_s, t.received_ms or t.ts_s * 1000))
        per_symbol = stepup_tape.LoadedSessionTape(
            {sym: stepup_tape.SymbolTape(bucket.open_anchor, merged)}, [], len(merged))
        if _replay_symbol_hybrid(runner, sym, candles, per_symbol, quote, datetime.now(IST)):
            runner.replayed_observation_ids.update(
                t.observation_id for t in queued if t.observation_id is not None)
        else:
            now_cur = datetime.now(IST)
            if (
                now_cur.date().isoformat() == runner.session_date
                and time(9, 15, 20) <= now_cur.time() < time(9, 16, 15)
            ):
                provisional_seen = True

    try:
        if len(runner.tokens) < len(STEPUP_UNIVERSE_42):
            tokens = await _resolve_tokens(client)
            if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                return
            additions = {sym: tok for sym, tok in tokens.items()
                         if sym not in runner.tokens and tok not in runner.token_to_sym}
            if additions:
                runner.tokens.update(additions)
                runner.token_to_sym = {tok: sym for sym, tok in runner.tokens.items()}
                runner.ticker_subscribed = False
        await _ensure_ticker_subscription(runner)
        if not runner.next_history_loaded:
            # Historical reconstruction does not seed the live challenger: a
            # restart cannot prove that observations were never dropped.
            recovered = StepUpNextBook(runner.session_date)
            try:
                if loaded_tape is None:
                    raise RuntimeError("Historical recovery requires loaded tape")
                await asyncio.to_thread(recovered.restore_history, loaded_tape)
                runner.next_book.replay_coverage = recovered.replay_coverage
                for key, record in recovered.signal_ledger.items():
                    runner.next_book.signal_ledger.setdefault(key, record)
                for sym, row in recovered.last_watches.items():
                    previous = runner.next_book.last_watches.get(sym)
                    if previous is None or row["qualified_at"] > previous["qualified_at"]:
                        runner.next_book.last_watches[sym] = row
                runner.next_history_loaded = True
            except Exception:
                _log.exception("StepUp Next historical reconstruction unavailable")
        runner.hydrate_error = None
        now_preopen = datetime.now(IST)
        if now_preopen.date().isoformat() == runner.session_date and now_preopen.time() < time(9, 15):
            # Subscribe and persist before the opening tick; do not fetch 42
            # historical series for a regular session that has not started.
            runner.prebar_retry_after = _time.monotonic() + 5.0
            return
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
    async def scan_pass():
        sleep_s = 15.0
        try:
            if db.is_available():
                now_ist = datetime.now(IST)
                in_window = (
                    is_trading_day(now_ist.date(), "NSE")
                    and time(9, 10, 0) <= now_ist.time() <= time(16, 5, 0)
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
                        preopen = now_ist.time() < time(9, 15)
                        warm_ready = (runner is not None and runner.ticker_subscribed
                                      and len(runner.tokens) == len(STEPUP_UNIVERSE_42))
                        if (_runner_needs_refresh(runner, _runtime_session_date(now_ist).isoformat(),
                                                  acct.last_login_at_ms)
                                or (preopen and not warm_ready)
                                or (not preopen and len(runner.hydrated) < len(STEPUP_UNIVERSE_42))
                                or _next_minute_refresh_due(runner,now_ist)):
                            await get_signals(user, account_id=str(acct.id))
                        else:
                            await _ensure_ticker_subscription(runner)
                            _drain_live_ticks(runner)
                        # Record the existing tenant runner only when a private one-day plan authorizes it.
                        from app.services.stepup_php_capture import record_runner
                        try:
                            current_runner = _runners.get(key)
                            if current_runner is not None:
                                await record_runner(current_runner)
                        except Exception as exc:
                            _log.warning("PHP capture unavailable: %s", type(exc).__name__)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - background supervisor must stay resilient
            _log.warning("StepUp supervise cycle error: %s", exc)
            sleep_s = 15.0
        return sleep_s

    await scan_scheduler.periodic("stepup.signals", scan_pass)


def _runner_needs_refresh(runner: Optional[SessionRunner], session_date: str, stamp: int) -> bool:
    return runner is None or runner.session_date != session_date or runner.login_stamp != stamp


def _next_minute_refresh_due(runner: SessionRunner, now: datetime) -> bool:
    if runner.session_date != now.date().isoformat() or now.time()<time(9,16) or now.time()>time(16,5):
        return False
    if _time.monotonic()<runner.next_minute_retry_after:
        return False
    if now.time()<time(15,30):
        return True
    close=runner.session_date+"T15:30:00+05:30"
    return any(runner.next_book.minute_proxy_as_of.get(sym)!=close for sym in STEPUP_UNIVERSE_42)


_history_locks = WeakValueDictionary()


def _historical_recovery_window(now):
    if not time(9,0)<=now.time()<time(15,30):
        return True
    try:
        return not is_trading_day(now.date(),"NSE")
    except LookupError:
        return False


async def get_history(user: UserContext, session_date: str, *, account_id: Optional[str] = None, minute_only: bool = False, refresh: bool = False) -> dict[str, Any]:
    """Coalesce duplicate date recovery without taking the live scanner lock."""
    acct,_=_connection_reason(user)
    aid=str(acct.id) if acct is not None else account_id
    key=(asyncio.get_running_loop(),user.user_id,aid,session_date)
    lock=_history_locks.get(key)
    if lock is None:
        lock=asyncio.Lock()
        _history_locks[key]=lock
    async with lock:
        return await _get_history(user,session_date,account_id=account_id,minute_only=minute_only,refresh=refresh)


async def _get_history(user: UserContext, session_date: str, *, account_id: Optional[str] = None, minute_only: bool = False, refresh: bool = False) -> dict[str, Any]:
    """Independent historical query; never replaces the live runner or subscribes."""
    now = datetime.now(IST)
    empty = {"session_date": session_date, "reason": None, "next_strategy": None}
    acct, reason = _connection_reason(user)
    if acct is None or (account_id is not None and account_id != str(acct.id)):
        return {**empty, "reason": reason or "ACCOUNT_CHANGED"}
    try:
        day = date.fromisoformat(session_date)
    except ValueError:
        return {**empty, "reason": "INVALID_SESSION_DATE"}
    if (day.isoformat() != session_date or day > now.date() or
            day < now.date() - timedelta(days=90)):
        return {**empty, "reason": "HISTORY_DATE_OUTSIDE_NINETY_DAY_WINDOW"}
    try:
        if not is_trading_day(day, "NSE"):
            return {**empty,"reason":"NO_REGULAR_TRADING_SESSION"}
    except LookupError:
        return {**empty,"reason":"HISTORY_CALENDAR_UNVERIFIED"}
    if day == now.date() and now.time() < time(15, 30):
        # Current session history is the account-scoped live ledger and
        # completed-minute research; no independent historical runner.
        if reason is not None:
            return {**empty, "reason": reason}
        current = _runners.get((user.user_id,str(acct.id)))
        if (current is None or current.session_date != session_date or
                current.login_stamp != acct.last_login_at_ms):
            return {**empty,"reason":"SESSION_IN_PROGRESS_USE_LIVE"}
        market_open = (session_phase(now, exchange="NSE") in ("continuous", "special_continuous")
                       and time(9, 15) <= now.time() < time(15, 30))
        return {**empty,"reason":None,"next_strategy":current.next_book.snapshot(now,market_open=market_open,
            feed_blocked=(not current.ticker_subscribed or bool(current.next_queue) or current.tick_queue_overflow
                or bool(current.tick_tape and current.tick_tape.dropped_frames)))}
    acct_id = str(acct.id)
    original_stamp = getattr(acct, "last_login_at_ms", None)
    book = StepUpNextBook(session_date)
    from app.services import stepup_minute_history_cache as cache
    scope = stepup_tape.scope_digest(user.user_id, acct_id)
    cache_status = "NOT_RETAINED"
    cached = None
    gate_audit = {}
    if not minute_only:
        loaded = await asyncio.to_thread(stepup_tape.load_session_tape, session_date, user.user_id, acct_id)
        await asyncio.to_thread(book.restore_history, loaded)
    try:
        cached = await asyncio.to_thread(cache.load, scope, session_date)
        if cached is not None:
            book.minute_proxy.update(cached["records"])
            gate_audit.update(cached["gate_audit"])
            book.minute_proxy_as_of.update({sym:session_date+"T15:30:00+05:30" for sym in cached["records"]})
            cache_status = "RETAINED"
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        cache_status = "CACHE_UNAVAILABLE"
    missing = set(STEPUP_UNIVERSE_42)-set(book.minute_proxy)
    # A cache hit never needs broker access. Explicit retry only fills gaps.
    # Avoid historical broker traffic during the live capture window.
    recovery_window = _historical_recovery_window(now)
    if not missing:
        reason = None
    elif minute_only and not refresh:
        # Opening a historical session is a passive read, even on a cold
        # cache. Explicit recovery is the only minute-only broker path.
        if reason is None:
            reason = ("HISTORICAL_BROKER_DATA_PARTIAL" if cached is not None
                      else "HISTORICAL_RECONSTRUCTION_NOT_RETAINED")
    elif minute_only and not recovery_window and reason is None:
        reason = "HISTORICAL_RECOVERY_DEFERRED_DURING_MARKET"
    elif cached is not None and not refresh:
        reason = "HISTORICAL_BROKER_DATA_PARTIAL"
    elif reason is None:
        try:
            client = await accounts.acquire_client(acct)
            stamp = original_stamp
            if not _account_matches(user.user_id, acct_id, stamp, client):
                return {**empty, "reason": "ACCOUNT_CHANGED"}
            tokens = await _resolve_tokens(client)
            sem = asyncio.Semaphore(_HISTORICAL_CONCURRENCY)
            for sym in STEPUP_UNIVERSE_42:
                if sym in missing and sym not in tokens:
                    book.minute_proxy_errors[sym] = "Instrument token unavailable"

            async def replay_one(sym, token):
                async with sem:
                    if not _account_matches(user.user_id, acct_id, stamp, client):
                        return
                    await _pace_historical_request()
                    if not _account_matches(user.user_id, acct_id, stamp, client):
                        return
                    if minute_only and not _historical_recovery_window(datetime.now(IST)):
                        book.minute_proxy_errors[sym]="Recovery deferred during market"
                        return
                    try:
                        result = await client.get_historical(token, "minute", session_date + " 09:15:00",
                                                             session_date + " 15:29:00", continuous=False, oi=False)
                        candles = result.get("candles", []) if isinstance(result, dict) else []
                        decisions = []
                        records = await asyncio.to_thread(replay_completed_minutes, sym, session_date,
                                                          _parse_1m_candles(session_date, candles),gate_audit=decisions)
                        if records is not None:
                            gate_audit[sym] = decisions
                            book.minute_proxy[sym] = records
                            book.minute_proxy_as_of[sym] = session_date + "T15:30:00+05:30"
                        else:
                            book.minute_proxy_errors[sym] = "Incomplete completed-minute grid"
                    except Exception:
                        book.minute_proxy_errors[sym] = "Historical request or replay failed"
                        _log.debug("StepUp history minute series unavailable for %s", sym)

            await asyncio.gather(*(replay_one(sym, token) for sym, token in tokens.items() if sym in missing))
            if not _account_matches(user.user_id, acct_id, stamp, client):
                return {**empty, "reason": "ACCOUNT_CHANGED"}
            if book.minute_proxy and (day<now.date() or now.time()>=time(15,31)):
                try:
                    retained=await asyncio.to_thread(cache.save,scope,session_date,book.minute_proxy,gate_audit)
                    book.minute_proxy.update(retained["records"])
                    gate_audit.update(retained["gate_audit"])
                    book.minute_proxy_as_of.update({sym:session_date+"T15:30:00+05:30" for sym in retained["records"]})
                    cache_status="RETAINED"
                except (OSError,ValueError,TypeError,KeyError,AttributeError):
                    cache_status="CACHE_WRITE_UNAVAILABLE"
            if not book.minute_proxy:
                reason = "HISTORICAL_BROKER_DATA_UNAVAILABLE"
            elif len(book.minute_proxy) < len(STEPUP_UNIVERSE_42):
                reason = "HISTORICAL_BROKER_DATA_PARTIAL"
        except Exception:
            reason = "HISTORICAL_BROKER_DATA_UNAVAILABLE"
    current = accounts.get_active(user.user_id)
    if (current is None or current.user_id != user.user_id or str(current.id) != acct_id
            or current.is_paper or accounts.is_sim_account(current)
            or getattr(current, "last_login_at_ms", None) != original_stamp):
        return {**empty, "reason": "ACCOUNT_CHANGED"}
    for sym in book.minute_proxy:
        book.minute_proxy_errors.pop(sym,None)
    for sym in set(STEPUP_UNIVERSE_42)-set(book.minute_proxy):
        book.minute_proxy_errors.setdefault(sym,"Completed minute coverage unavailable")
    result=book.snapshot(now,market_open=False)
    result["minute_cache_status"]=cache_status
    result["minute_proxy_gate_audit"]={"source":"completed_minute_close_proxy","by_symbol":gate_audit,
        "unavailable_live_gates":["exact_5_second_confirmation","exact_30_second_momentum",
            "independent_stock_trend","market_sector_context","relative_strength_acceleration","option_depth_and_costs"],
        "live_execution":False,"unified_qualified":False}
    return {**empty,"reason":reason,"next_strategy":result}


async def get_signals(
    user: UserContext,
    *,
    account_id: Optional[str] = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Return read-only StepUp signals, quotes, and BUY/SELL tables for the active Kite session."""
    now_ist = datetime.now(IST)
    session_dt = _runtime_session_date(now_ist)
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
        quote_received_ms = int(datetime.now(IST).timestamp() * 1000)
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
        if refresh or _runner_needs_refresh(runner, session_str, stamp):
            prev_tokens = list(runner.tokens.values()) if (runner and runner.ticker_subscribed) else []
            prev_uid = runner.user_id if runner else None
            previous_book = (runner.next_book if runner is not None
                             and runner.session_date == session_str and runner.login_stamp == stamp else None)
            previous_next_queue = runner.next_queue if previous_book is not None else None
            previous_tokens = (dict(runner.tokens) if runner is not None
                               and runner.login_stamp == stamp
                               and set(runner.tokens) == set(STEPUP_UNIVERSE_42) else {})
            if runner is not None:
                _close_runner_resources(runner)
            runner = SessionRunner(
                user_id=user.user_id,
                account_id=acct_id,
                login_stamp=stamp,
                session_date=session_str,
            )
            if previous_book is not None and previous_next_queue is not None:
                runner.next_book = previous_book
                runner.next_queue = previous_next_queue
            runner.tokens = previous_tokens
            runner.token_to_sym = {tok: sym for sym, tok in previous_tokens.items()}
            _ensure_tape_writer(runner)
            _runners[key] = runner
            if prev_tokens and prev_uid and prev_uid != user.user_id:
                try:
                    await ticker_manager.release(prev_uid, prev_tokens, owner=_STEPUP_TICKER_OWNER)
                except Exception:  # noqa: BLE001
                    pass

        if isinstance(quotes_raw, Mapping):
            runner.quotes = dict(quotes_raw)
            runner.quote_received_ms = quote_received_ms
        now_hms = datetime.now(IST).strftime("%H:%M:%S")
        runner.last_updated_hms = now_hms

        _drain_live_ticks(runner)
        for sym in STEPUP_UNIVERSE_42:
            _apply_quote_sample(runner, sym, runner.quotes.get(_quote_key(sym), {}), now_hms)

        next_minutes_due = _next_minute_refresh_due(runner,now_ist)
        need_hydrate = (
            (len(runner.hydrated) < len(STEPUP_UNIVERSE_42)
             and (refresh or _time.monotonic() >= runner.prebar_retry_after))
            or next_minutes_due
        )
        if need_hydrate and (runner.hydrate_task is None or runner.hydrate_task.done()):
            runner.hydrate_task = asyncio.create_task(
                _hydrate_session(runner, client),
                name=f"stepup-hydrate-{user.user_id}",
            )

    rows = []
    for sym in STEPUP_UNIVERSE_42:
        close_override = runner.close_settled_labels.get(sym)
        st = runner.engine.get_state(sym)
        if st is not None and market_open:
            age = (int(now_ist.timestamp()) - _hms_to_epoch(runner.session_date, st.last_ts)) if st.last_ts else float("inf")
            if age < 0 or age > 75:
                from dataclasses import replace
                st = replace(st, active=False, unavailable_reason="Current symbol observation stale")
        if runner.tick_tape is not None and runner.tick_tape.dropped_frames:
            if st is not None:
                from dataclasses import replace
                st = replace(st, active=False, unavailable_reason="Tape recording incomplete; resync required")
        row = project_row(
                sym,
                st,
                runner.quotes.get(_quote_key(sym)),
                signal_time_override=close_override[0] if close_override else None,
                signal_time_note=close_override[1] if close_override else (
                    "Reconstructed from completed bar closes and available timestamped observations; exact intraminute trigger unknown"
                    if runner.data_sources.get(sym) in ("backfill_1m", "hybrid_tape_and_1m") else None),
                data_source=runner.data_sources.get(sym),
            )
        if st is None and runner.data_sources.get(sym) == "incomplete_history":
            row["unavailable_reason"] = "Missing, duplicate or invalid completed symbol candles"
        elif st is None and sym not in runner.tokens:
            row["unavailable_reason"] = "Kite instrument token unresolved; awaiting instrument master"
        settlement = runner.settlement_observations.get(sym)
        row["settlement_observation"] = (
            {"time": settlement[0], "ltp": settlement[1], "source": settlement[2]}
            if settlement else None)
        row["publisher_parity_verified"] = False
        rows.append(row)
    buy_rows, sell_rows, pending_rows = sort_stepup_rows(rows)
    abstained = len(pending_rows)
    hydrating = bool(runner.hydrate_task is not None and not runner.hydrate_task.done())
    live_tick_syms = len(runner.live_observed_symbols)
    snapshot_now = datetime.now(IST)
    try:
        next_strategy = runner.next_book.snapshot(
            snapshot_now,
            market_open=market_open and time(9, 15) <= snapshot_now.time() < time(15, 30),
            feed_blocked=(not runner.ticker_subscribed or bool(runner.next_queue)
                          or runner.tick_queue_overflow
                          or bool(runner.tick_tape and runner.tick_tape.dropped_frames)))
    except Exception:
        _log.exception("StepUp Next snapshot failed; original signals unaffected")
        next_strategy = None
    try:
        hybrid_exit = runner.hybrid_exit_book.snapshot(
            feed_blocked=(not runner.ticker_subscribed or runner.tick_queue_overflow
                          or bool(runner.tick_tape and runner.tick_tape.dropped_frames)),
            session_ended=now_ist.time() >= time(15, 30), as_of=now_ist.strftime("%H:%M:%S"))
    except Exception:
        _log.exception("PHP hybrid snapshot unavailable; PHP signals unaffected")
        hybrid_exit = None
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
        "next_strategy": next_strategy,
        "php_maddy_hybrid": hybrid_exit,
        "buy_count": len(buy_rows),
        "sell_count": len(sell_rows),
        "abstained_count": abstained,
        "buy_rows": buy_rows,
        "sell_rows": sell_rows,
        "pending_rows": pending_rows,
    }
