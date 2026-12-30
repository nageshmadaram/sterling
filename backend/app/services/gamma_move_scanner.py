"""Kite market-data adapter for GAMMA-UNWIND client 0.8.2 / S1.6.0."""
from __future__ import annotations

from app.services import scanner_reads
from app.core.history_read_timing import history_scope, phase, event

import asyncio
import json
import math
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, time as dtime
from typing import Optional

from app.core.async_work import run_blocking
from app.core.logging import get_logger
from app.engines.gamma_move import (
    Candle, ContractEngine, GammaMoveConfig, GammaSignal, InstrumentRef, WatchContract,
    compute_zones, daily_atr_pct, lists_for, pick_levels, select_strikes,
    trading_days_between,
)
from app.services.gamma_move import nfo_dump, stock_underlyings
from app.engines.gamma_move.selection import default_tick, in_band
from app.engines.gamma_move.trigger import observed_oi, oi_drop

log = get_logger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
_HISTORICAL_RATE = 2.6
_QUOTE_RATE = 0.8
_QUOTE_BATCH = 400


class Pacer:
    def __init__(self, rate: float):
        self._gap = 1.0 / max(rate, 0.01)
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if now < self._next:
                await asyncio.sleep(self._next - now)
                now = time.monotonic()
            self._next = now + self._gap


@dataclass
class RuntimeWatch:
    contract: WatchContract
    engine: ContractEngine
    closed_bars: list[Candle]
    underlying_bars: list[Candle]
    spot: float
    forming: Candle | None = None
    underlying_forming: Candle | None = None
    oi_peak_today: float = 0.0
    oi_peak_day: date | None = None
    # Exchange timestamp (epoch ms) of the latest option tick. 0 = no live tick
    # since this runtime was built, so any price shown is a bar, not a quote.
    last_tick_ms: int = 0
    last_underlying_tick_ms: int = 0
    last_option_cumulative: float | None = None
    last_underlying_cumulative: float | None = None
    stream_blockers: set[str] = field(default_factory=set)


_runtime: dict[str, dict[int, RuntimeWatch]] = {}
_stats: dict[str, dict] = {}
_issue: dict[str, str] = {}
_levels_cache: dict[tuple[str, str], tuple[dict, dict, dict, dict]] = {}


def _bar_inputs_key(uid: str, day: date) -> str:
    return f"gamma_unwind_bar_inputs:{uid}:{day.isoformat()}"


_bar_inputs_cache: dict[tuple[str, str], dict[tuple[int, int], tuple[float, float]]] = {}
_bar_inputs_dirty: set[tuple[str, str]] = set()


def _read_bar_inputs(uid: str, day: date) -> dict[tuple[int, int], tuple[float, float]]:
    try:
        from app.services import db
        raw = db.get_config(_bar_inputs_key(uid, day))
        data = json.loads(raw) if isinstance(raw, str) and raw else (raw or [])
    except Exception as exc:
        log.debug("gamma_unwind bar-input restore unavailable for %s: %s", uid, exc)
        return {}
    out: dict[tuple[int, int], tuple[float, float]] = {}
    for row in data if isinstance(data, list) else []:
        if not isinstance(row, list) or len(row) != 4:
            continue
        try:
            token, ts_ms, oi_now, oi_peak = row
            now, peak = observed_oi(oi_now), observed_oi(oi_peak)
            if now is not None and peak is not None and oi_drop(now, peak) is not None:
                out[(int(token), int(ts_ms))] = (now, peak)
        except (TypeError, ValueError):
            continue
    return out


def _load_bar_inputs(uid: str, day: date) -> dict[tuple[int, int], tuple[float, float]]:
    """Exact per-close OI inputs, matching the reference client's recorder.

    Memoised per (uid, day): the tick path writes one row per watched contract
    every five minutes, and re-reading + re-serialising the whole day for each
    one blocked the event loop on SQLite.
    """
    key = (uid, day.isoformat())
    cached = _bar_inputs_cache.get(key)
    if cached is None:
        cached = _read_bar_inputs(uid, day)
        _bar_inputs_cache[key] = cached
        for stale in [k for k in _bar_inputs_cache if k[0] == uid and k != key]:
            # A midnight rollover must NOT discard yesterday's uncommitted OI
            # bars if an earlier SQLite flush failed. Keep dirty days and
            # their payload until a later flush commits them successfully.
            if stale not in _bar_inputs_dirty:
                _bar_inputs_cache.pop(stale, None)
    return dict(cached)


def _save_bar_input(uid: str, token: int, bar_ts_ms: int,
                    oi_now: float, oi_peak: float) -> None:
    """Record one close's OI inputs; persisted by flush_bar_inputs()."""
    if oi_drop(oi_now, oi_peak) is None:
        return
    day = datetime.fromtimestamp(bar_ts_ms / 1000, IST).date()
    key = (uid, day.isoformat())
    _load_bar_inputs(uid, day)
    _bar_inputs_cache[key][(int(token), int(bar_ts_ms))] = (
        float(oi_now), float(oi_peak),
    )
    _bar_inputs_dirty.add(key)


def flush_bar_inputs(uid: str | None = None) -> None:
    """Write dirty bar-input days once (one SQLite write per batch, not per bar)."""
    for key in [k for k in list(_bar_inputs_dirty) if uid is None or k[0] == uid]:
        rows = _bar_inputs_cache.get(key) or {}
        payload = [
            [tok, ts, vals[0], vals[1]]
            for (tok, ts), vals in sorted(rows.items())
        ]
        try:
            from app.services import db
            # set_config() swallows disk errors and returns normally, which
            # previously cleared the dirty flag even when NO OI evidence was
            # stored. Strict persistence ensures the next flush retries it.
            db.set_config_strict(
                _bar_inputs_key(key[0], date.fromisoformat(key[1])),
                json.dumps(payload, separators=(",", ":"), allow_nan=False),
            )
            _bar_inputs_dirty.discard(key)
        except Exception as exc:
            log.warning("gamma_unwind bar-input persist failed for %s: %s",
                        key[0], exc)


def reset_bar_input_cache() -> None:
    _bar_inputs_cache.clear()
    _bar_inputs_dirty.clear()


def runtimes(uid: str) -> dict[int, RuntimeWatch]:
    return _runtime.get(uid, {})


def has_watchers(uid: str) -> bool:
    return bool(_runtime.get(uid))


def clear_levels(uid: str | None = None) -> None:
    if uid is None:
        _levels_cache.clear()
        return
    for key in [k for k in _levels_cache if k[0] == uid]:
        _levels_cache.pop(key, None)


def clear_runtime(uid: str | None = None) -> None:
    if uid is None:
        _runtime.clear()
    else:
        _runtime.pop(uid, None)


def invalidate_runtime(uid: str | None = None) -> None:
    """Invalidate live watches and the completion state derived from them.

    Signal-affecting config changes must make the next scheduler cycle rebuild
    the watchlist even if today's previous scheduled scan had completed.
    """
    clear_runtime(uid)
    if uid is None:
        _stats.clear()
        _issue.clear()
    else:
        _stats.pop(uid, None)
        _issue.pop(uid, None)


