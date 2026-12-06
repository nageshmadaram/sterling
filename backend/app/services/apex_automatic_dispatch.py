"""Automatic APEX signal-to-campaign dispatch, independent of the scanner loop.

No direct broker writes. Admission is disabled unless an explicit owner/account
policy and the existing release, economic and risk authorities all permit it.
A durable campaign consumes a signal once; unresolved campaigns are managed by
the separate recovery worker even if the scanner or entry switch is off.
"""
import asyncio
import logging
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.engines.apex.execution_admission import prepare_entry
from app.engines.apex.execution_lifecycle import new_campaign
from app.engines.apex.live_adaptive import LiveAdaptivePreview
from app.services import apex_dispatch_policy as config
from app.services import apex_execution_runtime as runtime
from app.services import apex_execution_store as store
from app.services import release_entry_authority as release
from app.services.exchanges.kite import accounts, ticker_manager as ticker
from app.services.kite_engine.market_hours import session_phase, continuous_close
from app.services.execution_service import execution_service

log=logging.getLogger(__name__)
IST=ZoneInfo("Asia/Kolkata")


def _now():
    return datetime.now(IST)


def _scanner(policy,now):
    # Internal server state, never a route parameter or cached UI snapshot.
    from app.services import apex_signals
    acct=accounts.get_active(policy.uid)
    state=apex_signals._states.get(policy.uid)
    if (acct is None or str(acct.id)!=policy.account_id
            or not apex_signals._usable(acct) or not apex_signals._owner_active(policy.uid)
            or not state or state["task"].done() or state["stop"].is_set()
            or state["phase"]!="RUNNING" or state["account"]!=policy.account_id
            or state["date"]!=now.date()
            or state.get("login_stamp")!=getattr(acct,"last_login_at_ms",None)):
        return None
    engine=state.get("engine")
    health=ticker.apex_capture_status(policy.uid,policy.account_id)
    if (not isinstance(engine,LiveAdaptivePreview) or not health.get("started")
            or not health.get("connected") or engine.epoch!=health.get("epoch")):
        return None
    return acct,engine,health["epoch"]


def _session_deadline(policy,now):
    close=datetime.combine(now.date(),continuous_close(now.date(),"NFO"),tzinfo=IST)
    return int((close-timedelta(seconds=policy.exit_buffer_seconds)).timestamp()*1000)


def _candidate(policy,engine,epoch,now,signal_id):
    ms=int(now.timestamp()*1000)
    close_ms=_session_deadline(policy,now)
    if session_phase(now,exchange="NFO")!="continuous" or ms>=close_ms:
        raise ValueError("APEX new entry outside configured session")
    plan=prepare_entry(engine,signal_id=signal_id,now_ms=ms,connected=True,
                       epoch=epoch,market_phase="continuous",limits=policy.limits)
    active=next(r for r in engine.shadow_active.values() if r.get("durable_id")==signal_id)
    deadline=min(close_ms,active["timestamp_ms"]+policy.max_hold_seconds*1000)
    if deadline<=plan.valid_until_ms:
        raise ValueError("insufficient managed session runway")
    return new_campaign(plan,uid=policy.uid,account_id=policy.account_id,
                        tick=active["tick"],cost_points=policy.limits.round_trip_cost_points,
                        trail_distance=active["trail_distance"],exit_deadline_ms=deadline)


def _authorized(policy):
    # Full current-SHA release/economic permission, not a manual-plan exception
    # or a one-order certification grant. Canonical submission repeats all
    # account, risk, release and transport checks at its final boundary.
    request=SimpleNamespace(uid=policy.uid,account_id=policy.account_id,
                            strategy_id="apex",generation_id="",signal_id="")
    try:
        scope=release.entry_scope(request)
        verdict=release.release_permission(scope)
        if not (verdict.get("new_entries_allowed") and verdict.get("r3_verified")):
            return False
        if release.entry_refusal(request,SimpleNamespace(_is_paper=False)):
            return False
        allowed,_=execution_service.is_trading_allowed(uid=policy.uid,
                          account_id=policy.account_id,strategy_id="apex")
        return bool(allowed)
    except Exception:
        return False


