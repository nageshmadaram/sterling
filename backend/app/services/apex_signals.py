"""Live market-data scanner; never submits orders or creates paper runs."""
import asyncio
import logging
import os
import sqlite3
from time import monotonic, perf_counter_ns
from uuid import uuid4
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.engines.apex.live_signals import SignalEngine, MIN_LOT
from app.engines.apex.live_adaptive import LiveAdaptivePreview, configured_policy
from app.engines.apex.market_data import prepare
from app.engines.apex.research_tape import ResearchTape, configured_max_bytes
from app.core.state_paths import state_path
from app.engines.apex.research_view import scope_key
from app.engines.apex.universe import discover
from app.services import apex_signal_history
from app.services.apex_commit_barrier import SignalCommitBarrier
from app.services.auth import user_store
from app.services.exchanges.kite import accounts, ticker_manager as ticker
from app.services.kite_engine.market_hours import session_phase, is_trading_day, calendar_covers
from app.core.exchange_calendar import special_session
from app.services.exchanges.kite.errors import KiteError, KiteNetworkError, KiteTokenError, KitePermissionError

IST = ZoneInfo("Asia/Kolkata")
_states = {}
_controls = {}
_pauses = {}
_admission = {}
_log = logging.getLogger(__name__)
MAX_AUTO_ATTEMPTS = 3
NO_FRESH_FRAME_TIMEOUT = 90
AUTO_RETRY_SECONDS = 60
_RETRYABLE = {"MARKET_DATA_OR_DISCOVERY_UNAVAILABLE", "DISCOVERY_TIMEOUT", "NO_FRESH_REFERENCE_QUOTES", "CAPTURE_ENDED_OR_ACCOUNT_CHANGED", "NO_FRESH_MARKET_FRAMES", "NO_FRESH_OPTION_FRAMES", "NO_VALID_OPTION_BOOKS", "NO_VALID_STOCK_QUOTES"}


def _feed_stall_reason(now, last_fresh, last_option, last_valid_book=None, last_valid_stock=None):
    if now-last_fresh >= NO_FRESH_FRAME_TIMEOUT:
        return "NO_FRESH_MARKET_FRAMES"
    if now-last_option >= NO_FRESH_FRAME_TIMEOUT:
        return "NO_FRESH_OPTION_FRAMES"
    if last_valid_book is not None and now-last_valid_book >= NO_FRESH_FRAME_TIMEOUT:
        return "NO_VALID_OPTION_BOOKS"
    if last_valid_stock is not None and now-last_valid_stock >= NO_FRESH_FRAME_TIMEOUT:
        return "NO_VALID_STOCK_QUOTES"
    return None


def _now():
    return datetime.now(IST)


def _account(owner):
    return accounts.get_active(owner)


def _usable(acct):
    return _connection_reason(acct) is None


def _connection_reason(acct):
    if acct is None:
        return "NO_ACTIVE_ACCOUNT"
    if acct.is_paper or accounts.is_sim_account(acct):
        return "REAL_MARKET_DATA_REQUIRED"
    if getattr(acct,"has_credentials",True) is False:
        return "BROKER_CREDENTIALS_REQUIRED"
    if not acct.connected:
        return "BROKER_LOGIN_REQUIRED"
    if getattr(acct,"token_is_live",True) is False:
        return "BROKER_SESSION_EXPIRED_OR_UNKNOWN"
    return None


def _coverage_payload(state):
    engine = state.get("engine")
    tape = state.get("research_tape")
    diagnostics = dict(engine.diagnostics) if engine else {}
    if tape is not None:
        report = tape.report()
        for key in ("offered", "written", "dropped"):
            diagnostics["research_tape_" + key] = report[key]
        diagnostics["research_tape_finished"] = int(report["finished"])
        diagnostics["research_tape_failed"] = int(report["failure"] is not None)
    return {"phase":state["phase"],"reason":state.get("reason"),
            "frames":engine.frames if engine else 0,
            "rejected":engine.rejected if engine else 0,
            "stocks":len(engine.stocks) if engine else 0,
            "contracts":len(engine.contracts) if engine else 0,
            "attempt":True, "diagnostics":diagnostics,
            "research_tape":tape.report() if tape is not None else None}


async def _persist_run(owner,state):
    await asyncio.to_thread(apex_signal_history.save_coverage,
        scope_key(owner,state["account"]),state["date"],state["run_id"],
        int(_now().timestamp()*1000),_coverage_payload(state))


