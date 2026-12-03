"""Explicit opt-in, server-configured Sterling Apex paper worker.

No live order calls. A trusted operator provisions the account-specific,
date-effective instrument universe and experiment parameters on the machine.
"""
import asyncio
import json
import os
from dataclasses import asdict
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from app.engines.apex.configuration import settings_and_risk as _settings_and_risk
from app.engines.apex.research_view import scope_key, blocked, read_validation
from app.engines.apex.journal import Journal, ReadOnlyJournal, CAPTURE_BOUNDARY_PROTOCOL
from app.engines.apex.risk import Risk
from app.engines.apex.runtime import Runtime
from app.engines.apex.paper_model_loader import load_gate
from app.engines.apex.validation_workflow import parse_plan
from app.engines.apex.capture_window import parse_window
from app.engines.apex.scanner import Contract
from app.engines.apex.universe import discover
from app.engines.apex.market_data import prepare
from app.engines.apex.provisioning import journal_state, read_declaration, same_file
from app.services.exchanges.kite import ticker_manager as ticker
from app.services.kite_engine.market_hours import session_phase

IST = ZoneInfo("Asia/Kolkata")
_workers = {}
_locks = {}
_validations = {}


def has_active_worker(owner):
    """Only the authenticated owner's own active lifecycle is considered."""
    state = _workers.get(owner)
    lock = _locks.get(owner)
    return bool((state and not state["task"].done()) or (lock and lock.locked()))


def _apex_env(suffix):
    """Prefer the Apex name; reject conflicting legacy configuration."""
    canonical = os.getenv(f"STERLING_APEX_{suffix}")
    legacy = os.getenv(f"STERLING_POINTGUARD_{suffix}")
    if canonical is not None and legacy is not None and canonical != legacy:
        raise ValueError(f"Conflicting Apex {suffix} configuration")
    return canonical if canonical is not None else legacy


def _configured():
    try:
        return bool(_apex_env("CONFIG") and _apex_env("DB"))
    except ValueError:
        return False


def _provisioning():
    """Report only redacted path readiness, never file contents or identities."""
    result = {}
    for suffix in ("CONFIG", "DB", "VALIDATION"):
        try:
            value = _apex_env(suffix)
            if not value:
                state = "NOT_CONFIGURED"
            else:
                path = Path(value)
                if path.is_file():
                    state = "PRESENT" if os.access(path, os.R_OK) else "UNREADABLE"
                elif path.exists():
                    state = "NOT_A_FILE"
                elif suffix == "DB":
                    # A new journal is created only by explicit paper start.
                    state = "NOT_CREATED"
                else:
                    state = "FILE_MISSING"
        except ValueError:
            state = "CONFLICT_OR_INVALID_PATH"
        except OSError:
            state = "UNAVAILABLE"
        result[suffix.lower()] = state
    return result


def _read_config(owner):
    path = _apex_env("CONFIG")
    if not path:
        raise ValueError("Apex server configuration is not provisioned")
    cfg = read_declaration(path)
    if not isinstance(cfg, dict) or cfg.get("owner") != owner:
        raise ValueError("Apex configuration belongs to another owner")
    return cfg



