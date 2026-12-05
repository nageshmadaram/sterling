"""Explicit bounded repeat of the authorized stream cycle.

Job status is process-local; each completed cycle has its own durable evidence.
No automatic recovery, new subscription or retry. Stop is cooperative: an
in-flight capture may complete and publish before the job stops.
"""
import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
import secrets
import time

from app.services import research_workspace as store
from app.services import pcr_stream_pipeline as pipeline
from app.services import pcr_job_journal as journal

MAX_JOBS=4
STATUS_TTL=300
MAX_SECONDS=3600

def now_ms():
    return time.time_ns()//1000000

@dataclass
class Job:
    owner: str
    account: str
    identity: str
    grant: dict
    started_ms: int
    state: str="running"
    reason: str|None=None
    ended_ms: int|None=None
    captures: list=field(default_factory=list)
    stop: asyncio.Event=field(default_factory=asyncio.Event)
    journal_guard: object=None

_jobs={}

def prune():
    now=now_ms()
    for owner,j in list(_jobs.items()):
        if j.ended_ms is not None and now-j.ended_ms>STATUS_TTL*1000:
            del _jobs[owner]

def public(j):
    return {"version":"pcr-stream-job-v1","account_id":j.account,"job_id":j.identity,
            "state":j.state,"reason":j.reason,"started_ms":j.started_ms,"ended_ms":j.ended_ms,
            "planned":j.grant["repeat"]["cycles"],"completed":len(j.captures),
            "captures":deepcopy(j.captures),"stop_requested":j.stop.is_set(),
            "qualified":False,"live_entry_authorized":False,"market_wide":False,
            "automatic_restart":False,"status_retention":"process_local"}

def status(owner,account):
    prune()
    j=_jobs.get(owner)
    if j is None or j.account!=account:return None
    if pipeline.permission(owner,account)!=j.grant:
        raise store.ResearchError("Stream repeat authorization changed")
    return public(j)

def check_idle(owner):
    prune()
    j=_jobs.get(owner)
    if j is not None and j.ended_ms is None:
        raise store.ResearchError("Stream repeat already running")
    if j is not None and now_ms()-j.ended_ms<35000:
        raise store.ResearchError("Stream repeat cooldown active")
    if j is None and len(_jobs)>=MAX_JOBS:
        raise store.ResearchError("Stream repeat job capacity reached")

async def _pause(j,seconds):
    try:
        await asyncio.wait_for(j.stop.wait(),timeout=seconds)
    except TimeoutError:
        pass

def _checkpoint(j):
    if j.journal_guard is not None:
        journal.checkpoint(j.owner,j.account,"stream_repeat",j.identity,j.grant,len(j.captures),j.journal_guard)


async def _run(j,cycle,check,allowed):
    state,reason="completed","Approved cycle budget reached"
    deadline=min(j.grant["valid_until_ms"],j.started_ms+MAX_SECONDS*1000)
    try:
        for i in range(j.grant["repeat"]["cycles"]):
            if j.stop.is_set():
                state,reason="stopped","Explicit stop; no further capture"
                break
            if now_ms()+45000>=deadline or not allowed(now_ms(),"NFO"):
                state,reason="interrupted","Session or time budget unavailable"
                break
            await check()
            if pipeline.permission(j.owner,j.account)!=j.grant:
                raise store.ResearchError("Stream repeat authorization changed")
            if j.stop.is_set():
                state,reason="stopped","Explicit stop; no further capture"
                break
            if j.journal_guard is not None:await asyncio.to_thread(_checkpoint,j)
            result=await cycle()
            cid=result.get("capture_id")
            if (result.get("account_id")!=j.account or result.get("state")!="completed"
                    or not isinstance(cid,str) or len(cid)!=32 or any(c not in "0123456789abcdef" for c in cid)
                    or cid in [x["capture_id"] for x in j.captures]
                    or result.get("enrolled")!=len(j.grant["contracts"]) or result.get("saved")!=result.get("enrolled")
                    or result.get("qualified") is not False or result.get("live_entry_authorized") is not False):
                raise store.ResearchError("Stream cycle completion evidence invalid")
            j.captures.append({"capture_id":cid,"saved":result["saved"]})
            if j.journal_guard is not None:await asyncio.to_thread(_checkpoint,j)
            if i+1<j.grant["repeat"]["cycles"]:
                await _pause(j,j.grant["repeat"]["interval_seconds"])
    except asyncio.CancelledError:
        state,reason="interrupted","Process cancelled; reconcile saved capture evidence"
        raise
    except Exception:
        state,reason="interrupted","Capture, authorization or storage failure; no retry"
    finally:
        if j.journal_guard is not None:
            try:
                await asyncio.to_thread(journal.finish,j.owner,j.account,"stream_repeat",j.identity,j.grant,state)
            except store.ResearchError:
                state,reason="interrupted","Operational metadata finalization unavailable; reconcile after lease expiry"
        j.state,j.reason,j.ended_ms=state,reason,now_ms()

async def start(owner,account,g,cycle,check,allowed):
    await check()
    check_idle(owner)
    if (pipeline.permission(owner,account)!=g or "repeat" not in g
            or now_ms()+45000>=g["valid_until_ms"] or not allowed(now_ms(),"NFO")):
        raise store.ResearchError("Explicit repeat authorization and regular session required")
    j=Job(owner,account,secrets.token_hex(16),deepcopy(g),now_ms())
    if g.get("retain_job_metadata") is True:
        j.journal_guard=getattr(check,"write_guard",None)
        journal.open_job(owner,account,"stream_repeat",j.identity,g,g["repeat"]["cycles"],j.journal_guard)
    _jobs[owner]=j
    # Retain a strong task reference until it finishes; never auto-restart.
    task=asyncio.create_task(_run(j,cycle,check,allowed))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return public(j)

_tasks=set()

def stop(owner,account,identity):
    j=_jobs.get(owner)
    if j is None or (j.account,j.identity)!=(account,identity) or j.ended_ms is not None:
        raise store.ResearchError("Active stream repeat unavailable")
    j.stop.set()
    return public(j)
