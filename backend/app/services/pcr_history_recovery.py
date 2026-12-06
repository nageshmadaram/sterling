"""Explicit retrospective continuation decisions from owned saved REST receipts.

Current approved rules are evaluated retrospectively, not asserted to have been
in force then. No broker requests, no guessed observations, no simulated fills,
no live authorization. Fixed nonoverlapping same-session triplets.
"""
from dataclasses import fields
import hashlib
import json
from types import SimpleNamespace

from app.engines.pcr.sampled_replay import day, ReplayError
from app.engines.pcr.strike_comparison import Rules
from app.engines.pcr.execution_economics import planning_levels, EconomicsError
from app.services import research_workspace as store, pcr_foreground_monitor as monitor
from app.services import pcr_opportunity_ledger as ledger, pcr_scan_history as history, pcr_card_intelligence
from app.services.pcr_durable_recorder import _storage

MAX_INPUTS=240
MAX_WINDOWS=40
POLICY="current_approved_rules_retroactive_nonoverlapping_v1"


def receipt_valid(record):
    r=record.get("receipt")
    return (isinstance(r,dict) and all(type(r.get(k)) is int and r[k]>0 for k in
            ("requested_ms","payload_available_ms","ready_ms","persisted_ms"))
            and r["requested_ms"]<=r["payload_available_ms"]<=r["ready_ms"]<=r["persisted_ms"]
            and record["asof_ms"]<=r["ready_ms"])


def triplets(chains):
    groups=[]
    tail=[]
    for item in chains:
        if tail and day(tail[0]["asof_ms"])!=day(item["asof_ms"]):
            groups.append(tuple(tail));tail=[]
        tail.append(item)
        if len(tail)==3:groups.append(tuple(tail));tail=[]
    if tail:groups.append(tuple(tail))
    return groups


def curve_for(curves,available,expiry):
    # Never rank curves by payoff or signal side. Select the earliest receipt
    # after the third chain (like the current foreground acquisition).
    eligible=[r for r in curves if receipt_valid(r)
              and available<=r["receipt"]["ready_ms"]<=available+30000
              and day(r["asof_ms"])==day(available)
              and sum(c.get("expiry")==expiry for c in r["frame"].get("contracts",[]))==1]
    return min(eligible,key=lambda r:(r["receipt"]["ready_ms"],r["id"]),default=None)


def read_inputs(owner,account,scope,start,end,now):
    with store.connection() as conn:
        rows=conn.execute("""SELECT s.id,s.kind,s.asof,s.payload,r.requested_ms,r.payload_available_ms,r.ready_ms,r.persisted_ms
            FROM research_snapshots s LEFT JOIN pcr_capture_receipts r
            ON s.owner=r.owner AND s.account=r.account AND s.id=r.id
            WHERE s.owner=? AND s.account=? AND s.symbol=? AND s.exchange=? AND s.kind IN ('chain','curve')
            AND s.asof>=? AND s.asof<? AND s.asof<=? ORDER BY s.asof,s.id LIMIT ?""",
            (owner,account,*scope,start,end,now,MAX_INPUTS+1)).fetchall()
        if len(rows)>MAX_INPUTS:raise store.ResearchError("Recovery range exceeds bounded inputs; choose a narrower period")
        result=[]
        for x in rows:
            if hashlib.sha256(x["payload"].encode()).hexdigest()!=x["id"]:
                raise store.ResearchError("Stored recovery input checksum mismatch")
            f=json.loads(x["payload"])
            if (f.get("underlying"),f.get("exchange"),f.get("kind"),f.get("asof_ms"))!=(*scope,x["kind"],x["asof"]):
                raise store.ResearchError("Stored recovery input scope mismatch")
            receipt={k:x[k] for k in ("requested_ms","payload_available_ms","ready_ms","persisted_ms")}
            if type(receipt["persisted_ms"]) is not int or receipt["persisted_ms"]>now:
                receipt=None
            result.append(dict(id=x["id"],kind=x["kind"],asof_ms=x["asof"],frame=f,receipt=receipt))
        return result


def decision_payload(account,plan,group,curve,available,decision):
    scope={k:getattr(plan,k) for k in ("underlying","exchange","expiry","mode")}
    plan_raw=plan.model_dump_json(exclude={"monitor_id"})
    plan_hash=hashlib.sha256(plan_raw.encode()).hexdigest()
    evidence=[*group,*([curve] if curve else [])]
    identity=hashlib.sha256(json.dumps([plan_hash,[r["id"] for r in evidence]],separators=(",",":")).encode()).hexdigest()
    # Reuse strict compact-card validation, then replace transient metadata
    # with explicit retrospective provenance. Never store a fictional job ID.
    payload=history.build_payload(account,job_id=identity[:32],ordinal=1,plan_hash=plan_hash,scope=scope,
        result={**scope,"account_id":account,"observations":3,"qualified":False,"live_entry_authorized":False,
                "retention":"transient_memory_only","evaluated_ms":available,"result":decision})
    payload["subtype"]="historical_reconstruction"
    req=payload["reply"]["request"]
    req.pop("job_id");req.pop("evaluation_ordinal")
    req.update(reconstruction_id=identity,policy=POLICY,decision_ids=[r["id"] for r in group],
               curve_id=curve["id"] if curve else None,receipt_evidence=[{"id":r["id"],"receipt":r["receipt"]} for r in evidence],
               forward_method=plan.forward_method,rules=json.loads(plan_raw))
    payload["reply"]["result"]["version"]="pcr-historical-reconstruction-v1"
    return payload