def _load(owner, cfg, live_snapshot=None):
    session_date = date.fromisoformat(cfg["settings"]["session_date"])
    if session_date != datetime.now(IST).date():
        raise ValueError("instrument universe is not current for this session")
    settings, risk = _settings_and_risk(cfg, session_date)
    # Bind the complete declaration before collecting any research evidence.
    raw_plan = cfg.get("research_validation_plan")
    if raw_plan is not None:
        plan = parse_plan(raw_plan)
        if plan.capture_window is None or session_date not in plan.sessions:
            raise ValueError("session absent from frozen research window plan")
        if cfg.get("research_validation_digest",plan.digest) != plan.digest:
            raise ValueError("frozen plan digest mismatch")
        if "research_probability" in cfg:
            raise ValueError("source plan and forward model cannot share a run")
        cfg["research_validation_digest"] = plan.digest
        cfg["research_capture_window"] = asdict(plan.capture_window)
    elif cfg.get("research_validation_digest") is not None or "research_capture_window" in cfg:
        raise ValueError("full frozen validation plan required")
    if cfg.get("research_probability") is not None:
        plan = parse_plan(cfg["research_probability"]["plan"])
        if plan.capture_window is None:
            raise ValueError("forward model requires frozen capture window")
        cfg["research_capture_window"] = asdict(plan.capture_window)
    contracts = {}
    if "discovery" in cfg:
        d = cfg["discovery"]
        # Server-provisioned snapshot, never supplied through a client API.
        # A live master/spot snapshot producer is separate from this loader.
        if live_snapshot is not None:
            snapshot = live_snapshot
        else:
            with open(d["snapshot_path"],encoding="utf-8") as f:
                snapshot = json.load(f)
        master_date = date.fromisoformat(snapshot["master_date"])
        spot_time = datetime.fromisoformat(snapshot["spot_observed_at"])
        now = datetime.now(IST)
        if spot_time.tzinfo is None or not 0 <= (now-spot_time).total_seconds() <= 60:
            raise ValueError("reference spot snapshot is stale or future")
        universe = discover(snapshot["nse_rows"],snapshot["nfo_rows"],snapshot["spots"],
            session_date=session_date,master_date=master_date,
            min_lot=settings.min_lot,max_dte=d.get("max_dte",35),
            strikes_per_side=d.get("strikes_per_side",2),max_tokens=d.get("max_tokens",512))
        contracts = {x.token:x for x in universe.contracts}
        cfg["stock_tokens"] = universe.stock_tokens
        # Persist the exact selection and coverage, not just the source path.
        cfg["contracts"] = [{**asdict(x),"expiry":x.expiry.isoformat(),
                             "strike":str(x.strike),"tick":str(x.tick)}
                            for x in universe.contracts]
        cfg["discovery_evidence"] = {
            "master_date":master_date.isoformat(),"spot_observed_at":spot_time.isoformat(),
            "eligible_contracts":universe.eligible_contracts,
            "eligible_stocks":universe.eligible_stocks,
            "selected_contracts":len(contracts),"selected_stocks":len(universe.stock_tokens)}
    else:
        for row in cfg["contracts"]:
            row = dict(row)
            row["expiry"] = date.fromisoformat(row["expiry"])
            for k in ("strike","tick"):
                row[k] = Decimal(str(row[k]))
            contract = Contract(**row)
            if contract.token in contracts:
                raise ValueError("duplicate contract token")
            contracts[contract.token] = contract
    window = parse_window(cfg.get("research_capture_window"))
    if window is not None:
        extra_exit = plan.stress.additional_exit_delay_ms
        # Forward settings already incorporate candidate latency. Use the
        # remaining stress increment rather than counting it twice.
        if cfg.get("research_probability") is not None:
            extra_exit -= plan.candidate.additional_exit_delay_ms
        window.validate_tail(settings.session_date,horizon_ms=settings.horizon_ms,
            exit_delay_ms=settings.exit_delay_ms+extra_exit,max_gap_ms=settings.max_gap_ms)
        window.check_start(settings.session_date,datetime.now(IST))
    path = _apex_env("DB")
    if not path:
        raise ValueError("Apex journal path is not provisioned")
    journal = Journal(path)
    cfg["capture_boundary_protocol"] = CAPTURE_BOUNDARY_PROTOCOL
    cfg["continuation_evidence_protocol"] = 1
    cfg["admission_episode_protocol"] = 1
    cfg["capital_carry_protocol"] = 1
    model = load_gate(journal,owner,str(cfg["account"]),cfg,settings,risk)
    rt = Runtime(contracts,cfg["stock_tokens"],settings,risk,probability_gate=model,capture_window=window)
    return cfg,rt,journal


def _capture_start_allowed(now, window=None):
    """A start must leave an actual admitted observation interval."""
    if session_phase(now, exchange="NFO") != "continuous":
        return False
    end = window.times()[1] if window else time(15,15)
    return now.time() < end


