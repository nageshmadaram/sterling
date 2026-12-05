"""Trusted archive adapters for contextual intraday, BTST and expiry research.

No HTTP caller can assert external context, calendar or publication permission.
The authority and context providers remain deployment prerequisites. Missing
receipt evidence is never replaced by a source timestamp.
"""
import asyncio
from dataclasses import asdict, is_dataclass
from datetime import date
import hashlib
import json

from app.engines.pcr import intraday_research as intraday, btst_research as btst, expiry_research as expiry
from app.engines.pcr import recorder
from app.engines.pcr.sampled_replay import ReplayError
from app.services import research_workspace as store, pcr_opportunity_ledger as ledger

MODES={"continuation","breakout","reversal","btst","directional","dual","hero_zero"}


def dataset(owner,account,underlying,exchange,start_ms,end_ms):
    store.symbol(underlying)
    if (exchange not in ("NFO","BFO") or not btst.timestamp(start_ms) or not btst.timestamp(end_ms)
            or not 0<end_ms-start_ms<=8*86400000):
        raise store.ResearchError("Invalid bounded contextual archive range")
    with store.connection() as conn:
        rows=conn.execute("""SELECT id,asof,payload FROM research_snapshots
            WHERE owner=? AND account=? AND symbol=? AND exchange=? AND kind='chain'
            AND asof>=? AND asof<=? ORDER BY asof,id LIMIT 121""",
            (owner,account,underlying,exchange,start_ms,end_ms)).fetchall()
        if len(rows)>120:
            raise store.ResearchError("Contextual study exceeds 120 captures; no truncation")
        result=[]
        for row in rows:
            if hashlib.sha256(row["payload"].encode()).hexdigest()!=row["id"]:
                raise store.ResearchError("Archive content identity mismatch")
            f=json.loads(row["payload"])
            if (f.get("provider"),f.get("kind"),f.get("underlying"),f.get("exchange"),f.get("asof_ms"))!=(
                    "kite","chain",underlying,exchange,row["asof"]):
                raise store.ResearchError("Archive scope mismatch")
            result.append((row["id"],f,recorder.get_receipt(conn,owner,account,row["id"])))
        return result