def scan_stats(uid: str) -> dict:
    return _stats.get(uid, {})


def completed_scan_for_day(uid: str, day: date) -> bool:
    """True only for a completed live watchlist build on this trading day.

    A legitimate zero-watch result is still complete. Failed/no-session attempts
    have no stage_b and must remain retryable.
    """
    stats = _stats.get(uid) or {}
    if stats.get("issue"):
        return False
    if not isinstance(stats.get("stage_b"), dict):
        return False
    try:
        ran_ms = int(stats.get("last_run_ms") or 0)
        ran_day = datetime.fromtimestamp(ran_ms / 1000, IST).date()
    except (TypeError, ValueError, OSError):
        return False
    return ran_ms > 0 and ran_day == day


def scan_issue(uid: str) -> str:
    return _issue.get(uid, "")


def _ms(raw) -> int:
    if isinstance(raw, (int, float)):
        return int(raw if raw > 10_000_000_000 else raw * 1000)
    try:
        return int(datetime.fromisoformat(str(raw)).timestamp() * 1000)
    except Exception:
        return 0


def _to_candles(rows, *, oi: bool = False) -> list[Candle]:
    out: list[Candle] = []
    for row in rows or []:
        if isinstance(row, dict):
            d = row
        elif len(row) >= 6:
            d = {
                "date": row[0], "open": row[1], "high": row[2],
                "low": row[3], "close": row[4], "volume": row[5],
                "oi": row[6] if len(row) > 6 else None,
            }
        else:
            continue
        if oi and observed_oi(d.get("oi")) is None:
            raise ValueError("OPTION_HISTORY_OI_UNAVAILABLE")
        try:
            bar = Candle(
                ts_ms=_ms(d.get("date")),
                open=float(d.get("open") or 0),
                high=float(d.get("high") or 0),
                low=float(d.get("low") or 0),
                close=float(d.get("close") or 0),
                volume=float(d.get("volume") or 0),
                oi=observed_oi(d.get("oi")) if oi else 0.0,
            )
        except (TypeError, ValueError):
            continue
        if bar.ts_ms > 0 and bar.close > 0:
            out.append(bar)
    return out


async def _historical(client, pacer: Pacer, token: int, interval: str,
                      frm: str, to: str, oi: bool) -> list:
    from app.services.gamma_move_history_cache import historical
    return await historical(client, token, interval, frm, to, oi,
        lambda start, end: _historical_uncached(client, pacer, token, interval, start, end, oi))


async def _historical_uncached(client, pacer: Pacer, token: int, interval: str,
                              frm: str, to: str, oi: bool) -> list:
    # These are idempotent market-data GETs; order writes never enter this retry.
    import httpx
    from app.services.exchanges.kite.errors import KiteNetworkError
    for attempt in range(1, 4):
        with phase('local_pacer'):
            await pacer.wait()
        try:
            event('fetch_attempt')
            raw = await scanner_reads.history(client, int(token), interval, frm, to, False, oi)
        except (TimeoutError, httpx.TransportError, KiteNetworkError) as exc:
            if attempt == 3:
                exc.add_note(f"historical_read attempts=3 token={token} interval={interval}")
                raise
            event('transport_retry')
            with phase('retry_backoff'):
                await asyncio.sleep(0.25 * (2 ** (attempt - 1)))
            continue
        return (raw.get("candles") if isinstance(raw, dict) else raw) or []



async def _quote_batched(client, keys: list[str]) -> dict:
    async def read(chunk):
        return await scanner_reads.quotes(client, chunk) or {}

    return await scanner_reads.QuoteBatches(_QUOTE_BATCH, 1 / _QUOTE_RATE).collect(keys, read)


# Generic quote helpers retained because intraday.py imports them.
def _quote_of(quotes: dict, key: str) -> dict:
    return quotes.get(key) or quotes.get(key.split(":", 1)[-1]) or {}


def _spread_pct(quote: dict) -> float | None:
    depth = quote.get("depth") or {}
    bids = depth.get("buy") or []
    asks = depth.get("sell") or []
    bid = float((bids[0] or {}).get("price") or 0.0) if bids else 0.0
    ask = float((asks[0] or {}).get("price") or 0.0) if asks else 0.0
    if bid <= 0 or ask <= 0:
        return None
    mid = (bid + ask) / 2.0
    return (ask - bid) / mid * 100.0 if mid > 0 else None


def _completed(candles: list[Candle], minutes: int,
               now_ms: int) -> list[Candle]:
    if not candles:
        return []
    width = minutes * 60_000
    last = candles[-1]
    if last.ts_ms <= now_ms < last.ts_ms + width:
        return candles[:-1]
    return candles


def _closed_daily(candles: list[Candle], today: date) -> list[Candle]:
    now = datetime.now(IST)
    if (candles
            and datetime.fromtimestamp(candles[-1].ts_ms / 1000, IST).date() == today
            and (now.hour, now.minute) < (15, 30)):
        return candles[:-1]
    return candles


async def _refresh_cached_levels(client, cfg: GammaMoveConfig, cached):
    """Re-price cached daily zone bars with current underlying spot quotes.

    Daily candles/zones are stable inside the session, but support/resistance
    *selection and distance* are functions of the current spot. Reusing the
    09:20 spot at the 13:15 build can select the wrong side/strike.
    """
    _old_levels, old_spots, atrs, underlying = cached
    names = sorted(underlying)
    quotes = await _quote_batched(
        client, [f"NSE:{name}" for name in names]
    ) if names else {}
    levels: dict = {}
    spots: dict = {}
    for name in names:
        spot = float(
            _quote_of(quotes, f"NSE:{name}").get("last_price") or 0
        )
        if spot <= 0:
            # No current spot => this symbol cannot be selected truthfully.
            continue
        bars = list((underlying.get(name) or (0, []))[1] or [])
        if not bars:
            continue
        levels[name] = pick_levels(compute_zones(bars, cfg), spot)
        spots[name] = spot
    return levels, spots, atrs, underlying


