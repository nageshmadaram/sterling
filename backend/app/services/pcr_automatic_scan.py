"""Operator-scoped, bounded server-side research scan.

No order, subscription or automatic restart. Optional explicit signal history retention. Each plan
reuses the existing authenticated foreground acquisition and its rate lease.
A client may disconnect while this explicitly authorized server job runs.
"""
import asyncio
from dataclasses import dataclass, field
import json
import os
import secrets
import time
from copy import deepcopy

from app.services import research_workspace as store
from app.services import pcr_foreground_monitor as monitor
from app.services import pcr_job_journal as journal
from app.services import pcr_scan_history as history
from app.services import pcr_scan_schedule as scheduling

ENV="STERLING_PCR_AUTOMATIC_SCAN_GRANTS"
MAX_PLANS=32
MAX_JOBS=4
MAX_JOB_SECONDS=7200
MAX_SWEEP_SECONDS=6*60*60
MAX_SWEEP_PLANS=1024
INTERVAL_SECONDS=scheduling.INTERVAL_SECONDS
RESULT_TTL_SECONDS=300
REPEATABLE_MODES=frozenset({"continuation","context_continuation","breakout","reversal"})


def now_ms():
    return int(time.time()*1000)


def permission(owner,account):
    raw=os.environ.get(ENV,"")
    if not raw or len(raw)>131072:
        raise store.ResearchError("Operator-authorized automatic research plan required")
    try:
        rows=json.loads(raw)
        if not isinstance(rows,list) or not 1<=len(rows)<=8:
            raise ValueError()
        matches=[g for g in rows if isinstance(g,dict) and (g.get("owner"),g.get("account"))==(owner,account)]
        if len(matches)!=1:raise ValueError()
        g=matches[0]
        if (set(g)-{"signal_history","rolling_sweeps"}!={"owner","account","evidence_id","valid_until_ms","extended_allowed","transient_allowed","plans"}
                or ("signal_history" in g and not history.valid_policy(g["signal_history"]))
                or type(g.get("rolling_sweeps",1)) is not int or not 1<=g.get("rolling_sweeps",1)<=32
                or (g.get("rolling_sweeps",1)>1 and "signal_history" not in g)
                or g["extended_allowed"] is not True or g["transient_allowed"] is not True
                or not isinstance(g["evidence_id"],str) or not 1<=len(g["evidence_id"])<=128
                or type(g["valid_until_ms"]) is not int or not now_ms()<g["valid_until_ms"]<4102444800000
                or not isinstance(g["plans"],list) or not 1<=len(g["plans"])<=MAX_PLANS
                or not all(isinstance(p,dict) and p.get("account_id")==account and
                           p.get("monitor_id") is None and p.get("secondary") is None and p.get("lifecycle") is None
                           for p in g["plans"])):
            raise ValueError()
        return g
    except (TypeError,ValueError,KeyError):
        raise store.ResearchError("Scoped automatic research authorization missing or invalid") from None


@dataclass
class Job:
    owner:str
    account:str
    identity:str
    grant:dict
    started_ms:int
    state:str="running"
    reason:str|None=None
    rows:list=field(default_factory=list)
    task:asyncio.Task|None=None
    ended_ms:int|None=None
    permission_check:object=None
    universe_coverage:dict|None=None
    initial_delay:int=0
    sweep_coverage:dict|None=None
    journal_guard:object=None
    planned_sweeps:int=1
    completed_sweeps:int=0
    completed_evaluations:int=0
    saved_history_count:int=0
    deadline_ms:int|None=None
    stop_requested:bool=False


_jobs={}


def prune():
    now=now_ms()
    for owner,j in list(_jobs.items()):
        if j.ended_ms is not None and now-j.ended_ms>RESULT_TTL_SECONDS*1000:
            del _jobs[owner]


def public(j):
    return {"version":"pcr-automatic-scan-v1","account_id":j.account,"job_id":j.identity,
            "state":j.state,"reason":j.reason,"started_ms":j.started_ms,"ended_ms":j.ended_ms,
            "enrolled":len(j.rows),"rows":deepcopy(j.rows),"universe_coverage":deepcopy(j.universe_coverage),
            "sweep_coverage":deepcopy(j.sweep_coverage),
            "deadline_ms":j.deadline_ms,
            "planned_sweeps":j.planned_sweeps,"completed_sweeps":j.completed_sweeps,
            "completed_evaluations":j.completed_evaluations,
            "history_retention_enabled":"signal_history" in j.grant,"saved_history_count":j.saved_history_count,
            "market_wide":False,"qualified":False,"live_entry_authorized":False,
            "provider_capacity_verified":False,"performance_verified":False,
            "retention":"transient_memory_only","automatic_restart":False}


