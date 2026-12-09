"""Read-only Sterling StepUp V4 signal runtime powered by active Kite data.

Computes open-anchored intraday ladder signals across the 42-instrument StepUp
universe using Kite 1m historical backfill (cold-start from 09:15:00), live
batch quotes (`get_quote`), and passive KiteTicker ticks. Never submits orders.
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
from app.services.exchanges.kite import accounts
from app.services.exchanges.kite.errors import KiteError, KiteNetworkError, KitePermissionError, KiteTokenError
from app.services.kite_engine.market_hours import is_trading_day, session_phase

IST = ZoneInfo("Asia/Kolkata")
_log = logging.getLogger(__name__)
_HISTORICAL_INTERVAL_DELAY_S = 0.36
_HISTORICAL_CONCURRENCY = 2
_MAX_LIVE_TICKS = 20_000


@dataclass
class SessionRunner:
    """In-memory per-account, per-session StepUp engine and market-data cache."""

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
    last_bar_ts_s: dict[str, int] = field(default_factory=dict)
    tick_queue: deque[tuple[int, float, str]] = field(default_factory=lambda: deque(maxlen=_MAX_LIVE_TICKS))
    hydrate_task: Optional[asyncio.Task[None]] = None
    hydrate_error: Optional[str] = None
    last_updated_hms: Optional[str] = None
    prebar_retry_after: float = 0.0


_runners: dict[tuple[str, str], SessionRunner] = {}
_lock = asyncio.Lock()


def clear() -> None:
    """Cancel background tasks and clear cached state (for tests and shutdown)."""
    for runner in list(_runners.values()):
        if runner.hydrate_task is not None and not runner.hydrate_task.done():
            runner.hydrate_task.cancel()
    _runners.clear()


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
    fallback_hms = datetime.fromtimestamp(unix_ms / 1000.0, tz=IST).strftime("%H:%M:%S")
    for tick in ticks:
        tok = tick.get("instrument_token")
        ltp = tick.get("last_price")
        if type(tok) is not int or tok not in runner.token_to_sym or not isinstance(ltp, (int, float)) or ltp <= 0:
            continue
        ex_ts = _parse_ts(tick.get("exchange_timestamp"))
        if ex_ts is not None and ex_ts.date().isoformat() == runner.session_date:
            hms = ex_ts.strftime("%H:%M:%S")
        else:
            hms = fallback_hms
        runner.tick_queue.append((tok, float(ltp), hms))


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
        # Targeted per-symbol fallback for sparse mocks or partial masters.
        try:
            hits = await client.search_instruments(tsym, exch, limit=20)
        except Exception:
            hits = []
        for row in hits or ():
            if str(row.get("tradingsymbol") or "").upper() == tsym.upper() and type(row.get("instrument_token")) is int:
                tokens[sym] = int(row["instrument_token"])
                break
    return tokens


def _parse_quote_hms(q: Mapping[str, Any], session_date: str, default_hms: str) -> str:
    for key in ("last_trade_time", "timestamp"):
        dt = _parse_ts(q.get(key))
        if dt is not None and dt.date().isoformat() == session_date:
            return dt.strftime("%H:%M:%S")
    return default_hms


def _seed_opening_provisional(
    runner: SessionRunner,
    sym: str,
    q: Mapping[str, Any],
    default_hms: str,
) -> bool:
    """Seed provisional 09:15:20..09:16:15 state before the first 1m bar closes."""
    if not q or runner.engine.get_state(sym) is not None:
        return False
    ltp = q.get("last_price")
    ohlc = q.get("ohlc") if isinstance(q.get("ohlc"), Mapping) else {}
    s_open = ohlc.get("open")
    if not isinstance(ltp, (int, float)) or ltp <= 0 or not isinstance(s_open, (int, float)) or s_open <= 0:
        return False
    hms = _parse_quote_hms(q, runner.session_date, default_hms)
    if not ("09:15:20" <= hms < "09:16:15"):
        return False
    runner.engine.seed_from_open_bar(
        symbol=sym,
        session_date=runner.session_date,
        session_open=s_open,
        bar0_close=ltp,
        ts=hms,
        day_high=ohlc.get("high"),
        day_low=ohlc.get("low"),
    )
    return True


def _apply_quote_sample(runner: SessionRunner, sym: str, q: Mapping[str, Any], default_hms: str) -> None:
    """Feed latest quote LTP onto already-hydrated symbols cleanly without skipping 09:15 replay."""
    if not q or sym not in runner.hydrated:
        return
    ltp = q.get("last_price")
    ohlc = q.get("ohlc") if isinstance(q.get("ohlc"), Mapping) else {}
    s_open = ohlc.get("open")
    if not isinstance(ltp, (int, float)) or ltp <= 0 or not isinstance(s_open, (int, float)) or s_open <= 0:
        return

    hms = _parse_quote_hms(q, runner.session_date, default_hms)
    st = runner.engine.get_state(sym)
    if st is None or not st.active:
        return
    if st.last_ts and hms < st.last_ts:
        hms = st.last_ts
    try:
        runner.engine.on_tick(
            symbol=sym,
            ltp=ltp,
            session_open=st.session_open,
            session_date=runner.session_date,
            ts=hms,
            day_high=ohlc.get("high"),
            day_low=ohlc.get("low"),
        )
    except ValueError:
        pass


def _drain_live_ticks(runner: SessionRunner) -> None:
    """Apply buffered KiteTicker live ticks chronologically onto hydrated states."""
    while runner.tick_queue:
        tok, ltp, hms = runner.tick_queue.popleft()
        sym = runner.token_to_sym.get(tok)
        if not sym or sym not in runner.hydrated:
            continue
        st = runner.engine.get_state(sym)
        if st is None or not st.active:
            continue
        if st.last_ts and hms < st.last_ts:
            hms = st.last_ts
        try:
            runner.engine.on_tick(
                symbol=sym,
                ltp=ltp,
                session_open=st.session_open,
                session_date=runner.session_date,
                ts=hms,
            )
        except ValueError:
            pass


def _replay_candles(
    runner: SessionRunner,
    sym: str,
    candles: list[Any],
    quote: Mapping[str, Any],
) -> bool:
    """Replay sorted session 1m bars into StepUpLadderEngine starting cold at 09:15."""
    parsed: list[tuple[int, str, float, float, float, float]] = []
    for raw in candles or ():
        if not isinstance(raw, (list, tuple)) or len(raw) < 5:
            continue
        dt = _parse_ts(raw[0])
        if dt is None or dt.date().isoformat() != runner.session_date:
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
    if not parsed:
        return False

    ohlc = quote.get("ohlc") if isinstance(quote.get("ohlc"), Mapping) else {}
    q_open = ohlc.get("open")
    session_open = float(q_open) if isinstance(q_open, (int, float)) and q_open > 0 else parsed[0][2]

    # Reset symbol cleanly onto a fresh engine instance if re-hydrating after midnight/manual refresh.
    local_engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
    _, _, _, h0, l0, c0 = parsed[0]
    local_engine.seed_from_open_bar(
        symbol=sym,
        session_date=runner.session_date,
        session_open=session_open,
        bar0_close=c0,
        ts="09:15:20",
        day_high=h0,
        day_low=l0,
    )
    run_high = h0
    run_low = l0
    last_ts_s = parsed[0][0]
    for ts_s, hms, o, h, l, c in parsed[1:]:
        run_high = max(run_high, h)
        run_low = min(run_low, l)
        for px in (o, h, l, c):
            local_engine.on_tick(
                symbol=sym,
                ltp=px,
                session_open=session_open,
                session_date=runner.session_date,
                ts=hms,
                day_high=run_high,
                day_low=run_low,
            )
        last_ts_s = ts_s

    replayed = local_engine.get_state(sym)
    if replayed is not None:
        runner.engine._states[sym] = replayed  # noqa: SLF001 - atomic single-symbol install
    runner.last_bar_ts_s[sym] = last_ts_s
    runner.hydrated.add(sym)
    return True


async def _hydrate_session(runner: SessionRunner, client: Any) -> None:
    """Backfill 09:15..now 1m bars for all unresolved StepUp instruments cleanly."""
    sem = asyncio.Semaphore(_HISTORICAL_CONCURRENCY)
    frm = f"{runner.session_date} 09:15:00"
    to = f"{runner.session_date} 15:35:00"
    provisional_seen = False

    async def _one(sym: str) -> None:
        nonlocal provisional_seen
        if sym in runner.hydrated:
            return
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
            if not _replay_candles(runner, sym, candles, quote):
                now_ist = datetime.now(IST)
                if (
                    now_ist.date().isoformat() == runner.session_date
                    and time(9, 15, 20) <= now_ist.time() < time(9, 16, 15)
                ):
                    if _seed_opening_provisional(runner, sym, quote, now_ist.strftime("%H:%M:%S")):
                        provisional_seen = True

    try:
        if not runner.tokens:
            tokens = await _resolve_tokens(client)
            if not _account_matches(runner.user_id, runner.account_id, runner.login_stamp, client):
                return
            runner.tokens = tokens
            runner.token_to_sym = {tok: sym for sym, tok in tokens.items()}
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
            if runner is not None and runner.hydrate_task is not None and not runner.hydrate_task.done():
                runner.hydrate_task.cancel()
            runner = SessionRunner(
                user_id=user.user_id,
                account_id=acct_id,
                login_stamp=stamp,
                session_date=session_str,
            )
            _runners[key] = runner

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

    rows = [
        project_row(sym, runner.engine.get_state(sym), runner.quotes.get(_quote_key(sym)))
        for sym in STEPUP_UNIVERSE_42
    ]
    buy_rows, sell_rows, pending_rows = sort_stepup_rows(rows)
    abstained = sum(
        1 for sym in STEPUP_UNIVERSE_42
        if (st := runner.engine.get_state(sym)) is not None and not st.active
    )
    hydrating = bool(runner.hydrate_task is not None and not runner.hydrate_task.done())
    return {
        **base,
        "updated_time": runner.last_updated_hms or base["updated_time"],
        "hydrated_count": len(runner.hydrated),
        "hydrating": hydrating,
        "hydrate_error": runner.hydrate_error,
        "buy_count": len(buy_rows),
        "sell_count": len(sell_rows),
        "abstained_count": abstained,
        "buy_rows": buy_rows,
        "sell_rows": sell_rows,
        "pending_rows": pending_rows,
    }