def _active_account(owner):
    from app.services.exchanges.kite import accounts
    return accounts.get_active(owner)


def _active_account_id(owner):
    account = _active_account(owner)
    return str(account.id) if account is not None else None


async def _create_run_cancellation_safe(journal, owner, account, cfg):
    """Keep the startup fence while a non-cancellable SQLite write settles."""
    creation = asyncio.create_task(asyncio.to_thread(journal.create_run,owner,account,cfg))
    try:
        return await asyncio.shield(creation)
    except asyncio.CancelledError:
        # Cancelling the HTTP coroutine does not cancel the thread. If it
        # committed, mark the abandoned startup failed before releasing the lock.
        try:
            run = await asyncio.shield(creation)
            await asyncio.to_thread(journal.close,run,owner,account,"FAILED")
        except Exception:
            pass  # A durable OPEN run remains fenced by recovery.
        raise


async def start(owner, *, expected_scope=None):
    async with _locks.setdefault(owner,asyncio.Lock()):
        pending = _validations.get(owner)
        if pending is not None and not pending.done():
            raise ValueError("Apex validation is still running")
        if owner in _workers and not _workers[owner]["task"].done():
            raise ValueError("Apex already running")
        cfg = await asyncio.to_thread(_read_config,owner)
        account = str(cfg["account"])
        if expected_scope is not None and scope_key(owner, account) != expected_scope:
            raise ValueError("Apex paper account changed")
        current = _active_account(owner)
        if (current is None or str(current.id) != account or
                not current.connected or current.is_paper):
            raise ValueError("Apex active account is not ready")
        # Even a static universe consumes live quote capture and a daily journal
        # slot. Refuse closed/unknown sessions before preparing or creating it.
        if not _capture_start_allowed(datetime.now(IST)):
            raise ValueError("Apex live discovery requires continuous market session")
        if expected_scope is not None:
            from app.services import apex_signals, apex_signal_history
            scan = apex_signals.status(owner)
            paused = await asyncio.to_thread(apex_signal_history.is_paused,
                expected_scope, datetime.now(IST).date())
            if (not paused or scan["account_scope"] != expected_scope
                    or scan["phase"] != "STOPPED" or scan["reason"] != "PAUSED_FOR_SESSION"
                    or ticker.apex_capture_status(owner, account).get("started")):
                raise ValueError("Pause the quote-only scanner before paper start")
        snapshot = None
        discovery = cfg.get("discovery",{})
        today = datetime.now(IST).date()
        effective_date = today if discovery.get("source") == "kite" else date.fromisoformat(cfg["settings"]["session_date"])
        if effective_date != today:
            raise ValueError("instrument universe is not current for this session")
        _settings_and_risk(cfg, effective_date)
        journal_path = _apex_env("DB")
        if not journal_path or await asyncio.to_thread(journal_state, journal_path) not in {"PRESENT", "NOT_CREATED"}:
            raise ValueError("Apex journal path is not safe or ready")
        for suffix in ("CONFIG", "VALIDATION"):
            declaration = _apex_env(suffix)
            if declaration and same_file(journal_path, declaration):
                raise ValueError("Apex journal path is not safe or ready")
        if discovery.get("source") == "kite":
            from app.services.exchanges.kite import accounts
            acct = accounts.get_active(owner)
            if (not acct or str(acct.id) != account or not acct.connected or acct.is_paper):
                raise ValueError("Apex active account is not ready")
            client = await accounts.acquire_client(acct)
            today = datetime.now(IST).date()
            cfg["settings"]["session_date"] = today.isoformat()
            snapshot = await prepare(client,session_date=today,
                min_lot=cfg["settings"].get("min_lot",1000),
                stocks=discovery.get("stocks"),max_age_s=discovery.get("max_age_s",30),
                max_dte=discovery.get("max_dte",35))
            current = accounts.get_active(owner)
            if not current or str(current.id) != account or not current.connected or current.is_paper:
                raise ValueError("Apex account changed during preparation")
        cfg,rt,journal = await asyncio.to_thread(_load,owner,cfg,snapshot)
        interrupted = await asyncio.to_thread(journal.recover_interrupted,owner,account)
        if interrupted:
            raise ValueError("Interrupted Apex run requires operator reconciliation before restart")
        # create_run atomically enforces all prior-run fences and any explicit
        # paper-only abandonment authorization. Do not duplicate its rules here.
        if _active_account_id(owner) != account:
            raise ValueError("Apex active account changed before run creation")
        window = parse_window(cfg.get("research_capture_window"))
        if window is not None:
            window.check_start(rt.s.session_date,datetime.now(IST))
        # Broker discovery and journal inspection may cross the closing boundary.
        if not _capture_start_allowed(datetime.now(IST), window):
            raise ValueError("Apex live discovery requires continuous market session")
        run = await _create_run_cancellation_safe(journal,owner,account,cfg)
        tokens = sorted(set(rt.contracts)|set(rt.stocks.values()))
        try:
            evidence = await asyncio.to_thread(journal.session_capital,run,owner,account)
            rt.risk = Risk(Decimal(evidence["opening_inr"]),Decimal(evidence["daily_loss_limit_inr"]),
                           rt.risk.max_trades,rt.risk.max_positions)
            rt.session_capital_evidence = evidence
            current = _active_account(owner)
            if current is None or str(current.id) != account or not current.connected or current.is_paper:
                raise ValueError("Apex active account changed before capture start")
            if not _capture_start_allowed(datetime.now(IST), window):
                raise ValueError("Apex live discovery requires continuous market session")
            await ticker.start_apex_capture(owner,account,tokens)
            if not _capture_start_allowed(datetime.now(IST), window):
                await ticker.stop_apex_capture(owner,account)
                raise ValueError("Apex live discovery requires continuous market session")
        except BaseException:
            await asyncio.to_thread(journal.close,run,owner,account,"FAILED")
            raise
        state = {"run":run,"account":account,"runtime":rt,"journal":journal,
                 "stop":asyncio.Event(),"phase":"RUNNING","error":None,
                 "window":window}
        _workers[owner] = state
        state["task"] = asyncio.create_task(_run(owner,state))
        return status(owner)