def automation_authority(uid, account_id):
    """Read-only snapshot of the existing APEX automatic-entry authority.

    Not an admission, reservation, broker acknowledgement or promise that a
    subsequent order will pass. Do not expose another account's configuration.
    """
    if not uid or not account_id:
        return "UNKNOWN"
    try:
        policy = config.configured_policy()
        if policy is None or (policy.uid, policy.account_id) != (uid, account_id):
            return "DISABLED"
        authorized = _authorized(policy)
        if config.configured_policy() != policy:
            return "UNKNOWN"
        return "LIVE_AUTOMATION_ENABLED" if authorized else "BLOCKED_OR_UNKNOWN"
    except Exception:
        return "UNKNOWN"


async def dispatch_once(policy,seen):
    """Select one current unconsumed signal; never retry a submitted claim."""
    now=_now()
    if session_phase(now,exchange="NFO")!="continuous" or int(now.timestamp()*1000)>=_session_deadline(policy,now):
        return None
    scan=_scanner(policy,now)
    if scan is None:
        return None
    acct,engine,epoch=scan
    ms=int(now.timestamp()*1000)
    # Dedup cache is bounded by current scanner observations, not session history.
    ids={r["durable_id"] for r in engine.shadow_active.values() if r.get("durable_id")}
    seen.intersection_update(ids)
    eligible=sorted((r for r in engine.shadow_active.values()
                     if r.get("durable_id") and r["durable_id"] not in seen
                     and 0<=ms-r["timestamp_ms"]<=1000),
                    key=lambda r:(r["timestamp_ms"],r["durable_id"]))
    if not eligible:
        return None
    # Avoid any capital reservation while an owned campaign is unresolved.
    owned=await asyncio.to_thread(store.list_owned,policy.uid,policy.account_id)
    seen.update(c.signal_id for c in owned if c.signal_id in ids)
    if any(c.state not in store.TERMINAL for c in owned):
        return None
    sid=next((r["durable_id"] for r in eligible if r["durable_id"] not in seen),None)
    if sid is None:
        return None
    seen.add(sid)
    if not await asyncio.to_thread(_authorized,policy):
        return None
    client=await accounts.acquire_client(acct)
    # Re-read live state after all asynchronous authority and broker work.
    current=config.configured_policy()
    scan=_scanner(policy,_now())
    if current!=policy or scan is None or scan[1] is not engine or scan[2]!=epoch:
        return None
    try:
        candidate=_candidate(policy,engine,epoch,_now(),sid)
    except (ValueError,KeyError,TypeError,ArithmeticError):
        return None
    created=await asyncio.to_thread(store.create,candidate)
    if created.state!="PREPARED":
        return created

    def revalidate(row):
        if config.configured_policy()!=policy:
            return False
        live=_scanner(policy,_now())
        if live is None or live[1] is not engine or live[2]!=epoch:
            return False
        try:
            # Exact immutable plan, quote, session and owner identity.
            return _candidate(policy,engine,epoch,_now(),sid)==row
        except (ValueError,KeyError,TypeError,ArithmeticError):
            return False
    return await runtime.submit_entry(created,client,revalidate=revalidate)


async def supervise(interval=.1):
    if not .05<=interval<=1:
        raise ValueError("bounded APEX dispatch interval required")
    seen=set()
    previous=None
    while True:
        try:
            policy=config.configured_policy()
            if policy!=previous:
                seen.clear()
                previous=policy
            if policy is not None:
                await dispatch_once(policy,seen)
            await asyncio.sleep(interval if policy is not None else 2)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Preserve all claims; no blind retry and no raw broker secrets.
            log.error("APEX automatic dispatch deferred")
            await asyncio.sleep(2)