async def _record_admission(owner,acct,day,reason):
    # One small row per distinct account/day admission state, not every quote.
    scope=scope_key(owner,str(acct.id))
    key=(day,scope,reason)
    if _admission.get(owner)==key:
        return
    await asyncio.to_thread(apex_signal_history.save_coverage,scope,day,
        "admission-"+reason,int(_now().timestamp()*1000),
        {"phase":"BLOCKED","reason":reason,"frames":0,"rejected":0,
         "stocks":0,"contracts":0,"attempt":False})
    _admission[owner]=key


def status(owner):
    now = _now()
    market = session_phase(now, exchange="NFO")
    acct = _account(owner)
    account = str(acct.id) if acct else None
    state = _states.get(owner)
    scope = scope_key(owner, account) if acct and not acct.is_paper and not accounts.is_sim_account(acct) else None
    result = {"account_scope":scope,"session_date":now.date().isoformat(),
              "market_phase":market,"mode":"SIGNALS","live_execution":False,
              "phase":"READY","reason":None,"capture":None,"data":None,
              "adaptive_preview_enabled":os.environ.get("STERLING_APEX_ADAPTIVE_PREVIEW")=="1"}
    reason = _connection_reason(acct)
    result["connection_reason"] = reason
    result["session_expires_at_ms"] = getattr(acct,"token_expires_at",None)
    if reason:
        result.update(phase="BLOCKED", reason=reason)
        return result
    if state and not state["task"].done() and (state["account"] != account
            or state.get("login_stamp") != getattr(acct,"last_login_at_ms",None)):
        result.update(phase="BLOCKED",reason="ACCOUNT_TRANSITION")
        return result
    if (state and state["account"] == account and state["date"] == now.date()
            and state.get("login_stamp") == getattr(acct,"last_login_at_ms",None)):
        engine = state.get("engine")
        health = ticker.apex_capture_status(owner,account) if state.get("captured") else {}
        barrier = state.get("commit_barrier")
        publishable = barrier is None or barrier.publishable
        connected = bool(publishable and market=="continuous" and state["phase"]=="RUNNING" and health.get("connected")
                         and engine is not None and engine.epoch==health.get("epoch"))
        # A connected socket is not evidence of a synchronized scanner epoch.
        capture = {**health, "transport_connected": bool(health.get("connected")),
                   "connected": connected} if health else None
        result.update(phase=state["phase"],reason=state.get("reason"),capture=capture,
                      data=engine.snapshot(int(now.timestamp()*1000),connected) if engine and publishable else None,
                      reference_stocks=state.get("reference_stocks"),
                      fresh_reference_stocks=state.get("fresh_reference_stocks"),
                      eligible_stocks=state.get("eligible_stocks"),eligible_contracts=state.get("eligible_contracts"),
                      adaptive_preview_reason=state.get("adaptive_preview_reason"))
        if market!="continuous":
            result.update(phase="MARKET_CLOSED",reason=market)
        elif _pauses.get(owner)==(account,now.date()) and state["task"].done():
            result.update(phase="STOPPED",reason="PAUSED_FOR_SESSION")
        return result
    if market != "continuous":
        result.update(phase="MARKET_CLOSED",reason=market)
    elif _pauses.get(owner) == (account, now.date()):
        result.update(phase="STOPPED",reason="PAUSED_FOR_SESSION")
    return result


# Keep shared socket, account transitions and health endpoints responsive
# while processing large drained batches. This is a scheduling bound, not
# a claim that processing completes within a particular wall-clock limit.
SCAN_PROCESS_QUANTUM = 64
SCAN_PROCESS_BUDGET_NS = 10_000_000
# Disjoint latency buckets are additive across runs; do not sum maxima or
# percentiles when session coverage combines attempts.
_LATENCY_BUCKETS_US = (100, 500, 1000, 5000, 10000, 50000, 100000)