async def _run(owner,state):
    rt,j,run,account = (state[k] for k in ("runtime","journal","run","account"))
    terminal = "CLOSED"
    counter = 0
    last_disconnect_boundary = None
    window = state.get("window")
    start_time,end_time = window.times() if window else (time(9,20),time(15,15))
    async def record(events):
        nonlocal counter
        for event in events:
            counter += 1
            await asyncio.to_thread(j.event,run,owner,account,str(counter),event)
    try:
        while not state["stop"].is_set():
            health = ticker.apex_capture_status(owner,account)
            if not health.get("started"):
                raise RuntimeError("capture ended or account changed")
            now = datetime.now(IST)
            if now.date() != rt.s.session_date:
                break
            frames = ticker.drain_apex_capture(owner,account)
            if frames:
                admission = {}
                for f in frames:
                    observed = datetime.fromtimestamp(f.received_unix_ms/1000,IST)
                    # Leave a conservative 15-minute buffer before the usual close;
                    # no special sessions, no entry on backlog or disconnected data.
                    admissible = (health.get("connected") and f.snapshot.epoch == health["epoch"]
                        and observed.date() == rt.s.session_date
                        and session_phase(observed,exchange="NFO") == "continuous"
                        and start_time <= observed.time() < end_time
                        and 0 <= (now-observed).total_seconds()*1000 <= rt.s.max_age_ms)
                    admission[f.sequence] = bool(admissible)
                await asyncio.to_thread(j.append,run,owner,account,frames,admission=admission)
                events = []
                for f in frames:
                    events.extend(rt.consume(f,admit_entries=admission[f.sequence]))
                await record(events)
            if not health.get("connected"):
                boundary = rt.last_seq or 0
                if last_disconnect_boundary != boundary:
                    await asyncio.to_thread(j.record_boundary,run,owner,account,boundary,"feed_disconnected")
                    last_disconnect_boundary = boundary
                await record(rt.interrupt("feed_disconnected"))
            else:
                last_disconnect_boundary = None
            if now.time() >= end_time:
                break
            await asyncio.sleep(.1)
    except asyncio.CancelledError:
        terminal = "INTERRUPTED"
        raise
    except Exception as e:
        terminal = "FAILED"
        state["error"] = type(e).__name__
    finally:
        try:
            await ticker.stop_apex_capture(owner,account)
        except Exception:
            terminal = "FAILED"
            state["error"] = "capture_cleanup_failed"
        try:
            if terminal == "CLOSED":
                await asyncio.to_thread(j.record_boundary,run,owner,account,rt.last_seq or 0,"worker_stopped")
            await record(rt.interrupt("worker_stopped"))
            await asyncio.to_thread(j.close,run,owner,account,terminal)
        except Exception:
            terminal = "FAILED"
            state["error"] = "journal_finalization_failed"
            # A failed finalization must not publish a normally closed run.
            try:
                await asyncio.to_thread(j.close,run,owner,account,"FAILED")
            except Exception:
                pass  # OPEN remains fail-closed on the next startup.
        state["phase"] = terminal