async def _level_stage(uid: str, cfg: GammaMoveConfig, client, today: date):
    cache_key = (uid, today.isoformat())
    cached = _levels_cache.get(cache_key)
    if cached is not None:
        return await _refresh_cached_levels(client, cfg, cached)
    nfo = await nfo_dump(uid)
    names = stock_underlyings(nfo, cfg)
    eq = await client.search_instruments("", "NSE", limit=1_000_000)
    tokens = {
        str(r.get("tradingsymbol") or "").upper():
            int(r.get("instrument_token") or 0)
        for r in eq if r.get("segment") == "NSE"
    }
    quotes = await _quote_batched(
        client, [f"NSE:{name}" for name in names]
    ) if names else {}
    pacer = Pacer(_HISTORICAL_RATE)
    frm = (today - timedelta(
        days=max(800, cfg.zone_daily_bars * 2)
    )).isoformat()
    levels: dict = {}
    spots: dict = {}
    atrs: dict = {}
    underlying: dict = {}
    errors: list[str] = []
    history_attempts = 0
    history_successes = 0
    for name in names:
        token = tokens.get(name)
        spot = float(
            _quote_of(quotes, f"NSE:{name}").get("last_price") or 0
        )
        if not token or spot <= 0:
            continue
        history_attempts += 1
        try:
            raw = await _historical(
                client, pacer, token, "day", frm, today.isoformat(), False
            )
            history_successes += 1
        except Exception as exc:
            errors.append(str(exc))
            continue
        bars = _closed_daily(_to_candles(raw), today)[-cfg.zone_daily_bars:]
        if len(bars) < 2 * cfg.zone_pivot_len + cfg.zone_atr_len:
            continue
        state = await run_blocking(compute_zones, bars, cfg)
        levels[name] = pick_levels(state, spot)
        spots[name] = spot
        atrs[name] = await run_blocking(daily_atr_pct, bars)
        underlying[name] = (token, bars)
    if errors:
        # A partial broker/history outage is not evidence that the failed
        # underlyings are ineligible. Never cache a truncated universe: leave
        # the scheduled slot incomplete so a later cycle retries the exact day
        # with fresh broker history instead of suppressing signals silently.
        qualifier = (
            "unavailable"
            if history_attempts > 0 and history_successes == 0
            else "partially unavailable"
        )
        message = f"broker daily history {qualifier}: {errors[0]}"
        _issue[uid] = message
        raise RuntimeError(message)
    for key in [k for k in _levels_cache if k[0] == uid and k != cache_key]:
        _levels_cache.pop(key, None)
    _levels_cache[cache_key] = (levels, spots, atrs, underlying)
    return _levels_cache[cache_key]


def _approaching(levels, cfg: GammaMoveConfig) -> tuple[bool, bool]:
    support = (
        levels.support is not None
        and levels.dist_support_pct is not None
        and 0 <= levels.dist_support_pct <= cfg.stock_band_pct + 1e-9
    )
    resistance = (
        levels.resistance is not None
        and levels.dist_resistance_pct is not None
        and 0 <= levels.dist_resistance_pct <= cfg.stock_band_pct + 1e-9
    )
    return support, resistance


async def mark_levels(
    uid: str,
    cfg: GammaMoveConfig,
    *,
    today: Optional[date] = None,
) -> dict:
    """Run the reference mark-levels job without rebuilding watchlists.

    The uploaded client schedules this at 09:20 and 16:00 IST. Recompute from
    broker daily candles after clearing the tenant/day cache, then retain the
    result for the next watchlist build.
    """
    from app.services.exchanges.kite import accounts

    acct = accounts.get_active(uid)
    if not acct:
        raise RuntimeError("No active Kite account")
    client = await accounts.acquire_client(acct)
    day = today or datetime.now(IST).date()
    clear_levels(uid)
    levels, spots, atrs, underlying = await _level_stage(
        uid, cfg, client, day
    )
    return {
        "day": day.isoformat(),
        "symbols": len(levels),
        "spots": len(spots),
        "atr_values": len(atrs),
        "underlyings": len(underlying),
        "issue": _issue.get(uid, ""),
    }


def _ranking_evidence_complete(rows, side, spot, edge, cfg) -> bool:
    """Do not claim highest OI when a potentially eligible strike is missing."""
    for row in rows:
        strike = observed_oi(row.get("strike"))
        if strike is None or strike <= 0:
            return False
        if not (strike < spot if side == "PE" else strike > spot):
            continue
        if not in_band(strike, edge, cfg.strike_band_pct):
            continue
        oi = observed_oi(row.get("oi"))
        if oi is None or not oi.is_integer():
            return False
        # An observed zero is not eligible regardless of premium.
        if oi > 0 and cfg.min_premium_ticks > 0:
            premium = observed_oi(row.get("last_price"))
            if premium is None:
                return False
    return True


async def _watchlist_stage(uid: str, cfg: GammaMoveConfig, client,
                           levels: dict, spots: dict, atrs: dict,
                           underlying: dict, today: date) -> list[WatchContract]:
    dump = await nfo_dump(uid)
    by_name: dict[str, list[dict]] = {}
    for row in dump:
        if row.get("segment") == "NFO-OPT":
            by_name.setdefault(
                str(row.get("name") or "").upper(), []
            ).append(row)
    watches: list[WatchContract] = []
    for name, level in levels.items():
        support, resistance = _approaching(level, cfg)
        if not (support or resistance):
            continue
        rows = by_name.get(name, [])
        expiries = sorted({
            str(r.get("expiry") or "")[:10]
            for r in rows if r.get("expiry")
        })
        for spec in lists_for(today, expiries, cfg):
            if spec.side == "PE" and not support:
                continue
            if spec.side == "CE" and not resistance:
                continue
            edge = float(
                level.support.top if spec.side == "PE"
                else level.resistance.bottom
            )
            instrument_rows = [
                r for r in rows
                if str(r.get("expiry") or "")[:10]
                    == spec.expiry_date.isoformat()
                and str(r.get("instrument_type") or "") == spec.side
            ]
            keys = [
                f"NFO:{r.get('tradingsymbol')}" for r in instrument_rows
            ]
            quotes = await _quote_batched(client, keys) if keys else {}
            selectable: list[dict] = []
            for row in instrument_rows:
                quote = _quote_of(
                    quotes, f"NFO:{row.get('tradingsymbol')}"
                )
                item = dict(row)
                item.update({
                    "option_type": spec.side,
                    "oi": quote.get("oi"),
                    "last_price": quote.get("last_price"),
                    "ltp": quote.get("last_price"),
                    # Reference is fail-open when previous-session turnover
                    # cannot be obtained. Kite quote does not provide prior volume.
                    "previous_close": None,
                    "previous_volume": None,
                })
                selectable.append(item)
            lot_raw = (
                instrument_rows[0].get("lot_size")
                if instrument_rows else None
            )
            try:
                lot = int(lot_raw) if lot_raw not in (None, "") else None
            except (TypeError, ValueError):
                lot = None
            if not _ranking_evidence_complete(selectable, spec.side, spots[name], edge, cfg):
                diagnostics = _stats.setdefault(uid, {}).setdefault("ranking_diagnostics", [])
                diagnostics.append({"underlying":name,"expiry":spec.expiry_date.isoformat(),
                                    "side":spec.side,"reason":"incomplete_strike_ranking_evidence"})
                del diagnostics[:-50]
                continue
            # The shared selector parses OI before applying geometry. Pass
            # only relevant strikes, whose raw OI/premium was validated above.
            relevant = [
                row for row in selectable
                if (float(row["strike"]) < spots[name] if spec.side == "PE"
                    else float(row["strike"]) > spots[name])
                and in_band(float(row["strike"]), edge, cfg.strike_band_pct)
            ]
            for pick in select_strikes(
                    relevant, spec.side, spots[name], edge, lot, cfg):
                token = int(pick.get("instrument_token") or 0)
                symbol = str(pick.get("tradingsymbol") or "")
                if not token or not symbol:
                    continue
                watches.append(WatchContract(
                    underlying=name,
                    underlying_token=int(underlying[name][0]),
                    list_name=spec.list_name,
                    instrument=InstrumentRef(
                        str(token),
                        symbol,
                        spec.side,
                        float(pick.get("strike") or 0),
                        spec.expiry_date.isoformat(),
                        int(lot or 0),
                        float(pick.get("tick_size") or default_tick(spots[name])),
                        "NFO",
                    ),
                    tag=str(pick.get("tag") or "HOI-1"),
                    oi=int(float(pick.get("oi") or 0)),
                    candidates_n=int(pick.get("candidates_n") or 0),
                    ref_price=float(spots[name]),
                    zone_edge=edge,
                    atr_pct=atrs.get(name),
                    build_oi=float(pick.get("oi") or 0),
                    chain_ltp=float(pick.get("last_price") or 0),
                    dte=trading_days_between(today, spec.expiry_date),
                ))
    return watches