def recover(owner,account,grant,plans,current,guard,*,start,end,now,allowed):
    if (not all(type(x) is int for x in (start,end,now)) or not 0<start<end
            or end-start>15*86400000 or end>((now+19800000)//86400000+1)*86400000-19800000
            or start>now or not callable(guard) or not callable(allowed)
            or not history.valid_policy(grant.get("signal_history")) or current()!=grant):
        raise store.ResearchError("Explicit bounded recovery range and approved retention required")
    selected=[p for p in plans if p.mode=="continuation" and p.account_id==account
              and p.secondary is None and p.lifecycle is None and p.monitor_id is None and p.btst is None
              and type(p.scenario_seconds) is int and 1<=p.scenario_seconds<=600
              and (p.planning_stop_rupees is None or p.cost_rupees<p.planning_stop_rupees<=p.loss_budget)]
    if not selected:raise store.ResearchError("No approved continuation plan available for historical recovery")
    if len({(p.underlying,p.exchange,p.expiry) for p in selected})!=len(selected):
        raise store.ResearchError("Duplicate recovery plan scope")
    payloads=[];windows=skipped=unpaired=inputs=0
    cache={}
    for p in selected:
        if current()!=grant:raise store.ResearchError("Recovery authorization changed")
        scope=(p.underlying,p.exchange)
        if scope not in cache:
            cache[scope]=read_inputs(owner,account,scope,start,end,now)
            inputs+=len(cache[scope])
            if inputs>MAX_INPUTS:raise store.ResearchError("Recovery input budget exceeded; narrow the date range")
        items=cache[scope]
        # Do not bridge missing or wrong-expiry observations by silently filtering.
        for group in triplets([r for r in items if r["kind"]=="chain"]):
            if len(group)<3:unpaired+=len(group);continue
            windows+=1
            if windows>MAX_WINDOWS:raise store.ResearchError("Recovery window budget exceeded; narrow the date range")
            if not all(receipt_valid(r) for r in group):
                skipped+=1;continue
            times=[r["receipt"]["ready_ms"] for r in group]
            if not all(0<b-a<=180000 for a,b in zip(times,times[1:])):
                skipped+=1;continue
            available=times[-1]
            curve=None
            if p.forward_method=="futures":
                curve=curve_for([r for r in items if r["kind"]=="curve"],available,p.expiry)
                if curve is None:skipped+=1;continue
                available=curve["receipt"]["ready_ms"]
            if not start<=available<end or available>=p.expiry_ms or not allowed(available,p.exchange):
                skipped+=1;continue
            try:
                for record in group:
                    monitor.check_frame(record["frame"],SimpleNamespace(**record["receipt"]),scope,p.expiry,
                                        record["receipt"]["ready_ms"],allowed)
                rules=Rules(**{f.name:available+p.scenario_seconds*1000 if f.name=="scenario_ms" else getattr(p,f.name)
                               for f in fields(Rules)})
                decision=monitor.evaluate([r["frame"] for r in group],curve["frame"] if curve else None,
                    expiry=p.expiry,rules=rules,now=available,min_spot_bps=p.min_spot_bps,min_imbalance=p.min_imbalance,
                    session_allowed=allowed,forward_method=p.forward_method,mode="continuation")
                if decision["status"]=="candidate":
                    c=decision["card"]
                    try:
                        c["intelligence"]=pcr_card_intelligence.build([r["frame"] for r in group],c,session_allowed=allowed)
                    except ReplayError:
                        c["intelligence"]=None
                    try:
                        c["planning"]=planning_levels(debit=c["debit"],size=c["quantity"],round_trip_cost=p.cost_rupees,
                            target_rupees=p.target_rupees,stop_rupees=p.planning_stop_rupees,overnight=False)
                        if p.planning_stop_rupees is not None and c["planning"]["stop_reference"] is None:
                            raise EconomicsError("Configured stop reference unavailable")
                    except EconomicsError as exc:
                        decision={"status":"wait","card":None,"reason":str(exc)}
                payload=decision_payload(account,p,group,curve,available,decision)
                if len(json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode())>history.MAX_AUTOMATIC_RECORD:
                    raise ValueError("Recovery record budget exceeded")
            except (ReplayError,EconomicsError,ValueError,KeyError,TypeError):
                skipped+=1;continue
            payloads.append(payload)
    if payloads:
        history.preflight(owner,account,grant,current,guard,len(payloads))
        with store.connection() as conn:
            for payload in payloads:
                if current()!=grant:raise store.ResearchError("Recovery authorization changed")
                guard(conn);_storage(conn,grant["signal_history"])
                ledger._persist(conn,owner,account,payload)
    candidates=sum(p["status"]=="candidate" for p in payloads)
    return {"account_id":account,"policy":POLICY,"from_ms":start,"until_ms":end,"input_records":inputs,
            "windows":windows,"skipped_windows":skipped,"unpaired_captures":unpaired,
            "retained_decisions":len(payloads),"candidates":candidates,"wait":len(payloads)-candidates,
            "live_entry_authorized":False,"performance_verified":False}
