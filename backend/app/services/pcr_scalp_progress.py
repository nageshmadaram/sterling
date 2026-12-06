"""Provisional research observations from an active, authorized durable capture.

Never starts a capture or subscribes. Only its persisted, contiguous prefix is
eligible. Final archive publication remains authoritative and independent.
"""
import asyncio
from dataclasses import dataclass
from copy import deepcopy

from app.engines.pcr.scalp_research import discover
from app.engines.pcr.stream_adapter import scalp_ticks
from app.engines.pcr.execution_economics import EconomicsError
from app.services import pcr_stream_archive, pcr_recording, research_workspace as store
from app.services.pcr_scalp_observation import evidence
from app.services.exchanges.kite import ticker_manager as ticker

VERSION = "pcr-scalp-progress-v1"
MAX_AGE_MS = 3000


@dataclass(frozen=True)
class Binding:
    account: str
    capture_id: str
    policy: dict
    grant: object
    rules: dict


_active = {}
_reading = set()


def bind(owner, account, capture_id, policy, grant, rules):
    if owner in _active:
        raise store.ResearchError("Scalp progress already bound")
    binding=Binding(account,capture_id,deepcopy(policy),grant,deepcopy(rules))
    _active[owner]=binding
    return binding


def unbind(owner, binding):
    if _active.get(owner) is binding:
        del _active[owner]


def project(rows, *, grant, rules, capture_id, now, allowed):
    """First three aligned ticks, never a retrospective window search."""
    result=[]
    for c in grant.contracts:
        row={"underlying":c.underlying,"symbol":c.symbol,"expiry":c.expiry,
             "side":c.side,"state":"collecting","signal":None}
        try:
            if rows:
                r=rules[c.token]
                ticks=scalp_ticks(rows,contract=c,stock_tokens=dict(grant.stock_tokens),
                                  capture_id=capture_id,max_lag_ms=r.max_source_lag_ms)
                if len(ticks)>=3:
                    decision=discover(ticks[:3],rules=r,session_allowed=allowed)
                    row["state"]="wait"
                    if decision["status"]=="candidate":
                        t=ticks[2]
                        age=now-t.receipt_ms
                        if 0<=age<=MAX_AGE_MS and 0<=now-t.source_ms<=MAX_AGE_MS:
                            row["state"]="provisional"
                            row["signal"]={"source_ms":t.source_ms,"callback_ms":t.receipt_ms,
                                "spot":t.spot,"bid":t.bid,"ask":t.ask,
                                "entry_cap":decision["entry_cap"],"quantity":decision["quantity"],
                                "evidence":evidence(ticks,decision)}
                        else:
                            row["state"]="expired"
        except (EconomicsError,KeyError):
            row["state"]="wait"
        result.append(row)
    return result


def empty(account):
    return {"version":VERSION,"account_id":account,"capture_id":None,"rows":[],
            "qualified":False,"live_entry_authorized":False,"market_wide":False,
            "provisional":True,"exchange_sequence_verified":False}


async def current(owner, account, *, policy, check, allowed):
    await check()
    b=_active.get(owner)
    if b is None or b.account!=account or b.policy!=policy:
        return empty(account)
    def valid():
        if _active.get(owner) is not b or not allowed(pcr_recording.now_ms(),"NFO"):
            return False
        try:
            s=ticker.pcr_capture_status(owner,account)
            return (s["capture_id"]==b.capture_id and s["connected"] is True
                    and s["invalidated"] is False and s["transient"] is False
                    and s["epoch"]==1 and not s["dropped"] and not s["invalid"])
        except (ValueError,KeyError):
            return False
    if not valid():
        return empty(account)
    def read():
        rows=pcr_stream_archive.read_capture(owner,account,b.capture_id)
        return project(rows,grant=b.grant,rules=b.rules,capture_id=b.capture_id,
                       now=pcr_recording.now_ms(),allowed=allowed)
    # One archive worker per owner, including after an HTTP cancellation.
    # Shield the worker and release the slot only when its thread finishes.
    if owner in _reading:
        return empty(account)
    _reading.add(owner)
    task=asyncio.create_task(asyncio.to_thread(read))
    def finished(worker):
        _reading.discard(owner)
        if not worker.cancelled():
            worker.exception()  # consume failures even if the client disconnected
    task.add_done_callback(finished)
    try:
        rows=await asyncio.shield(task)
    except store.ResearchError:
        return empty(account)
    await check()
    from app.services import pcr_stream_pipeline
    if pcr_stream_pipeline.permission(owner,account)!=b.policy or not valid():
        return empty(account)
    now=pcr_recording.now_ms()
    for row in rows:
        s=row["signal"]
        if s is not None and not (0<=now-s["callback_ms"]<=MAX_AGE_MS
                                  and 0<=now-s["source_ms"]<=MAX_AGE_MS):
            row.update(state="expired",signal=None)
    return {**empty(account),"capture_id":b.capture_id,"rows":rows}