def _build_runtime(watch, cfg, bars, underlying_bars, spot, recorded_signals, recorded_inputs, today):
    """Replay into a new local engine; publish the result only on the owning loop."""
    engine = ContractEngine(watch, cfg)
    # Reference restart parity: replay today's closed bars and already
    # recorded E1s in timestamp order. E1 is applied BEFORE the close of
    # the bar in which it happened, exactly as the client resume path does.
    recorded = sorted(
        (
            sig for sig in (recorded_signals or [])
            if sig.contract.instrument.tradingsymbol
                == watch.instrument.tradingsymbol
            and datetime.fromtimestamp(sig.at_ms / 1000, IST).date()
                == today
        ),
        key=lambda sig: sig.at_ms,
    )
    sig_idx = 0
    replay_day: date | None = None
    for index in range(cfg.warmup_bars - 1, len(bars)):
        bar_day = datetime.fromtimestamp(
            bars[index].ts_ms / 1000, IST
        ).date()
        if replay_day is not None and bar_day != replay_day:
            # The client resets its E2/cycle state every session. Historical
            # warm-up spans multiple days, so the restart path must do the
            # same or yesterday's ARMED base can leak into today's ticks.
            engine.reset_day()
        replay_day = bar_day
        close_ms = bars[index].ts_ms + 5 * 60_000
        while sig_idx < len(recorded) and recorded[sig_idx].at_ms < close_ms:
            engine.restore_recorded_e1(recorded[sig_idx])
            sig_idx += 1
        exact = recorded_inputs.get((
            int(watch.instrument.instrument_id),
            bars[index].ts_ms,
        ))
        if exact is not None:
            engine.on_bar_close(
                bars[:index + 1],
                oi_now=exact[0],
                oi_peak_value=exact[1],
            )
        else:
            engine.on_bar_close(bars[:index + 1])
    # E1s inside the currently forming bar happened after the last close
    # but before restart/rebuild; close their cycles silently as well.
    while sig_idx < len(recorded):
        engine.restore_recorded_e1(recorded[sig_idx])
        sig_idx += 1
    today_bars = [
        b for b in bars
        if datetime.fromtimestamp(b.ts_ms / 1000, IST).date() == today
    ]
    token = int(watch.instrument.instrument_id)
    exact_peaks = [
        values[1]
        for (tok, _ts), values in recorded_inputs.items()
        if tok == token and values[1] > 0
    ]
    return RuntimeWatch(
        watch, engine, bars, underlying_bars,
        spot,
        oi_peak_today=(
            max(exact_peaks)
            if exact_peaks
            else max((b.oi for b in today_bars if b.oi > 0), default=0.0)
        ),
        oi_peak_day=today,
    )


async def _runtime_inputs(uid, day):
    key = (uid, day.isoformat())
    if key not in _bar_inputs_cache:
        read = await run_blocking(_read_bar_inputs, uid, day)
        _bar_inputs_cache.setdefault(key, read)
    return _load_bar_inputs(uid, day)


async def reuse_owner_market_data(uid, cfg, *, now, recorded_signals=None):
    """Seed only market facts into a separate virtual engine; never copy fills/E1s."""
    from app.services.simulation.identity import is_sim_uid, owner_uid
    from app.services.gamma_move import get_config
    if not is_sim_uid(uid):
        return None
    owner = owner_uid(uid)
    day = now.astimezone(IST).date()
    parent_cfg = await run_blocking(get_config, owner)
    if parent_cfg.as_dict() != cfg.as_dict() or not completed_scan_for_day(owner, day):
        return None
    parent = dict(_runtime.get(owner) or {})
    if not parent:
        return None
    now_ms = int(now.timestamp() * 1000)
    snapshots = []
    for token, rt in parent.items():
        bars = list(rt.closed_bars)
        if (rt.oi_peak_day != day or rt.engine.cfg.as_dict() != cfg.as_dict()
                or rt.stream_blockers or not bars):
            return None
        close_ms = bars[-1].ts_ms + 5 * 60_000
        if close_ms > now_ms or now_ms-close_ms > 10 * 60_000:
            return None
        snapshots.append((token, rt.contract, bars, list(rt.underlying_bars), float(rt.spot)))
    owner_inputs = await _runtime_inputs(owner, day)
    own_inputs = await _runtime_inputs(uid, day)
    inputs = {**owner_inputs, **own_inputs}
    new = {token: rt for token, rt in _runtime.get(uid, {}).items()
           if rt.oi_peak_day == day and rt.engine.cfg.as_dict() == cfg.as_dict()}
    for token, watch, bars, underlying_bars, spot in snapshots:
        if token not in new:
            new[token] = await run_blocking(_build_runtime, watch, cfg, bars, underlying_bars,
                                            spot, list(recorded_signals or []), inputs, day)
    _runtime[uid] = new
    parent_stats = _stats[owner]
    _stats[uid] = {
        # Reusing selection facts does not rerun the owner's warmup operation.
        **{k: v for k, v in parent_stats.items() if k != 'prime_timing'},
        'last_run_ms': now_ms, 'issue': '',
        'recovery_source': 'owner_market_data',
        'selection_built_at_ms': parent_stats.get('last_run_ms'),
        'market_data_asof_ms': min(rt.closed_bars[-1].ts_ms+5*60_000 for rt in new.values()),
        'stage_c': {'watched': len(new), 'armed': sum(rt.engine.state.value == 'ARMED' for rt in new.values()),
                    'historical_requests': 0, 'seconds': 0},
    }
    _issue.pop(uid, None)
    return {'watching': len(new), 'watchlist': [watch_view(rt) for rt in new.values()],
            'recovery_source': 'owner_market_data'}


async def _option_history_batches(client, pacer, watches, frm, today, now_ms, timings):
    """Overlap at most two selected-contract reads; yield in selection order.

    Every uncached attempt still uses the caller's single rate pacer. Finish
    each bounded batch before replay or another batch, so cancellation drains
    its reads and no background task can outlive this recovery operation.
    """
    async def read(watch):
        timings['option_history_reads'] += 1
        try:
            with history_scope(timings['history_detail'], 'option'):
                raw = await _historical(
                    client, pacer, int(watch.instrument.instrument_id),
                    "5minute", frm, today.isoformat(), True,
                )
            return watch, _completed(_to_candles(raw, oi=True), 5, now_ms), None
        except Exception as exc:
            return watch, [], exc

    for offset in range(0, len(watches), 2):
        started = time.monotonic()
        results = await asyncio.gather(*(read(watch) for watch in watches[offset:offset + 2]))
        timings['option_history_batch_seconds'] += time.monotonic() - started
        for result in results:
            yield result