def _start_blockers(owner, account, market_phase):
    """Read-only, redacted prerequisites; start() remains authoritative."""
    if account is None:
        return ["ACTIVE_ACCOUNT_REQUIRED"]
    try:
        if not _configured():
            return ["CONFIGURATION_NOT_READY"]
        cfg = _read_config(owner)
        if str(cfg["account"]) != account:
            return ["CONFIGURED_ACCOUNT_MISMATCH"]
        current = _active_account(owner)
        if current is None or str(current.id) != account:
            return ["ACTIVE_ACCOUNT_CHANGED"]
        if current.is_paper:
            return ["LIVE_MARKET_DATA_ACCOUNT_REQUIRED"]
        if not current.connected:
            return ["BROKER_DISCONNECTED"]
        if market_phase != "continuous":
            return ["CONTINUOUS_MARKET_SESSION_REQUIRED"]
        now = datetime.now(IST)
        if now.time() >= time(15,15):
            return ["CAPTURE_WINDOW_ENDED"]
        today = now.date()
        effective_date = today if cfg.get("discovery", {}).get("source") == "kite" else date.fromisoformat(cfg["settings"]["session_date"])
        if effective_date != today:
            return ["STALE_SESSION_CONFIGURATION"]
        _settings_and_risk(cfg, effective_date)
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ArithmeticError):
        return ["CONFIGURATION_NOT_READY"]
    return []


def status(owner):
    state = _workers.get(owner)
    account = _active_account_id(owner)
    market_phase = session_phase(datetime.now(IST), exchange="NFO")
    lock = _locks.get(owner)
    pending = _validations.get(owner)
    transitioning = bool(lock and lock.locked())
    validating = pending is not None and not pending.done()
    transition_blockers = (["PAPER_WORKER_TRANSITION_IN_PROGRESS"] if transitioning
                           else ["VALIDATION_IN_PROGRESS"] if validating else [])
    if state is None or account != state["account"]:
        # Do not reveal another account's runtime, even to the same owner.
        busy = state is not None and not state["task"].done()
        return {"phase":"ACCOUNT_CHANGED" if busy else "IDLE",
                "mode":"PAPER","live_execution":False,
                "configured":bool(account and not busy and _configured()),
                "runtime":None,"capture":None,"run":None,
                "account_scope":scope_key(owner,account), "market_phase":market_phase,
                "transitioning":transitioning, "validating":validating,
                "provisioning":_provisioning(),
                "start_blockers":["PREVIOUS_ACCOUNT_WORKER_ACTIVE"] if busy else transition_blockers or _start_blockers(owner,account,market_phase)}
    return {"phase":state["phase"],"mode":"PAPER","live_execution":False,
            "configured":True,"run":state["run"],"error":state["error"],
            "account_scope":scope_key(owner,account), "market_phase":market_phase,
            "transitioning":transitioning, "validating":validating,
                "provisioning":_provisioning(),
            "start_blockers":["PAPER_WORKER_ACTIVE"] if not state["task"].done() else transition_blockers or _start_blockers(owner,account,market_phase),
            "runtime":state["runtime"].status(),
            "capture":ticker.apex_capture_status(owner,state["account"])}