def _current_grant(j):
    return (j.permission_check or permission)(j.owner,j.account)


def get(owner,account):
    prune()
    j=_jobs.get(owner)
    if j is None or j.account!=account:
        return None
    # Never disclose a previously captured result after permission expires.
    try:
        if _current_grant(j)!=j.grant:
            raise store.ResearchError("Automatic research authorization changed")
    except store.ResearchError:
        # A rotated review invalidates the transient preview. It must not
        # prevent the other tabs from opening their own saved history.
        if j.grant.get("background") and j.grant.get("review"):
            return None
        raise
    return public(j)


def _checkpoint(j):
    if j.journal_guard is not None:
        completed=j.completed_evaluations
        journal.checkpoint(j.owner,j.account,"universe_sweep",j.identity,j.grant,completed,j.journal_guard)


def _finish_metadata(j):
    if j.journal_guard is not None:
        try:
            journal.finish(j.owner,j.account,"universe_sweep",j.identity,j.grant,j.state)
        except store.ResearchError:
            j.state="interrupted"
            j.reason="Operational metadata finalization unavailable; reconcile after lease expiry"


async def _run(j,plans,read,check):
    monitor_id=None
    try:
        budget=MAX_SWEEP_SECONDS if j.sweep_coverage is not None or j.planned_sweeps>1 else MAX_JOB_SECONDS
        if j.deadline_ms is not None:budget=min(budget,max(0,(j.deadline_ms-now_ms())/1000))
        async with asyncio.timeout(budget):
            if j.initial_delay:await asyncio.sleep(j.initial_delay)
            for sweep in range(j.planned_sweeps):
                for p,row in zip(plans,j.rows):
                    # Each sweep freezes a fresh three-observation window.
                    row.update(observations=0,card=None,evaluated_ms=None,reason=None)
                    monitor_id=None
                    row["state"]="collecting"
                    for i in range(3):
                        await check()
                        if _current_grant(j)!=j.grant:
                            raise store.ResearchError("Automatic research authorization changed")
                        if j.journal_guard is not None:await asyncio.to_thread(_checkpoint,j)
                        result=await read(p,monitor_id)
                        returned_id=result["monitor_id"]
                        if (not isinstance(returned_id,str) or len(returned_id)!=32 or
                                any(c not in "0123456789abcdef" for c in returned_id) or
                                (monitor_id is not None and returned_id!=monitor_id)):
                            raise store.ResearchError("Foreground session identity changed")
                        monitor_id=returned_id
                        await check()
                        if _current_grant(j)!=j.grant:
                            raise store.ResearchError("Automatic research authorization changed")
                        if (result.get("account_id")!=j.account or
                                tuple(result.get(k) for k in ("underlying","exchange","expiry","mode"))!=(p.underlying,p.exchange,p.expiry,p.mode)
                                or result.get("qualified") is not False
                                or result.get("live_entry_authorized") is not False
                                or result.get("retention")!="transient_memory_only"
                                or result.get("observations")!=i+1):
                            raise store.ResearchError("Automatic research response scope or chronology failed")
                        row["observations"]=i+1
                        if i==2:
                            decision=result["result"]
                            if (decision["status"] not in ("candidate","wait") or
                                    (decision["status"]=="candidate")!=(decision["card"] is not None)):
                                raise store.ResearchError("Unexpected research decision")
                            if "signal_history" in j.grant:
                                try:
                                    # Shield the transaction from task cancellation. A stop
                                    # waits for a previously admitted write to settle; no writes
                                    # can outlive the stop acknowledgement.
                                    writer=asyncio.create_task(asyncio.to_thread(history.publish,j.owner,j.account,j.grant,lambda:_current_grant(j),
                                        getattr(check,"write_guard",None),job_id=j.identity,ordinal=j.completed_evaluations+1,
                                        plan=p,result=result))
                                    try:
                                        await asyncio.shield(writer)
                                    except asyncio.CancelledError:
                                        while not writer.done():
                                            try:await asyncio.shield(writer)
                                            except asyncio.CancelledError:continue
                                            except Exception:break
                                        if not writer.cancelled() and writer.exception() is None:
                                            j.saved_history_count+=1
                                            j.completed_evaluations+=1
                                            row.update(state=decision["status"],reason=decision["reason"],
                                                       card=deepcopy(decision["card"]),evaluated_ms=result["evaluated_ms"])
                                        raise
                                except Exception:
                                    j.reason="Signal history publication failed; prior evidence retained; no retry"
                                    raise
                                j.saved_history_count+=1
                            # Retain only compact card and reason, not chain data,
                            # full model diagnostics, or a broker/order credential.
                            row.update(state=decision["status"],reason=decision["reason"],
                                       card=deepcopy(decision["card"]),evaluated_ms=result["evaluated_ms"])
                        elif not result["remaining"]:
                            raise store.ResearchError("Monitor ended before three observations")
                        if i==2:j.completed_evaluations+=1
                        if j.journal_guard is not None:await asyncio.to_thread(_checkpoint,j)
                        if i<2:
                            await asyncio.sleep(INTERVAL_SECONDS)
                    monitor.close(j.owner,j.account,monitor_id)
                    monitor_id=None
                    if row is not j.rows[-1] or sweep+1<j.planned_sweeps:
                        await asyncio.sleep(INTERVAL_SECONDS)
                j.completed_sweeps+=1
            j.state="completed"
    except TimeoutError:
        j.state="interrupted"
        j.reason="Scan time budget reached; unfinished scopes incomplete"
    except asyncio.CancelledError:
        j.state="stopped"
        j.reason="Explicit stop; unfinished scopes incomplete"
        raise
    except Exception:
        # Do not expose raw broker errors or retry implicitly.
        j.state="interrupted"
        j.reason=j.reason or "Acquisition, authorization, session or timeout failure; no automatic retry"
    finally:
        if monitor_id is not None:
            monitor.close(j.owner,j.account,monitor_id)
        for row in j.rows:
            if row["state"] in ("pending","collecting"):
                row.update(state="incomplete",reason=j.reason or "Incomplete observation window")
        if j.journal_guard is not None:await asyncio.to_thread(_finish_metadata,j)
        j.ended_ms=now_ms()