async def _prime_runtime(
    uid: str,
    cfg: GammaMoveConfig,
    client,
    watches: list[WatchContract],
    today: date,
    underlying: dict,
    spots: dict,
    recorded_signals: list[GammaSignal] | None = None,
    *,
    timings: dict | None = None,
) -> list[str]:
    """Warm selected contracts; return broker/history failures that make the scan partial.

    Insufficient warmup is a valid structural mute (not a transport failure), but
    an exception while reading a selected contract or its underlying is unknown
    evidence. The caller must keep the scheduled slot retryable in that case.
    """
    started = time.monotonic()
    timings = {} if timings is None else timings
    timings.update(option_history_reads=0, underlying_history_reads=0,
                   engine_replays=0, retained_contracts=0,
                   option_history_batch_seconds=0.0, underlying_history_seconds=0.0,
                   engine_replay_wall_seconds=0.0, recorded_inputs_seconds=0.0)
    timings['history_detail'] = {}
    pacer = Pacer(_HISTORICAL_RATE)
    frm = (today - timedelta(days=7)).isoformat()
    now_ms = int(datetime.now(IST).timestamp() * 1000)
    # Later reference builds add names; do not discard a watched contract or
    # reset its live E2/OI cycle just because its spot has left the zone.
    new: dict[int, RuntimeWatch] = {
        token: rt for token, rt in _runtime.get(uid, {}).items()
        if rt.oi_peak_day == today
    }
    retained_pairs = {(rt.contract.underlying, rt.contract.list_name) for rt in new.values()}
    timings['retained_contracts'] = len(new)
    underlying_5m: dict[str, list[Candle]] = {}
    underlying_failures: dict[str, str] = {}
    failures: list[str] = []
    inputs_started = time.monotonic()
    recorded_inputs = await _runtime_inputs(uid, today)
    timings['recorded_inputs_seconds'] = time.monotonic() - inputs_started
    pending = [watch for watch in watches
               if (watch.underlying, watch.list_name) not in retained_pairs]
    async for watch, bars, exc in _option_history_batches(
        client, pacer, pending, frm, today, now_ms, timings,
    ):
        if exc is not None:
            message = (
                f"{watch.instrument.tradingsymbol}: option 5-minute history unavailable ({exc})"
            )
            log.warning("gamma_unwind %s", message)
            failures.append(message)
            continue
        if len(bars) < cfg.warmup_bars:
            continue
        if watch.underlying not in underlying_5m:
            read_started = time.monotonic()
            timings['underlying_history_reads'] += 1
            try:
                with history_scope(timings['history_detail'], 'underlying'):
                    raw = await _historical(
                        client, pacer, watch.underlying_token,
                        "5minute", frm, today.isoformat(), False
                    )
                underlying_5m[watch.underlying] = _completed(
                    _to_candles(raw), 5, now_ms
                )
            except Exception as exc:
                underlying_5m[watch.underlying] = []
                underlying_failures[watch.underlying] = (
                    f"{watch.underlying}: underlying 5-minute history unavailable ({exc})"
                )
            finally:
                timings['underlying_history_seconds'] += time.monotonic() - read_started
        if watch.underlying in underlying_failures:
            failures.append(underlying_failures[watch.underlying])
            continue
        replay_started = time.monotonic()
        timings['engine_replays'] += 1
        try:
            new[int(watch.instrument.instrument_id)] = await run_blocking(
                _build_runtime, watch, cfg, bars, underlying_5m[watch.underlying],
                spots.get(watch.underlying, watch.ref_price), recorded_signals,
                recorded_inputs, today)
        finally:
            timings['engine_replay_wall_seconds'] += time.monotonic() - replay_started
    _runtime[uid] = new
    timings['total_seconds'] = time.monotonic() - started
    return list(dict.fromkeys(failures))


async def scan_once(
    uid: str,
    cfg: GammaMoveConfig,
    *,
    today: Optional[date] = None,
    recorded_signals: list[GammaSignal] | None = None,
) -> dict:
    from app.services.exchanges.kite import accounts
    acct = accounts.get_active(uid)
    if not acct:
        raise RuntimeError("No active Kite account")
    client = await accounts.acquire_client(acct)
    day = today or datetime.now(IST).date()
    started = time.monotonic()
    started_at = datetime.now(IST)
    _issue.pop(uid, None)
    if (not getattr(client, "_access_token", "")
            and getattr(client, "_is_paper", None) is not True):
        _issue[uid] = (
            "no Kite session — Gamma-Unwind requires option OI history"
        )
        _stats[uid] = {
            "last_run_ms": int(datetime.now(IST).timestamp() * 1000),
            "issue": _issue[uid],
        }
        try:
            from app.services import gamma_move_history
            gamma_move_history.record_scan(
                uid,
                day,
                watchlist=None,
                scan=_stats[uid],
                issue=_issue[uid],
            )
        except Exception as exc:
            log.warning("gamma_unwind history persist failed for %s: %s", uid, exc)
        # A scheduled build without a usable Kite session did not complete.
        # Raising keeps the due slot retryable instead of leaving stale watches
        # active for the rest of the day.
        raise RuntimeError(_issue[uid])

    levels, spots, atrs, underlying = await _level_stage(
        uid, cfg, client, day
    )
    stage_a = time.monotonic()
    watches = await _watchlist_stage(
        uid, cfg, client, levels, spots, atrs, underlying, day
    )
    stage_b = time.monotonic()
    prime_timing = {}
    prime_failures = (await _prime_runtime(
        uid, cfg, client, watches, day, underlying, spots,
        recorded_signals=recorded_signals, timings=prime_timing,
    )) or []
    stage_c = time.monotonic()
    if prime_failures:
        message = f"Gamma-Unwind watcher history incomplete: {prime_failures[0]}"
        _issue[uid] = message
        clear_runtime(uid)
        _stats[uid] = {
            "last_run_ms": int(datetime.now(IST).timestamp() * 1000),
            "stage_a": {
                "scanned": len(levels),
                "near_level": sum(
                    1 for level in levels.values()
                    if any(_approaching(level, cfg))
                ),
                "seconds": round(stage_a - started, 2),
            },
            "stage_b": {
                "candidates": len(watches),
                "seconds": round(stage_b - stage_a, 2),
            },
            "stage_c": {
                "watched": 0,
                "armed": 0,
                "historical_requests": len(watches),
                "seconds": round(stage_c - stage_b, 2),
            },
            "total_seconds": round(stage_c - started, 2),
            "prime_timing": prime_timing,
            "issue": message,
            "coverage": prime_failures[:20],
        }
        try:
            from app.services import gamma_move_history
            gamma_move_history.record_scan(
                uid,
                day,
                watchlist=None,
                scan=_stats[uid],
                issue=message,
                coverage=prime_failures,
            )
        except Exception as exc:
            log.warning("gamma_unwind history persist failed for %s: %s", uid, exc)
        raise RuntimeError(message)
    from app.services.gamma_move_scan_cache import save_slot
    for clock in cfg.build_watchlists_times:
        slot = datetime.combine(day, dtime(*map(int, clock.split(':'))), IST)
        if 0 <= (started_at - slot).total_seconds() <= 90:
            try:
                await run_blocking(save_slot, uid, cfg, slot, watches, underlying, spots)
            except Exception as exc:
                log.warning('Gamma selection cache write unavailable: %s', type(exc).__name__)
    near = sum(
        1 for level in levels.values()
        if any(_approaching(level, cfg))
    )
    _stats[uid] = {
        "last_run_ms": int(datetime.now(IST).timestamp() * 1000),
        "stage_a": {
            "scanned": len(levels),
            "near_level": near,
            "seconds": round(stage_a - started, 2),
        },
        "stage_b": {
            "candidates": len(watches),
            "seconds": round(stage_b - stage_a, 2),
        },
        "stage_c": {
            "watched": len(_runtime.get(uid, {})),
            "armed": sum(
                1 for rt in _runtime.get(uid, {}).values()
                if rt.engine.state.value == "ARMED"
            ),
            "historical_requests": len(watches),
            "seconds": round(stage_c - stage_b, 2),
        },
        "total_seconds": round(stage_c - started, 2),
        "prime_timing": prime_timing,
    }
    watchlist = [
        watch_view(rt) for rt in _runtime.get(uid, {}).values()
    ]
    try:
        from app.services import gamma_move_history
        gamma_move_history.record_scan(
            uid,
            day,
            watchlist=watchlist,
            scan=_stats[uid],
            issue=_issue.get(uid, ""),
        )
    except Exception as exc:
        log.warning("gamma_unwind history persist failed for %s: %s", uid, exc)
    return {
        "watching": len(_runtime.get(uid, {})),
        "watchlist": watchlist,
    }