def _record_duration(diagnostics, prefix, elapsed_ns):
    elapsed_us = max(0, elapsed_ns // 1000)
    diagnostics[prefix + "_count"] += 1
    diagnostics[prefix + "_total_us"] += elapsed_us
    bucket = next((str(bound) for bound in _LATENCY_BUCKETS_US
                   if elapsed_us <= bound), "overflow")
    diagnostics[prefix + "_bucket_" + bucket] += 1


def _timed_persistence(state, kind, callback, *args):
    # With the opt-in barrier this callback stages only; flush timings are
    # recorded separately. Existing writer timings retain their meaning.
    if state.get("commit_barrier") is not None:
        kind = "stage_" + kind
    diagnostics = state["engine"].diagnostics
    started = perf_counter_ns()
    try:
        return callback(*args)
    except Exception:
        diagnostics["persistence_" + kind + "_errors"] += 1
        raise
    finally:
        _record_duration(diagnostics, "persistence_" + kind,
                         perf_counter_ns() - started)


async def _flush_signal_batch(state):
    barrier = state.get("commit_barrier")
    if barrier is None or not barrier.pending_count:
        return
    diagnostics = state["engine"].diagnostics
    started = perf_counter_ns()
    try:
        count = await barrier.flush()
        diagnostics["persistence_batch_operations"] += count
    except BaseException:
        diagnostics["persistence_batch_failed"] += 1
        raise
    finally:
        _record_duration(diagnostics, "persistence_batch_commit", perf_counter_ns()-started)


async def _consume_scan_batch(owner, state, frames, health):
    engine = state["engine"]
    tape = state.get("research_tape")
    account, day = state["account"], state["date"]
    if frames:
        engine.diagnostics["nonempty_processing_batches"] += 1
    offset = 0
    while offset < len(frames):
        if offset:
            engine.diagnostics["cooperative_processing_yields"] += 1
            await asyncio.sleep(0)
            # A yield permits account, session and stream changes. Never
            # continue using the previous capture's cached epoch or identity.
            if state["stop"].is_set():
                engine.diagnostics["abandoned_drained_frames"] += len(frames)-offset
                return False
            now = _now()
            if now.date() != day or session_phase(now, exchange="NFO") != "continuous":
                state.update(phase="MARKET_CLOSED",reason=None)
                engine.diagnostics["abandoned_drained_frames"] += len(frames)-offset
                return False
            current = _account(owner)
            if (not _usable(current) or str(current.id) != account
                    or getattr(current,"last_login_at_ms",None) != state.get("login_stamp")):
                state.update(phase="BLOCKED",reason="ACCOUNT_CHANGED")
                engine.diagnostics["abandoned_drained_frames"] += len(frames)-offset
                return False
            health = ticker.apex_capture_status(owner,account)
            if not health.get("started"):
                state.update(phase="BLOCKED",reason="CAPTURE_ENDED_OR_ACCOUNT_CHANGED")
                engine.diagnostics["abandoned_drained_frames"] += len(frames)-offset
                return False
            for key in ("dropped", "invalid"):
                value = health.get(key)
                if type(value) is int and value >= 0:
                    engine.diagnostics["capture_" + key] = value
            if tape is not None:
                tape.offer([{"kind":"sync", "connected":bool(health.get("connected")),
                             "epoch":health["epoch"]}])
            engine.sync_stream(bool(health.get("connected")), health["epoch"])
        recorded = [] if tape is not None else None
        started = perf_counter_ns()
        end = min(len(frames), offset + SCAN_PROCESS_QUANTUM)
        while offset < end:
            frame = frames[offset]
            now_ms = int(_now().timestamp()*1000)
            age = now_ms-frame.received_unix_ms
            if age > 1000:
                engine.diagnostics["processing_receipt_age_over_1s"] += 1
            if age > 5000:
                engine.diagnostics["processing_receipt_age_over_5s"] += 1
            if recorded is not None:
                recorded.append({"kind":"frame", "frame":frame, "now_ms":now_ms,
                                 "connected":bool(health.get("connected")),
                                 "epoch":health["epoch"]})
            engine.consume(frame,now_ms=now_ms,connected=bool(health.get("connected")),
                           epoch=health["epoch"])
            offset += 1
            barrier = state.get("commit_barrier")
            if barrier is not None and barrier.pending_count >= 32:
                break
            if perf_counter_ns() - started >= SCAN_PROCESS_BUDGET_NS:
                if offset < end:
                    engine.diagnostics["processing_time_budget_yields"] += 1
                break
        await _flush_signal_batch(state)
        if recorded is not None:
            tape.offer(recorded)
        _record_duration(engine.diagnostics, "processing_quantum",
                         perf_counter_ns() - started)
    return True


async def _scan(owner, state):
    account = state["account"]
    captured = False
    writer = preview_writer = None
    day = state["date"]
    try:
        await _persist_run(owner,state)
        acct = _account(owner)
        if not _usable(acct) or str(acct.id)!=account:
            state.update(phase="BLOCKED",reason="CONNECT_MARKET_DATA_ACCOUNT")
            return
        client = await accounts.acquire_client(acct)
        # Lot quantity remains execution/depth metadata, not a selection
        # preference. Preserve old stored settings for migration compatibility.
        min_lot = MIN_LOT
        # TimeoutError is an OSError subclass. Classify only preparation
        # timeouts here so storage/capture timeouts still fail closed.
        try:
            snap = await asyncio.wait_for(prepare(client,session_date=day,min_lot=min_lot,allow_partial=True),timeout=60)
        except asyncio.TimeoutError:
            state.update(phase="UNAVAILABLE",reason="DISCOVERY_TIMEOUT")
            return
        except ValueError as exc:
            if str(exc) == "no fresh stock reference quotes":
                state.update(phase="UNAVAILABLE",reason="NO_FRESH_REFERENCE_QUOTES")
                return
            if str(exc) == "no eligible listed stock options":
                state.update(phase="UNAVAILABLE",reason="NO_ELIGIBLE_STOCK_OPTIONS")
                return
            raise
        state["reference_stocks"] = snap["requested_reference_stocks"]
        state["fresh_reference_stocks"] = snap["reference_stocks"]
        try:
            universe = await asyncio.to_thread(discover,snap["nse_rows"],snap["nfo_rows"],snap["spots"],
                session_date=day,master_date=date.fromisoformat(snap["master_date"]),
                min_lot=min_lot,strikes_per_side=1,max_tokens=512,bounded_selection=True)
        except ValueError as exc:
            if str(exc) == "no eligible listed stock options":
                state.update(phase="UNAVAILABLE",reason="NO_ELIGIBLE_STOCK_OPTIONS")
                return
            raise
        scope = scope_key(owner, account)
        barrier = None
        if os.environ.get("STERLING_APEX_ATOMIC_BATCH") == "1":
            barrier = SignalCommitBarrier(apex_signal_history._path(), day)
            state["commit_barrier"] = barrier
        elif os.environ.get("STERLING_APEX_DURABLE_WRITER") == "1":
            writer = apex_signal_history.DurableSignalWriter(scope,day)
        if barrier is not None:
            emit = lambda row: barrier.record(scope,row)
            progress_write = lambda sid,row: barrier.progress(scope,sid,row)
        else:
            emit = writer.record if writer is not None else lambda row: apex_signal_history.record(scope,day,row)
            progress_write = (writer.record_progress if writer is not None else
                              lambda sid,row: apex_signal_history.record_progress(scope,day,sid,row))
        callbacks = {
            "on_signal":lambda row: _timed_persistence(state,"emission",emit,row),
            "on_progress":lambda sid,row: _timed_persistence(state,"progress",progress_write,sid,row),
        }
        try:
            preview_policy = configured_policy()
        except ValueError:
            preview_policy = None
            state["adaptive_preview_reason"] = "INVALID_PREVIEW_CONFIGURATION"
        if preview_policy is None:
            state["engine"] = SignalEngine(universe,day,min_lot=min_lot,**callbacks)
        else:
            preview_scope = _preview_scope(scope)
            if barrier is not None:
                preview_emit = lambda row: barrier.record(preview_scope,row)
                preview_progress = lambda sid,row: barrier.progress(preview_scope,sid,row)
            else:
                if writer is not None:
                    preview_writer = apex_signal_history.DurableSignalWriter(preview_scope,day)
                preview_emit = (preview_writer.record if preview_writer is not None else
                                lambda row: apex_signal_history.record(preview_scope,day,row))
                preview_progress = (preview_writer.record_progress if preview_writer is not None else
                                    lambda sid,row: apex_signal_history.record_progress(preview_scope,day,sid,row))
            state["engine"] = LiveAdaptivePreview(
                universe,day,policy=preview_policy,**callbacks,
                on_preview_signal=lambda row: _timed_persistence(state,"preview_emission",preview_emit,row),
                on_preview_progress=lambda sid,row: _timed_persistence(state,"preview_progress",preview_progress,sid,row))
        state["eligible_stocks"] = universe.eligible_stocks
        state["eligible_contracts"] = universe.eligible_contracts
        state["reference_stocks"] = snap["requested_reference_stocks"]
        state["fresh_reference_stocks"] = snap["reference_stocks"]
        current = _account(owner)
        if (not _usable(current) or str(current.id)!=account
                or getattr(current,"last_login_at_ms",None)!=state.get("login_stamp")):
            state.update(phase="BLOCKED",reason="ACCOUNT_CHANGED")
            return
        if state.get("automatic") and (not current.token_is_live or not _owner_active(owner)):
            state.update(phase="BLOCKED",reason="ACCOUNT_CHANGED")
            return
        if state["stop"].is_set() or _now().date()!=day or session_phase(_now(),exchange="NFO")!="continuous":
            state.update(phase="STOPPED",reason=None)
            return
        if ticker.apex_capture_status(owner,account).get("started"):
            state.update(phase="BLOCKED",reason="EXISTING_APEX_CAPTURE")
            return
        tokens = sorted(set(state["engine"].contracts)|state["engine"].stock_ids)
        try:
            await ticker.start_apex_capture(owner,account,tokens,forward_partial_ticks=True)
        except ValueError as exc:
            # These are explicit ticker lifecycle outcomes, not generic software faults.
            known = {"capture already started": ("BLOCKED", "EXISTING_APEX_CAPTURE"),
                     "active Kite account mismatch": ("BLOCKED", "ACCOUNT_CHANGED"),
                     "Kite account changed during capture start": ("BLOCKED", "ACCOUNT_CHANGED"),
                     "Kite feed unavailable": ("UNAVAILABLE", "MARKET_DATA_OR_DISCOVERY_UNAVAILABLE")}
            if str(exc) not in known:
                raise
            phase, reason = known[str(exc)]
            state.update(phase=phase,reason=reason)
            return
        captured = state["captured"] = True
        state.update(phase="RUNNING",reason=None)
        # Explicit opt-in only: finite per-run quota and free-space reserve.
        # Recorder failures never alter signal eligibility or submit orders.
        if os.environ.get("STERLING_APEX_RESEARCH_TAPE") == "1":
            try:
                path = state_path("data/apex-research") / scope / (state["run_id"] + ".jsonl.gz")
                state["research_tape"] = ResearchTape(path, universe, day, min_lot,
                                                     max_bytes=configured_max_bytes())
            except (OSError, ValueError, RuntimeError):
                state["engine"].diagnostics["research_tape_start_failed"] += 1
        await _persist_run(owner,state)
        last_checkpoint=last_fresh=last_option=last_valid_book=last_valid_stock=monotonic()
        while not state["stop"].is_set():
            now = _now()
            if now.date()!=day or session_phase(now,exchange="NFO")!="continuous":
                state.update(phase="MARKET_CLOSED",reason=None)
                break
            current = _account(owner)
            if (not _usable(current) or str(current.id)!=account
                    or getattr(current,"last_login_at_ms",None)!=state.get("login_stamp")):
                state.update(phase="BLOCKED",reason="ACCOUNT_CHANGED")
                break
            health = ticker.apex_capture_status(owner,account)
            if not health.get("started"):
                state.update(phase="BLOCKED",reason="CAPTURE_ENDED_OR_ACCOUNT_CHANGED")
                break
            engine = state["engine"]
            tape = state.get("research_tape")
            if tape is not None:
                tape.offer([{"kind":"sync", "connected":bool(health.get("connected")),
                             "epoch":health["epoch"]}])
            engine.sync_stream(bool(health.get("connected")), health["epoch"])
            for key in ("dropped", "invalid"):
                value = health.get(key)
                if type(value) is int and value >= 0:
                    engine.diagnostics["capture_" + key] = value
            try:
                frames = ticker.drain_apex_capture(owner,account)
            except ValueError as exc:
                if str(exc) != "capture account mismatch or inactive capture":
                    raise
                state.update(phase="BLOCKED",reason="CAPTURE_ENDED_OR_ACCOUNT_CHANGED")
                break
            before_frames=engine.frames
            before_options=engine.diagnostics['option_frame']
            before_valid_books=engine.diagnostics['valid_depth']
            before_valid_stocks=engine.diagnostics['valid_stock_frame']
            if not await _consume_scan_batch(owner,state,frames,health):
                break
            clock_ms = int(_now().timestamp()*1000)
            if tape is not None:
                tape.offer([{"kind":"clock", "now_ms":clock_ms}])
            engine.advance_clock(clock_ms)
            await _flush_signal_batch(state)
            if engine.frames>before_frames:
                last_fresh=monotonic()
            if engine.diagnostics['option_frame']>before_options:
                last_option=monotonic()
            if engine.diagnostics['valid_depth']>before_valid_books:
                last_valid_book=monotonic()
            if engine.diagnostics["valid_stock_frame"]>before_valid_stocks:
                last_valid_stock=monotonic()
            stall_reason=_feed_stall_reason(monotonic(),last_fresh,last_option,last_valid_book,last_valid_stock)
            if stall_reason:
                state.update(phase="UNAVAILABLE",reason=stall_reason)
                break
            if monotonic()-last_checkpoint>=30:
                await _persist_run(owner,state)
                last_checkpoint=monotonic()
            # Yield immediately after useful work; avoid an unconditional
            # 100 ms backlog delay. Idle polling remains bounded.
            await asyncio.sleep(0 if frames else .1)
        if state["phase"]=="RUNNING":
            state.update(phase="STOPPED",reason=None)
    except asyncio.CancelledError:
        state.update(phase="STOPPED",reason=None)
        raise
    except KiteTokenError:
        state.update(phase="BLOCKED",reason="BROKER_SESSION_REJECTED")
    except KitePermissionError:
        state.update(phase="BLOCKED",reason="BROKER_MARKET_DATA_PERMISSION_REQUIRED")
    except KiteNetworkError:
        state.update(phase="UNAVAILABLE",reason="MARKET_DATA_OR_DISCOVERY_UNAVAILABLE")
    except KiteError as exc:
        if exc.status_code == 429 or (type(exc.status_code) is int and 500 <= exc.status_code < 600):
            state.update(phase="UNAVAILABLE",reason="MARKET_DATA_OR_DISCOVERY_UNAVAILABLE")
        else:
            state.update(phase="BLOCKED",reason="BROKER_MARKET_DATA_REQUEST_REJECTED")
    except (sqlite3.Error, OSError):
        state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
    except Exception:
        # Do not silently retry unknown implementation faults as transient I/O.
        state.update(phase="UNAVAILABLE",reason="SCANNER_INTERNAL_ERROR")
        _log.error("Apex scanner stopped on an unexpected internal error")
    finally:
        tape = state.get("research_tape")
        barrier = state.get("commit_barrier")
        if barrier is not None and not barrier.publishable:
            # A partially processed group is not safe to finalize. Existing
            # committed observing rows remain unresolved; never invent exits.
            barrier.abort()
            state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
        elif state.get("engine"):
            try:
                reason = "SESSION_ENDED" if state["phase"] == "MARKET_CLOSED" else "SCANNER_STOPPED"
                state["engine"].reset(reason=reason)
                await _flush_signal_batch(state)
                if tape is not None:
                    tape.offer([{"kind":"reset", "reason":reason}])
            except (sqlite3.Error, OSError):
                state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
                _log.warning("Apex outcome persistence failed during shutdown")
            except Exception:
                # Cleanup must still run even when an invariant fails in reset.
                state.update(phase="UNAVAILABLE",reason="SCANNER_INTERNAL_ERROR")
                _log.error("Apex outcome finalization failed during shutdown")
        if barrier is not None and not barrier.publishable:
            barrier.abort()
            state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
        for connection in (preview_writer,writer):
            if connection is not None:
                try:
                    connection.close()
                except (sqlite3.Error,OSError):
                    state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
                    _log.warning("Apex durable writer close failed")
        if captured:
            try:
                await ticker.stop_apex_capture(owner,account)
            except Exception:
                state.update(phase="UNAVAILABLE",reason="CAPTURE_CLEANUP_REQUIRED")
        if tape is not None:
            if state.get("reason") in {"SCANNER_INTERNAL_ERROR", "SIGNAL_STORAGE_OR_IO_UNAVAILABLE"}:
                tape.abort("SCANNER_FAILED")
            await asyncio.to_thread(tape.close)
        state["captured"] = False
        state["finished_at"] = monotonic()
        try:
            await _persist_run(owner,state)
        except (sqlite3.Error,OSError):
            state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
            _log.warning("Apex scanner coverage persistence failed")


def _history_scope(owner):
    # History is read-only and needs a current Sterling identity and owned
    # real account, not a connected Kite token or a running live scanner.
    acct = _account(owner) if owner else None
    return scope_key(owner, str(acct.id)) if acct and not acct.is_paper and not accounts.is_sim_account(acct) else None


def _preview_scope(scope):
    return scope_key("APEX_ADAPTIVE_PREVIEW_V1",scope)


def adaptive_history(owner, session_date=None, limit=100, offset=0):
    day = session_date or _now().date()
    scope = _history_scope(owner)
    result = {"account_scope":scope,"session_date":day.isoformat(),
              "state":"RECORDED" if scope else "ACCOUNT_REQUIRED",
              "policy":"APEX_C5_PREVIEW_V1","execution":"NOT_MODELED",
              "signals":[],"total":0}
    if scope:
        result["signals"],result["total"] = apex_signal_history.read(
            _preview_scope(scope),day,limit,offset)
    return result


def _previous_history_days(today):
    """Only verified NFO sessions; never invent sessions in unknown years."""
    previous = []
    for offset in range(1, 32):
        day = today - timedelta(days=offset)
        if not calendar_covers(day):
            break
        if is_trading_day(day, exchange="NFO") or special_session(day) is not None:
            previous.append(day)
            if len(previous) == 5:
                break
    return previous


def history_sessions(owner):
    """Today plus five preceding verified NFO trading dates, newest first."""
    today = _now().date()
    scope = _history_scope(owner)
    previous = _previous_history_days(today)
    response = {"account_scope":scope, "session_date":today.isoformat(),
                "calendar_state":"VERIFIED" if len(previous)==5 else "INCOMPLETE",
                "state":"RECORDED" if scope else "ACCOUNT_REQUIRED",
                "sessions":[]}
    if scope:
        response["sessions"] = apex_signal_history.session_summaries(scope, [today, *previous])
    return response


def recent_history(owner, limit=100, offset=0):
    today = _now().date()
    scope = _history_scope(owner)
    previous = _previous_history_days(today)
    result = {"account_scope":scope, "session_date":today.isoformat(),
              "range":"PREVIOUS_FIVE", "session_dates":[day.isoformat() for day in previous],
              "calendar_state":"VERIFIED" if len(previous)==5 else "INCOMPLETE",
              "state":"RECORDED" if scope else "ACCOUNT_REQUIRED",
              "signals":[], "total":0}
    if scope:
        result["signals"], result["total"] = apex_signal_history.read_sessions(scope, previous, limit, offset)
    return result


def history(owner, session_date=None, limit=100, offset=0):
    day = session_date or _now().date()
    scope = _history_scope(owner)
    if not scope:
        return {"account_scope":None,"session_date":day.isoformat(),"state":"ACCOUNT_REQUIRED","signals":[],"total":0}
    rows, total = apex_signal_history.read(scope,day,limit,offset)
    coverage = apex_signal_history.coverage(scope,day)
    return {"account_scope":scope,"session_date":day.isoformat(),"state":"RECORDED","signals":rows,"total":total,
            "coverage":coverage,"coverage_state":coverage["state"] if coverage else "UNKNOWN",
            "historical_replay":"NOT_AVAILABLE_WITHOUT_VERIFIED_QUOTE_FRAMES"}


def _owner_active(owner):
    user = user_store.get_by_id(owner)
    return bool(user and user.is_active and user.archived_at_ms is None
                and user_store.session_is_current(owner, user.token_version, require_mfa=False))


def _settings_scope(owner):
    acct = _account(owner) if owner else None
    if not acct or acct.is_paper or accounts.is_sim_account(acct):
        return None
    return scope_key(owner,str(acct.id))


def settings(owner):
    scope = _settings_scope(owner)
    if not scope:
        return {"account_scope":None,"preferences":None,"effective":None}
    prefs = apex_signal_history.read_preferences(scope)
    return {"account_scope":scope,"preferences":prefs,"effective":{"enabled":False,"minimum":MIN_LOT}}


async def update_settings(owner, expected_scope, enabled, minimum):
    async with _controls.setdefault(owner, asyncio.Lock()):
        scope = _settings_scope(owner)
        if not scope or expected_scope != scope:
            raise ValueError("Apex account changed")
        prefs = await asyncio.to_thread(apex_signal_history.write_preferences,scope,enabled,minimum)
        # Never apply settings to a different account or unpause a stopped scanner.
        if _settings_scope(owner) != scope:
            raise ValueError("Apex account changed")
        # Legacy clients may save preferences, but the scanner always uses
        # the unrestricted universe. Do not restart a run for a no-op setting.
        return {"account_scope":scope,"preferences":prefs,"effective":{"enabled":False,"minimum":MIN_LOT}}


async def start(owner, *, automatic=False):
    async with _controls.setdefault(owner, asyncio.Lock()):
        return await _start_locked(owner,automatic=automatic)


async def _start_locked(owner, *, automatic=False, expected_scope=None):
    now = _now()
    acct = _account(owner)
    if expected_scope is not None and (not acct or scope_key(owner,str(acct.id)) != expected_scope):
        return status(owner)
    if _connection_reason(acct) or session_phase(now,exchange="NFO")!="continuous":
        return status(owner)
    if automatic and (not acct.token_is_live or not _owner_active(owner)):
        return status(owner)
    state = _states.get(owner)
    if state and not state["task"].done():
        return status(owner)
    account = str(acct.id)
    scope = scope_key(owner, account)
    day = now.date()
    preferences = await asyncio.to_thread(apex_signal_history.read_preferences, scope)
    paused = await asyncio.to_thread(apex_signal_history.is_paused, scope, day)
    if automatic and paused:
        _pauses[owner] = (account, day)
        return status(owner)
    if paused:
        await asyncio.to_thread(apex_signal_history.set_paused, scope, day, False)
    _pauses.pop(owner, None)
    # Revalidate after awaiting storage; account switches cannot start a stale scan.
    current = _account(owner)
    if (not _usable(current) or str(current.id)!=account or _now().date()!=day
            or session_phase(_now(),exchange="NFO")!="continuous"):
        return status(owner)
    if _connection_reason(current):
        return status(owner)
    if automatic and (not current.token_is_live or not _owner_active(owner)):
        return status(owner)
    same_attempt = bool(state and state["account"]==account and state["date"]==day
                        and state.get("login_stamp")==getattr(current,"last_login_at_ms",None))
    attempts = state.get("auto_attempts",0) if same_attempt else 0
    state = {"account":account,"date":day,"phase":"STARTING","reason":None,
             "stop":asyncio.Event(),"captured":False,"automatic":automatic,
             "auto_attempts":attempts+int(automatic),"run_id":uuid4().hex,
             "login_stamp":getattr(current,"last_login_at_ms",None),"preferences":preferences}
    _states[owner] = state
    state["task"] = asyncio.create_task(_scan(owner,state))
    return status(owner)


async def stop(owner):
    async with _controls.setdefault(owner, asyncio.Lock()):
        state = _states.get(owner)
        acct = _account(owner)
        if acct and not acct.is_paper and not accounts.is_sim_account(acct):
            day = _now().date()
            account = str(acct.id)
            # Signal stop is applied even if persistence fails. A failed pause
            # is surfaced to the caller rather than claiming durable success.
            if state and account==state["account"] and not state["task"].done():
                state["stop"].set()
            _pauses[owner] = (account, day)
            await asyncio.to_thread(apex_signal_history.set_paused, scope_key(owner,account), day, True)
            if state and account==state["account"] and not state["task"].done():
                await asyncio.shield(state["task"])
        return status(owner)


async def supervise_once(max_starting=2):
    """Start quote-only scanners independently of any browser session.

    Bounded quote-only recovery for transient discovery/capture failures;
    never retries storage faults, manual stops, or existing-capture conflicts.
    """
    now = _now()
    if session_phase(now, exchange="NFO") != "continuous":
        return
    day = now.date()
    eligible = {}
    for acct in accounts.live_accounts():
        owner = acct.user_id
        if not acct.is_active or not _owner_active(owner):
            continue
        current = _account(owner)
        if current is None or str(current.id)!=str(acct.id):
            continue
        reason = _connection_reason(current)
        if reason:
            try:
                await _record_admission(owner,current,day,reason)
            except (sqlite3.Error,OSError):
                _log.warning("Apex blocked-session coverage unavailable")
            continue
        eligible[owner] = current

    # Terminate revoked/superseded automatic captures; never create another
    # capture while the previous account's task is still finalizing.
    for owner, state in list(_states.items()):
        if state["task"].done():
            continue
        acct = eligible.get(owner)
        if (acct is None or str(acct.id)!=state["account"]
                or state.get("login_stamp")!=getattr(acct,"last_login_at_ms",None)):
            state["stop"].set()

    starting = sum(s["phase"]=="STARTING" and not s["task"].done()
                   for s in _states.values())
    for owner, acct in eligible.items():
        if starting >= max_starting:
            break
        state = _states.get(owner)
        account = str(acct.id)
        if state and not state["task"].done():
            continue
        if (state and state["date"]==day and state["account"]==account
                and state.get("login_stamp")==getattr(acct,"last_login_at_ms",None)):
            retryable = (state.get("automatic") and state.get("reason") in _RETRYABLE
                         and state.get("auto_attempts",0)<MAX_AUTO_ATTEMPTS
                         and monotonic()-state.get("finished_at",float("inf"))>=AUTO_RETRY_SECONDS)
            if not retryable:
                continue
        if _pauses.get(owner)==(account,day):
            continue
        try:
            result = await start(owner,automatic=True)
            if result["phase"]=="STARTING":
                starting += 1
        except (sqlite3.Error,OSError,ValueError):
            _log.warning("Apex automatic scanner admission unavailable")


async def supervise(interval=15):
    try:
        while True:
            try:
                await supervise_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                _log.exception("Apex scanner supervision failed")
            await asyncio.sleep(interval)
    finally:
        tasks = []
        for state in list(_states.values()):
            task = state["task"]
            if not task.done():
                state["stop"].set()
                tasks.append(task)
        if tasks:
            done,pending = await asyncio.wait(tasks,timeout=65)
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