def running(owner):
    job = _jobs.get(owner)
    return job is not None and job.ended_ms is None


def check_start(owner, *, lane=None):
    """Reject active jobs and cooldown before any expensive broker discovery."""
    from app.services.scan_scheduler import scheduler
    if lane is None and scheduler.occupied(("kite", owner)):
        raise store.ResearchError("Pause the automatic market board before starting a separate scan")
    prune()
    old=_jobs.get(owner)
    if old is not None and old.ended_ms is None:
        raise store.ResearchError("Automatic research scan already running")
    if old is not None and now_ms()-old.ended_ms<INTERVAL_SECONDS*1000:
        raise store.ResearchError("Automatic research scan cooldown active")
    if old is None and len(_jobs)>=MAX_JOBS:
        raise store.ResearchError("Automatic research job capacity reached")


def start(owner,account,grant,plans,read,check,*,permission_check=None,universe_coverage=None,initial_delay=0,sweep_coverage=None,repeat_approved=False,session_deadline_ms=None, _lane=None):
    if _lane is not None:
        from app.services.scan_scheduler import scheduler
        if (scheduler.lanes.get(("kite",owner,account,"extended-pcr")) is not _lane
                or not _lane.active() or asyncio.current_task() is not _lane.task
                or grant.get("background") is not True or "signal_history" not in grant
                or len(plans)!=1 or permission_check is None):
            raise store.ResearchError("Invalid scheduler ownership")
        check_start(owner, lane=_lane)
    else:
        check_start(owner)
    maximum=MAX_SWEEP_PLANS if sweep_coverage is not None else MAX_PLANS
    if sweep_coverage is not None and (grant.get("allow_full_sweep") is not True
            or universe_coverage is not None or permission_check is None
            or sweep_coverage.get("selected_families")!=len(plans)
            or sweep_coverage.get("eligible_families")!=len(plans)
            or any(p.mode!="continuation" for p in plans)):
        raise store.ResearchError("Invalid authorized sweep coverage")
    if len({(p.underlying,p.exchange,p.expiry,p.mode) for p in plans})!=len(plans):
        raise store.ResearchError("Duplicate research plan identity")
    if ((permission_check or permission)(owner,account)!=grant or not 1<=len(plans)<=maximum
            or type(initial_delay) is not int or not 0<=initial_delay<=60):
        raise store.ResearchError("Automatic research authorization changed")
    if type(repeat_approved) is not bool or (repeat_approved and
            (sweep_coverage is not None or universe_coverage is not None or
             "signal_history" not in grant or grant.get("rolling_sweeps",1)<=1 or
             any(p.mode not in REPEATABLE_MODES for p in plans))):
        raise store.ResearchError("Explicit retained intraday rolling plan authorization required")
    sweeps=grant.get("rolling_sweeps",1) if sweep_coverage is not None or repeat_approved else 1
    if type(sweeps) is not int or not 1<=sweeps<=32 or len(plans)*sweeps>1024:
        raise store.ResearchError("Explicit bounded rolling coverage exceeds evaluation budget")
    # The fixed acquisition spacing is a necessary lower bound, not a
    # throughput guarantee. Admission uses the earliest real deadline.
    limit=MAX_SWEEP_SECONDS if sweep_coverage is not None or repeat_approved else MAX_JOB_SECONDS
    try:
        timing=scheduling.admit(now_ms=now_ms(),plans=len(plans),sweeps=sweeps,delay_seconds=initial_delay,
            limit_seconds=limit,grant_deadline_ms=grant.get("valid_until_ms"),session_deadline_ms=session_deadline_ms)
    except ValueError as exc:
        raise store.ResearchError(str(exc)) from None
    deadline=timing.deadline_ms
    j=Job(owner,account,secrets.token_hex(16),deepcopy(grant),now_ms(),permission_check=permission_check,
          universe_coverage=deepcopy(universe_coverage),initial_delay=initial_delay,
          sweep_coverage=deepcopy(sweep_coverage),planned_sweeps=sweeps,deadline_ms=deadline)
    j.rows=[{"underlying":p.underlying,"exchange":p.exchange,"expiry":p.expiry,"mode":p.mode,
             "observations":0,"state":"pending","reason":None,"card":None,"evaluated_ms":None} for p in plans]
    if "signal_history" in grant:
        history.preflight(owner,account,grant,lambda:_current_grant(j),getattr(check,"write_guard",None),len(plans)*sweeps)
    if sweep_coverage is not None and grant.get("retain_job_metadata") is True:
        j.journal_guard=getattr(check,"write_guard",None)
        journal.open_job(owner,account,"universe_sweep",j.identity,grant,len(plans)*sweeps,j.journal_guard)
    _jobs[owner]=j
    j.task=asyncio.create_task(_run(j,plans,read,check))
    return public(j)


