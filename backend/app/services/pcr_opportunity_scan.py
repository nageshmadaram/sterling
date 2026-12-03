"""Bounded offline opportunity inspection over one enrolled capture.

Every enrolled contract receives a result. No market-wide coverage claim,
probability, weighted score, default scenario or trading authorization.
"""
from dataclasses import asdict
import asyncio

from app.engines.pcr.scalp_research import Contract, Rules, discover, validate_rules
from app.engines.pcr.stream_adapter import scalp_ticks
from app.engines.pcr.execution_economics import EconomicsError
from app.services import pcr_recording, pcr_stream_archive, research_workspace as store

VERSION="pcr-enrolled-scalp-inspection-v1"


async def scan(owner,account,capture_id,*,authorize_read,rules_by_token,session_allowed):
    # Authorization callback must be implemented by trusted server policy.
    if not callable(authorize_read) or await authorize_read(owner,account,capture_id) is not True:
        raise store.ResearchError("Authorized research read required")
    if not callable(session_allowed) or not isinstance(rules_by_token,dict):
        raise store.ResearchError("Explicit per-contract rules and calendar required")
    manifest=await asyncio.to_thread(pcr_recording.session,owner,account,capture_id)
    raw=manifest["manifest"]
    contracts=[Contract(**c) for c in raw["contracts"]]
    cash=dict(raw["stock_tokens"])
    if set(rules_by_token)-{c.token for c in contracts}:
        raise store.ResearchError("Rules refer to contracts outside enrolled universe")
    out={"version":VERSION,"qualified":False,"capture_id":capture_id,"account_id":account,
         "coverage":"enrolled_contracts_only","market_wide":False,
         "recording_state":manifest["state"],"rows":[],"enrolled":len(contracts),
         "candidate_count":0,"wait_count":0,"evaluated_count":0,
         "exchange_sequence_verified":False,"performance_verified":False}
    rows=[]
    blocker=None
    if manifest["state"]!="stopped":
        blocker="Recording is not a normally stopped bounded capture"
    else:
        try:
            rows=await asyncio.to_thread(pcr_stream_archive.read_capture,owner,account,capture_id)
        except store.ResearchError as exc:
            blocker=str(exc)
    for c in contracts:
        result={"contract":asdict(c),"qualified":False,"status":"wait","reason":blocker,
                "rules":None,"decision":None}
        if not blocker:
            r=rules_by_token.get(c.token)
            if not isinstance(r,Rules):
                result["reason"]="Explicit contract-specific hypothesis missing"
            else:
                try:
                    validate_rules(r)
                    result["rules"]=asdict(r)
                    ticks=scalp_ticks(rows,contract=c,stock_tokens=cash,capture_id=capture_id,
                                      max_lag_ms=r.max_source_lag_ms)
                    if len(ticks)<3:
                        raise EconomicsError("Insufficient aligned option observations")
                    # One deterministic last decision window, not a search for
                    # the best historical opportunity. No future quote in it.
                    decision=discover(ticks[-3:],rules=r,session_allowed=session_allowed)
                    result.update(decision=decision,status=decision["status"],reason=decision["reason"])
                    out["evaluated_count"]+=1
                except EconomicsError as exc:
                    result["reason"]=str(exc)
        out["rows"].append(result)
    out["candidate_count"]=sum(r["status"]=="candidate" for r in out["rows"])
    out["wait_count"]=out["enrolled"]-out["candidate_count"]
    return out