async def recover_scheduled_watchlist(
    uid: str,
    cfg: GammaMoveConfig,
    *,
    build_time: datetime,
    recorded_signals: list[GammaSignal] | None = None,
) -> dict:
    """Reconstruct a missed reference watchlist at its scheduled IST timestamp.

    The supplied client builds at 09:20 and 13:15. If Sterling starts later,
    using the *current* spot/OI changes contract selection and can erase a real
    reference watch. Rebuild from historical bars at the missed slot, then
    prime the normal live runtime so subsequent E1 remains tick-driven.
    """
    from app.services.exchanges.kite import accounts
    from app.services.gamma_move_historical import (
        _last_closed as historical_last_closed,
        _underlyings as historical_underlyings,
        _watches_at as historical_watches_at,
    )

    acct = accounts.get_active(uid)
    if not acct:
        raise RuntimeError("No active Kite account")
    client = await accounts.acquire_client(acct)
    day = build_time.astimezone(IST).date()
    build_ms = int(build_time.timestamp() * 1000)
    started = time.monotonic()
    _issue.pop(uid, None)

    from app.services.gamma_move_scan_cache import load_slot, save_slot
    due_slots = [datetime.combine(day, dtime(*map(int, clock.split(':'))), IST)
                 for clock in sorted(cfg.build_watchlists_times)]
    due_slots = [slot for slot in due_slots if slot <= build_time]
    cached_slots = {slot: await run_blocking(load_slot, uid, cfg, slot) for slot in due_slots}
    if due_slots and all(value is not None for value in cached_slots.values()):
        dump, contexts, errors, master_notes = [], {}, [], []
    else:
        dump, contexts, errors, master_notes = await historical_underlyings(uid, cfg, client, day)
    cached_underlying, cached_spots = {}, {}
    # Recover every already-due additive build, not just the last slot. A
    # restart must not forget a morning watch that later left its zone.
    watches = []
    watch_failures = []
    recovered_pairs: set[tuple[str, str]] = set()
    for clock in sorted(cfg.build_watchlists_times):
        hour, minute = map(int, clock.split(':'))
        slot_ms = int(datetime.combine(day, dtime(hour, minute), IST).timestamp() * 1000)
        if slot_ms > build_ms:
            continue
        slot = datetime.fromtimestamp(slot_ms / 1000, IST)
        cached = cached_slots.get(slot)
        if cached is not None:
            selected, saved_underlying, saved_spots = cached
            cached_underlying.update(saved_underlying)
            cached_spots.update(saved_spots)
            failures = []
        else:
            selected, failures = await historical_watches_at(uid, cfg, client, day, dump, contexts, slot_ms)
            from app.services.gamma_move_historical import UNTRADED_NOTE
            if not errors and not any(not str(f).startswith(UNTRADED_NOTE) for f in failures):
                slot_underlying = {name: (int(ctx.token), list(ctx.daily)) for name, ctx in contexts.items()}
                slot_spots = {name: float(bar.close) for name, ctx in contexts.items()
                              if (bar := historical_last_closed(ctx.five, slot_ms, 5)) is not None and bar.close > 0}
                try:
                    await run_blocking(save_slot, uid, cfg, slot, selected, slot_underlying, slot_spots)
                except Exception as exc:
                    log.warning('Gamma selection cache write unavailable: %s', type(exc).__name__)
        fresh_pairs = {(w.underlying, w.list_name) for w in selected} - recovered_pairs
        watches.extend(w for w in selected if (w.underlying, w.list_name) in fresh_pairs)
        recovered_pairs.update(fresh_pairs)
        watch_failures.extend(failures)
    coverage = [*master_notes, *errors, *watch_failures]

    spots: dict[str, float] = dict(cached_spots)
    underlying: dict[str, tuple[int, list[Candle]]] = dict(cached_underlying)
    for name, ctx in contexts.items():
        bar = historical_last_closed(ctx.five, build_ms, 5)
        if bar is not None and bar.close > 0:
            spots[name] = float(bar.close)
        underlying[name] = (int(ctx.token), list(ctx.daily))

    prime_timing = {}
    prime_failures = (await _prime_runtime(
        uid, cfg, client, watches, day, underlying, spots,
        recorded_signals=recorded_signals, timings=prime_timing,
    )) or []

    elapsed = round(time.monotonic() - started, 2)
    from app.services.gamma_move_historical import UNTRADED_NOTE
    hard_failures = [*errors, *(f for f in watch_failures if not str(f).startswith(UNTRADED_NOTE)),
                     *prime_failures]
    issue = ""
    if hard_failures:
        issue = f"historical watchlist recovery incomplete: {hard_failures[0]}"
        clear_runtime(uid)
    watchlist = [watch_view(rt) for rt in _runtime.get(uid, {}).values()]
    if issue:
        _issue[uid] = issue

    _stats[uid] = {
        "last_run_ms": int(datetime.now(IST).timestamp() * 1000),
        "stage_a": {
            "scanned": len(contexts),
            "near_level": None,
            "seconds": None,
        },
        "stage_b": {
            "candidates": len(watches),
            "seconds": None,
        },
        "stage_c": {
            "watched": len(_runtime.get(uid, {})),
            "armed": sum(
                1 for rt in _runtime.get(uid, {}).values()
                if rt.engine.state.value == "ARMED"
            ),
            "historical_requests": len(watches),
            "seconds": None,
        },
        "total_seconds": elapsed,
        "prime_timing": prime_timing,
        "recovered_slot": build_time.strftime("%H:%M"),
        "recovery_source": "scheduled_history",
        "cached_build_slots": sum(value is not None for value in cached_slots.values()),
        "coverage": list(dict.fromkeys(
            str(v) for v in [*coverage, *prime_failures] if v
        ))[:20],
        "issue": issue,
    }
    try:
        from app.services import gamma_move_history
        gamma_move_history.record_scan(
            uid,
            day,
            watchlist=None if issue else watchlist,
            scan=_stats[uid],
            issue=issue,
            coverage=[*coverage, *prime_failures],
        )
    except Exception as exc:
        log.warning("gamma_unwind recovery persist failed for %s: %s", uid, exc)
    if issue:
        raise RuntimeError(issue)
    return {
        "watching": len(_runtime.get(uid, {})),
        "watchlist": watchlist,
        "recovered_slot": build_time.strftime("%H:%M"),
        "coverage": _stats[uid]["coverage"],
    }