async def stop(owner,account,identity):
    j=_jobs.get(owner)
    if j is None or (j.account,j.identity)!=(account,identity):
        raise store.ResearchError("Automatic research job unavailable")
    if j.task is not None and not j.task.done():
        if not j.stop_requested:
            j.stop_requested=True
            j.task.cancel()
        try:await asyncio.shield(j.task)
        except asyncio.CancelledError:
            # A cancelled HTTP waiter must not cancel a second time or return
            # a successful stop while the worker is still draining a write.
            if not j.task.done():raise
        # A task cancelled before its first instruction never runs finally.
        if j.ended_ms is None:
            j.state="stopped"
            j.reason="Stopped before acquisition"
            j.ended_ms=now_ms()
            for row in j.rows:row.update(state="incomplete",reason=j.reason)
            if j.journal_guard is not None:await asyncio.to_thread(_finish_metadata,j)
    return {"account_id":account,"job_id":identity,"stopped":True}


async def run_scheduled(owner, account, grant, plan, read, check, lane, deadline, current):
    """Reuse the signed plan, three-sample journal and guarded publisher."""
    start(owner, account, grant, [plan], read, check,
          session_deadline_ms=deadline, _lane=lane, permission_check=current)
    job = _jobs[owner]
    try:
        await job.task
    except asyncio.CancelledError:
        if not job.stop_requested:
            raise