async def evaluate_and_publish(owner,account,*,underlying,exchange,expiry_date,mode,start_ms,end_ms,
                               authorize,load_context,rules,session_allowed,
                               plan=None,scenarios=(),next_session=None,calendar_allows=None):
    """One preselected bounded range, first three captures are the decision.

    load_context is a trusted server callback returning typed context/valuation
    evidence for the decision only. No real provider is installed by this file.
    Intraday retains the original fixed-ATM hypothesis, not capped optimization.
    """
    if (mode not in MODES or not callable(authorize) or not callable(load_context)
            or not callable(session_allowed)):
        raise store.ResearchError("Trusted contextual research policy required")
    try:
        if date.fromisoformat(expiry_date).isoformat()!=expiry_date:
            raise ValueError()
    except (ValueError,TypeError):
        raise store.ResearchError("Exact expiry required") from None
    scope=(owner,account,underlying,exchange,mode)
    if await asyncio.wait_for(authorize(*scope),5) is not True:
        raise store.ResearchError("Contextual publication authorization required")
    if mode in ("continuation","breakout","reversal"):
        intraday.validate(rules)
    elif mode=="btst":
        btst.validate_rules(rules)
        if not isinstance(plan,btst.SessionPlan) or not callable(next_session):
            raise store.ResearchError("Explicit BTST session policy required")
    else:
        expiry.validate(rules,mode)
        if not isinstance(plan,expiry.Plan) or plan.expiry!=expiry_date or not callable(calendar_allows):
            raise store.ResearchError("Explicit expiry calendar policy required")
    data=await asyncio.to_thread(dataset,owner,account,underlying,exchange,start_ms,end_ms)
    frames=[f for _,f,_ in data]
    receipts=[r for _,_,r in data]
    result={"version":"pcr-contextual-archive-outcome-v1","qualified":False,"live_entry_authorized":False,
            "actual_net_pnl":None,"status":"wait","reason":"Insufficient decision captures","decision":None,
            "outcome":None,"performance_verified":False,"receipt_causality_verified":False,
            "context_authority_verified":False}
    evidence=None
    if len(frames)>=3:
        try:
            if any(y["asof_ms"]<=x["asof_ms"] for x,y in zip(frames,frames[1:])):
                raise ReplayError("Ambiguous or regressing capture chronology")
            # ready_ms includes normalization. Not the wire arrival clock.
            if any(not r or not btst.timestamp(r.get("ready_ms")) for r in receipts[:3]):
                raise ReplayError("Stored decision availability evidence missing")
            decision_times=[r["ready_ms"] for r in receipts[:3]]
            if any(t<f["asof_ms"] for t,f in zip(decision_times,frames[:3])) or any(y<=x for x,y in zip(decision_times,decision_times[1:])):
                raise ReplayError("Decision availability chronology failed")
            available=decision_times[-1]
            evidence=await asyncio.wait_for(load_context(*scope,expiry_date,available),5)
            expected={"market_context"} if mode in ("continuation","breakout","reversal") else {"daily","valuation"} if mode=="btst" else {"valuations"}
            if not isinstance(evidence,dict) or set(evidence)!=expected:
                evidence=None
                raise ReplayError("Trusted contextual evidence unavailable")
            if mode in ("continuation","breakout","reversal"):
                m=evidence.get("market_context")
                d=intraday.discover(frames[:3],mode=mode,expiry=expiry_date,rules=rules,
                                    market_context=m,session_allowed=session_allowed)
                result.update(decision=d,status=d["status"],reason=d["reason"])
                # Existing intraday replay is not price capped and does not use
                # availability for entry/exit. Publish decision only until a
                # contextual capped receipt-aware replay is implemented.
                if d["status"]=="candidate":
                    result["reason"]="Contextual decision only; capped replay unavailable"
            else:
                if any(not r or not btst.timestamp(r.get("ready_ms")) for r in receipts):
                    raise ReplayError("Stored availability evidence missing in capture range")
                times=[r["ready_ms"] for r in receipts]
                if any(t<f["asof_ms"] for t,f in zip(times,frames)) or any(y<=x for x,y in zip(times,times[1:])):
                    raise ReplayError("Capture availability chronology failed")
                obs=[btst.Observation(f,t) for f,t in zip(frames,times)]
                if mode=="btst":
                    kwargs=dict(expiry=expiry_date,rules=rules,plan=plan,daily=evidence.get("daily"),
                                valuation=evidence.get("valuation"),scenarios=scenarios,
                                next_session=next_session,session_allowed=session_allowed)
                    engine=btst
                else:
                    kwargs=dict(mode=mode,rules=rules,plan=plan,valuations=evidence.get("valuations"),
                                scenarios=scenarios,calendar_allows=calendar_allows,session_allowed=session_allowed)
                    engine=expiry
                d=engine.discover(obs[:3],**kwargs)
                result.update(decision=d,status=d["status"],reason=d["reason"])
                if d["status"]=="candidate":
                    result["reason"]="Insufficient later observations"
                    if len(obs)>=5:
                        outcome=engine.evaluate(obs,**kwargs)
                        result.update(outcome=outcome,reason=outcome["reason"])
        except ReplayError as exc:
            result["reason"]=str(exc)
    def serialize(x):
        if x is None:return None
        if isinstance(x,(list,tuple)):return [serialize(v) for v in x]
        if isinstance(x,dict):return {k:serialize(v) for k,v in x.items()}
        if is_dataclass(x):return asdict(x)
        raise store.ResearchError("Unsupported trusted context evidence")
    request={"account_id":account,"underlying":underlying,"exchange":exchange,"expiry":expiry_date,
             "mode":mode,"start_ms":start_ms,"end_ms":end_ms,"rules":asdict(rules),
             "plan":serialize(plan),"scenarios":serialize(scenarios),"context":serialize(evidence),
             "decision_ids":[i for i,_,_ in data[:3]],
             "receipt_evidence":[{"id":i,"receipt":r} for i,_,r in data]}
    reply={"account_id":account,"underlying":underlying,"exchange":exchange,"request":request,
           "later_snapshot_ids":[i for i,_,_ in data[3:]],"result":result}
    if await asyncio.wait_for(authorize(*scope),5) is not True:
        raise store.ResearchError("Contextual publication authorization changed")
    return await asyncio.to_thread(ledger.publish_contextual,owner,account,reply)