def watch_view(rt: RuntimeWatch) -> dict:
    watch = rt.contract
    ev = rt.engine.last_eval
    return {
        "id": f"watch:{watch.instrument.tradingsymbol}:{watch.list_name}",
        "state": "watching",
        "tier": "WATCH ONLY",
        # "As of" = when the last CLOSED 5m bar completed (bar stamps are opens).
        "at_ms": rt.closed_bars[-1].ts_ms + 5 * 60_000 if rt.closed_bars else 0,
        "underlying": watch.underlying,
        "reason": ("Market evidence incomplete: "+", ".join(sorted(rt.stream_blockers))
                   if rt.stream_blockers else f"{rt.engine.state.value}: waiting for E1 breakout"),
        "stream_blockers":sorted(rt.stream_blockers),
        "list_name": watch.list_name,
        "tag": watch.tag,
        "strong": bool(ev and ev.strong),
        "instrument": {
            "instrument_id": watch.instrument.instrument_id,
            "tradingsymbol": watch.instrument.tradingsymbol,
            "option_type": watch.instrument.option_type,
            "strike": watch.instrument.strike,
            "expiry": watch.instrument.expiry,
            "lot_size": watch.instrument.lot_size,
            "tick_size": watch.instrument.tick_size,
            "exchange": watch.instrument.exchange,
        },
        "watch": {
            "underlying_token": watch.underlying_token,
            "ref_price": watch.ref_price,
            "zone_edge": watch.zone_edge,
            "atr_pct": watch.atr_pct,
            "oi": watch.oi,
            "candidates_n": watch.candidates_n,
            "dte": watch.dte,
            "build_oi": watch.build_oi,
            "chain_ltp": watch.chain_ltp,
        },
        "metrics": ev.as_dict() if ev else None,
        "gates": None,
        "levels": {
            "ltp": watch.chain_ltp,
            "entry": None,
            # Reference D125: only DTE<=1 carries a premium base-low stop;
            # a swing has none before T1, so showing one would be invented.
            "stop": (
                ev.consol_lo
                if ev and watch.dte is not None and watch.dte <= 1 else None
            ),
            "t1": None,
            "t2": None,
        },
    }


def _forming_ts(ts_ms: int) -> int:
    return (ts_ms // (5 * 60_000)) * (5 * 60_000)


def _tick_ts_ms(tick: dict, fallback: int) -> int:
    # Last trade time identifies a trade, not the observation time of OI
    # and cumulative volume. Never manufacture a quote timestamp from it.
    for key in ("exchange_timestamp", "timestamp"):
        raw = tick.get(key)
        if raw is None:
            continue
        if isinstance(raw,bool):
            return 0
        try:
            if isinstance(raw,(int,float)):
                if not math.isfinite(raw) or raw <= 0:
                    return 0
                value = _ms(raw)
            else:
                parsed = raw if isinstance(raw,datetime) else datetime.fromisoformat(str(raw))
                # Kite's exchange-local naive timestamp is IST, independent of host TZ.
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=IST)
                value = int(parsed.timestamp()*1000)
            datetime.fromtimestamp(value/1000, IST)
        except (ValueError, TypeError, OverflowError, OSError):
            return 0
        return value if value > 0 else 0
    return fallback


def _ensure_runtime_day(rt: RuntimeWatch, day: date) -> None:
    """Reset every day-scoped watcher state before the first new-day tick."""
    if rt.oi_peak_day is None:
        rt.oi_peak_day = day
        rt.oi_peak_today = 0.0
        return
    if rt.oi_peak_day == day:
        return

    rt.engine.reset_day()
    rt.forming = None
    rt.underlying_forming = None
    rt.oi_peak_today = 0.0
    rt.oi_peak_day = day
    rt.last_underlying_tick_ms = 0
    rt.last_option_cumulative = rt.last_underlying_cumulative = None
    rt.stream_blockers.clear()


def _stream_check(rt, *, underlying: bool, ts_ms: int, cumulative: float) -> None:
    """Keep uncertainty sticky for this runtime/session; only a rebuild can
    reconstruct missing bar inputs. Non-trading gaps are not synthetic bars."""
    prefix = "UNDERLYING" if underlying else "OPTION"
    previous = rt.underlying_forming if underlying else rt.forming
    history = rt.underlying_bars if underlying else rt.closed_bars
    last = rt.last_underlying_cumulative if underlying else rt.last_option_cumulative
    slot = _forming_ts(ts_ms)
    day = datetime.fromtimestamp(ts_ms/1000,IST).date()
    if previous is not None and slot > previous.ts_ms+300_000:
        rt.stream_blockers.add(prefix+"_BAR_GAP")
    elif previous is None and history:
        last_bar = history[-1]
        if (datetime.fromtimestamp(last_bar.ts_ms/1000,IST).date()==day
                and slot != last_bar.ts_ms+300_000):
            rt.stream_blockers.add(prefix+"_WARMUP_LIVE_GRID_GAP")
    recorded = sum(b.volume for b in history
                   if datetime.fromtimestamp(b.ts_ms/1000,IST).date()==day)
    if (last is not None and cumulative < last) or cumulative < recorded:
        rt.stream_blockers.add(prefix+"_CUMULATIVE_VOLUME_REGRESSION")
    if underlying:
        rt.last_underlying_cumulative = cumulative
    else:
        rt.last_option_cumulative = cumulative


def _roll_underlying(rt: RuntimeWatch, ts_ms: int,
                     ltp: float, cumulative: float) -> None:
    slot = _forming_ts(ts_ms)
    previous = rt.underlying_forming
    if previous is not None and slot > previous.ts_ms:
        rt.underlying_bars.append(previous)
        rt.underlying_bars = rt.underlying_bars[-500:]
        previous = None
    day = datetime.fromtimestamp(slot / 1000, IST).date()
    done = sum(
        b.volume for b in rt.underlying_bars
        if datetime.fromtimestamp(b.ts_ms / 1000, IST).date() == day
    )
    volume = max(0.0, cumulative - done) if cumulative > 0 else 0.0
    same = previous is not None and previous.ts_ms == slot
    rt.underlying_forming = Candle(
        slot,
        previous.open if same else ltp,
        max(previous.high if same else ltp, ltp),
        min(previous.low if same else ltp, ltp),
        ltp, volume, 0.0,
    )


