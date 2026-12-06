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


async def evaluate_and_publish(owner,account,capture_id,*,authorize_read,authorize_publish,rules_by_token,session_allowed,publication_guard=None):
    """Trusted internal archived research entry point, never an HTTP grant.

    Evaluate each enrolled contract once, using the FIRST three option ticks
    and subsequent observations. The decision-only latest-window scan remains
    separate. No retrospective search for a favorable entry window.
    """
    import hashlib
    import json
    from app.engines.pcr.scalp_research import evaluate, validate_contract
    from app.services import pcr_opportunity_ledger as ledger

    if (not callable(authorize_read) or not callable(authorize_publish)
            or await asyncio.wait_for(authorize_read(owner,account,capture_id),5) is not True
            or await asyncio.wait_for(authorize_publish(owner,account,capture_id),5) is not True):
        raise store.ResearchError("Trusted research read and publication permissions required")
    if not callable(session_allowed) or not isinstance(rules_by_token,dict):
        raise store.ResearchError("Explicit per-contract hypothesis and calendar required")
    session=await asyncio.to_thread(pcr_recording.session,owner,account,capture_id)
    manifest=session["manifest"]
    if manifest["owner"]!=owner or manifest["account"]!=account:
        raise store.ResearchError("Recorder manifest scope mismatch")
    contracts=[Contract(**c) for c in manifest["contracts"]]
    if not 1<=len(contracts)<=32 or len({c.token for c in contracts})!=len(contracts):
        raise store.ResearchError("Invalid enrolled universe")
    for c in contracts:
        validate_contract(c)
        if c.account!=account:
            raise store.ResearchError("Enrolled contract account mismatch")
    if set(rules_by_token)-{c.token for c in contracts}:
        raise store.ResearchError("Rules outside enrolled universe")
    rows=[]
    blocker=None
    if session["state"]!="stopped":
        blocker="Recording is not normally stopped"
    else:
        try:
            rows=await asyncio.to_thread(pcr_stream_archive.read_capture,owner,account,capture_id)
        except store.ResearchError as exc:
            blocker=str(exc)
    data_hash=hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest() if blocker is None else None
    replies=[]
    for c in contracts:
        r=rules_by_token.get(c.token)
        result={"version":"pcr-scalp-archive-outcome-v1","qualified":False,"live_entry_authorized":False,
                "actual_net_pnl":None,"status":"wait","reason":blocker,"decision":None,
                "replay":None,"signal":None,"exchange_sequence_verified":False,"performance_verified":False}
        rule_data=None
        try:
            validate_rules(r)
            rule_data=asdict(r)
        except EconomicsError as exc:
            if blocker is None:
                result["reason"]=str(exc)
        if blocker is None and rule_data is not None:
            try:
                ticks=scalp_ticks(rows,contract=c,stock_tokens=dict(manifest["stock_tokens"]),
                                  capture_id=capture_id,max_lag_ms=r.max_source_lag_ms)
                if len(ticks)<3:
                    raise EconomicsError("Insufficient aligned option observations")
                decision=discover(ticks[:3],rules=r,session_allowed=session_allowed)
                result.update(decision=decision,status=decision["status"],reason=decision["reason"])
                if decision["status"]=="candidate":
                    t=ticks[2]
                    result["signal"]={"source_ms":t.source_ms,"callback_ms":t.receipt_ms,"spot":t.spot,
                                      "bid":t.bid,"ask":t.ask,"entry_cap":decision["entry_cap"],
                                      "quantity":decision["quantity"]}
                    from app.services.pcr_scalp_observation import evidence
                    result["signal"]["evidence"]=evidence(ticks,decision)
                    result["reason"]="Insufficient later observations for replay"
                    if len(ticks)>=5:
                        replay=evaluate(ticks,rules=r,session_allowed=session_allowed)
                        result.update(replay=replay,reason=replay["reason"])
            except EconomicsError as exc:
                result["reason"]=str(exc)
                if result["status"]=="candidate" and result["signal"] is None:
                    raise store.ResearchError("Candidate signal evidence could not be constructed") from exc
        request={"account_id":account,"underlying":c.underlying,"exchange":c.venue,"expiry":c.expiry,
                 "mode":"stock_stream","contract":asdict(c),"capture_id":capture_id,
                 "capture_digest":data_hash,"rules":rule_data,"recording_state":session["state"],
                 "window_policy":"first_three_then_later"}
        replies.append({"account_id":account,"underlying":c.underlying,"exchange":c.venue,
                        "request":request,"later_snapshot_ids":[],"result":result})
    if (await asyncio.wait_for(authorize_read(owner,account,capture_id),5) is not True
            or await asyncio.wait_for(authorize_publish(owner,account,capture_id),5) is not True):
        raise store.ResearchError("Research publication authorization changed")
    saved=await asyncio.to_thread(ledger.publish_scalp_batch,owner,account,replies,**({"guard":publication_guard} if publication_guard is not None else {}))
    return {"account_id":account,"capture_id":capture_id,"qualified":False,"market_wide":False,
            "enrolled":len(contracts),"saved":saved}