async def report(owner):
    account = _active_account_id(owner)
    empty = {"recent_events":[],"recorded_frames":None,"account_scope":scope_key(owner,account)}
    if account is None:
        return {**empty,"history_state":"ACTIVE_ACCOUNT_REQUIRED"}
    state = _workers.get(owner)
    if state is not None and state["account"] == account:
        journal, run = state["journal"], state["run"]
    else:
        path = _apex_env("DB")
        if not path or not Path(path).is_file():
            return {**empty,"history_state":"JOURNAL_UNAVAILABLE"}
        journal = await asyncio.to_thread(ReadOnlyJournal,path)
        run = await asyncio.to_thread(journal.latest,owner,account)
        if run is None:
            if _active_account_id(owner) != account:
                return {"recent_events":[],"recorded_frames":None,"account_scope":None,"history_state":"ACCOUNT_CHANGED"}
            return {**empty,"history_state":"NO_RECORDED_RUN"}
    result = await asyncio.to_thread(journal.report,run,owner,account)
    # Account selection can change while the asynchronous SQLite read runs.
    if _active_account_id(owner) != account:
        return {"recent_events":[],"recorded_frames":None,"account_scope":None,"history_state":"ACCOUNT_CHANGED"}
    return {**result,"account_scope":scope_key(owner,account),"history_state":"RECORDED_RUN"}


async def validation(owner, *, expected_scope=None):
    account = _active_account_id(owner)
    if expected_scope is not None and scope_key(owner, account) != expected_scope:
        return blocked("ACCOUNT_CHANGED","ACTIVE_ACCOUNT_CHANGED")
    if account is None:
        return blocked("NOT_CONFIGURED","ACTIVE_ACCOUNT_REQUIRED")
    state = _workers.get(owner)
    lock = _locks.setdefault(owner,asyncio.Lock())
    pending = _validations.get(owner)
    if lock.locked():
        result = blocked("BUSY","PAPER_WORKER_TRANSITION_IN_PROGRESS")
    elif pending is not None and not pending.done():
        result = blocked("BUSY","VALIDATION_IN_PROGRESS")
    elif state is not None and not state["task"].done():
        result = blocked("BUSY","STOP_PAPER_WORKER_BEFORE_VALIDATION")
    else:
        try:
            # No await between checking lifecycle state and reserving this
            # owner's validation task. start() checks the same reservation.
            task = asyncio.create_task(asyncio.to_thread(read_validation,
                _apex_env("VALIDATION"),_apex_env("DB"),owner,account))
            _validations[owner] = task
            def release(done):
                if _validations.get(owner) is done:
                    _validations.pop(owner,None)
                # Retrieve exceptions even if the requesting HTTP task left.
                if not done.cancelled():
                    done.exception()
            task.add_done_callback(release)
            result = await asyncio.shield(task)
        except ValueError:
            result = blocked()
    if _active_account_id(owner)!=account:
        return blocked("ACCOUNT_CHANGED","ACTIVE_ACCOUNT_CHANGED")
    return {**result,"account_scope":scope_key(owner,account)}


async def stop(owner, *, expected_scope=None):
    # Serialize stop with startup so a stop cannot miss a run being created.
    async with _locks.setdefault(owner,asyncio.Lock()):
        state = _workers.get(owner)
        if expected_scope is not None and (
                scope_key(owner, _active_account_id(owner)) != expected_scope
                or (state and scope_key(owner, state["account"]) != expected_scope)):
            raise ValueError("Apex paper account changed")
        if state is not None:
            state["stop"].set()
            # An HTTP disconnect must not cancel worker finalization.
            await asyncio.shield(state["task"])
        return status(owner)