def process_ticks(uid: str, ticks: list[dict]) -> list:
    """Feed full-mode ticks. Closed 5m bars arm E2; live option ticks fire E1."""
    watches = _runtime.get(uid, {})
    if not watches:
        return []
    fallback = int(datetime.now(IST).timestamp() * 1000)
    # Receipt time is diagnostic only: it must never invent an exchange bar.
    verified_ticks = []
    for tick in ticks or []:
        if not isinstance(tick,dict):
            continue
        stamp = _tick_ts_ms(tick, 0)
        local = datetime.fromtimestamp(stamp / 1000, IST) if stamp > 0 else None
        if local is None or not dtime(9, 15) <= local.time() < dtime(15, 30):
            diagnostics = _stats.setdefault(uid, {}).setdefault("tick_diagnostics", [])
            diagnostics.append({"token": tick.get("instrument_token"),
                                "source_timestamp_ms": stamp or None, "received_at_ms": fallback,
                                "reason": "timestamp_missing" if local is None else "outside_continuous_session"})
            del diagnostics[:-20]
            continue
        verified_ticks.append(tick)
    ticks = verified_ticks
    from app.core.quantities import exact_quantity
    tokens_at_stamp: dict[int,set[int]] = {}
    for tick in ticks:
        token = exact_quantity(tick.get("instrument_token"))
        if token:
            tokens_at_stamp.setdefault(_tick_ts_ms(tick,0),set()).add(token)
    signals = []
    changed_days: set[date] = set()

    # Preserve exchange event order; Python sort is stable for equal stamps.
    # Processing an entire underlying batch first leaks later spot into E1.
    for tick in sorted(ticks, key=lambda item: _tick_ts_ms(item, 0)):
        token = exact_quantity(tick.get("instrument_token"))
        ltp = observed_oi(tick.get("last_price"))
        raw_volume = tick.get("volume_traded") if "volume_traded" in tick else tick.get("volume")
        cumulative = observed_oi(raw_volume)
        if not token or ltp is None or ltp <= 0 or cumulative is None or not cumulative.is_integer():
            diagnostics = _stats.setdefault(uid, {}).setdefault("tick_diagnostics", [])
            diagnostics.append({"token":token,"received_at_ms":fallback,
                                "reason":"invalid_token_price_or_volume"})
            del diagnostics[:-20]
            if token:
                for candidate in watches.values():
                    if candidate.contract.underlying_token == token or watches.get(token) is candidate:
                        candidate.stream_blockers.add("INVALID_TICK_VOLUME_OR_PRICE")
                        candidate.engine.reset_day()
            continue
        ts_ms = _tick_ts_ms(tick, 0)
        tick_day = datetime.fromtimestamp(ts_ms / 1000, IST).date()
        for candidate in watches.values():
            if candidate.contract.underlying_token != token:
                continue
            if ts_ms < max(candidate.last_underlying_tick_ms, candidate.last_tick_ms):
                continue
            _ensure_runtime_day(candidate, tick_day)
            _stream_check(candidate,underlying=True,ts_ms=ts_ms,cumulative=cumulative)
            candidate.last_underlying_tick_ms = ts_ms
            candidate.spot = ltp
            _roll_underlying(candidate, ts_ms, ltp, cumulative)

        rt = watches.get(token)
        if rt is None:
            continue
        if ts_ms < max(rt.last_tick_ms, rt.last_underlying_tick_ms):
            continue
        rt.last_tick_ms = ts_ms
        slot = _forming_ts(ts_ms)
        measured = observed_oi(tick.get("oi"))
        # Keep the price/volume observation, but explicitly invalidate OI.
        # Never turn missing OI into zero or substitute an earlier measurement.
        oi = measured if measured is not None else float("nan")
        tick_day = datetime.fromtimestamp(ts_ms / 1000, IST).date()
        # Day transition must happen BEFORE closing/evaluating rt.forming.
        # Otherwise the first tick of a new session can close yesterday's bar
        # into yesterday's ARMED state and emit a stale E1.
        _ensure_runtime_day(rt, tick_day)
        previous = rt.forming
        _stream_check(rt,underlying=False,ts_ms=ts_ms,cumulative=cumulative)
        if measured is None:
            rt.stream_blockers.add("OPTION_OI_UNOBSERVED")
        # A same-timestamp underlying observation has no evidenced order
        # relative to E1. Keep the bar facts, but suppress this decision.
        spot_causal = (0 < rt.last_underlying_tick_ms < ts_ms
                       and rt.contract.underlying_token not in tokens_at_stamp.get(ts_ms,set()))

        # Close the previous 5m slot against the OI peak known THROUGH that
        # slot. The first tick of the new slot must not retroactively change the
        # prior bar's E2 decision.
        if previous is not None and slot > previous.ts_ms:
            # Do not persist a nonfinite OI candle into reusable history.
            if observed_oi(previous.oi) is not None:
                rt.closed_bars.append(previous)
                rt.closed_bars = rt.closed_bars[-500:]
            close_peak = rt.oi_peak_today
            if rt.stream_blockers or oi_drop(previous.oi, close_peak) is None:
                rt.engine.reset_day()
            else:
                rt.engine.on_bar_close(
                    rt.closed_bars, oi_now=previous.oi, oi_peak_value=close_peak,
                )
                closed_signal = (rt.engine.closed_bar_signal(
                    rt.closed_bars, rt.spot, list(rt.underlying_bars),
                    oi_peak_value=close_peak, entry_ltp=ltp,
                ) if spot_causal else None)
                if closed_signal is not None:
                    signals.append(closed_signal)
                _save_bar_input(uid, token, previous.ts_ms, previous.oi, close_peak)
                changed_days.add(datetime.fromtimestamp(previous.ts_ms / 1000, IST).date())
            previous = None

        if measured is not None:
            rt.oi_peak_today = max(rt.oi_peak_today, measured)

        day = tick_day
        closed_today = [
            b for b in rt.closed_bars
            if datetime.fromtimestamp(b.ts_ms / 1000, IST).date() == day
        ]
        done = sum(b.volume for b in closed_today)
        volume = max(0.0, cumulative - done) if cumulative > 0 else 0.0
        same = previous is not None and previous.ts_ms == slot
        forming = Candle(
            slot,
            previous.open if same else ltp,
            max(previous.high if same else ltp, ltp),
            min(previous.low if same else ltp, ltp),
            ltp, volume, oi,
        )
        rt.forming = forming
        underlying_bars = list(rt.underlying_bars)
        if rt.underlying_forming is not None:
            underlying_bars.append(rt.underlying_forming)
        signal = None if (measured is None or rt.stream_blockers or not spot_causal
                          or rt.engine.cfg.entry_trigger == "closed_5m") else rt.engine.breakout(
            rt.closed_bars, forming, ltp, rt.spot,
            underlying_bars, tick_ts_ms=ts_ms,
            oi_now=oi,
            oi_peak_value=rt.oi_peak_today,
        )
        if signal is not None:
            signals.append(signal)
    if changed_days:
        flush_bar_inputs(uid)
    return signals
