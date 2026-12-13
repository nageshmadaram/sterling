"""Account-scoped adopted Unified signal lifecycle. No order APIs.

Uses the same prospective paper protection engine for manual signal entry/exit
alerts, not broker positions. The original underlying ledger remains intact.
Private operator settings must exist; missing or invalid config fails closed.
"""
from datetime import datetime,time
from hashlib import sha256
import json,os,re,stat
from zoneinfo import ZoneInfo
from app.core.state_paths import state_path
from app.services.stepup_unified_portfolio import Limits
from app.services.stepup_unified_paper import PaperLane
from app.services.stepup_unified_premium_entry import PremiumEntryBook
from app.services.stepup_unified_options import index_master,select_contract,preview
from app.services.stepup_unified_correlation import aligned_correlation
from app.services.stepup_dynamic_book import ms
from app.services.stepup_unified_attribution import OVERLAYS

IST=ZoneInfo("Asia/Kolkata")
SCHEMA="stepup-unified-manual-signals-v1"
MAX_CONFIG=128*1024

def config_for(scope):
    if not re.fullmatch(r"[a-f0-9]{24}",scope):
        raise ValueError("invalid scope")
    root=state_path("data")
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        nxt=os.open("stepup-unified-manual",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
        os.close(fd);fd=nxt
        child=os.open(scope+".json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(child,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_CONFIG:
                raise ValueError("private settings required")
            raw=f.read(MAX_CONFIG+1)
        if len(raw)>MAX_CONFIG:
            raise ValueError("oversized config")
        doc=json.loads(raw)
        if doc.get("schema")!=SCHEMA or doc.get("account_scope")!=scope or doc.get("live_execution") is not False:
            raise ValueError("wrong settings identity")
        settings=doc["settings"]
        return settings,sha256(raw).hexdigest()
    finally:
        os.close(fd)

def build(settings):
    friction=dict(settings["friction"])
    if any(friction.get(k) is None for k in OVERLAYS):
        raise ValueError("all adopted overlays required")
    entry=PremiumEntryBook(friction.pop("premium_entry_filter"))
    scenarios=friction.pop("slippage_scenarios",None)
    # Manual signal board has exactly one reference cost lane. Use the
    # highest already-configured scenario when the research has several.
    if scenarios is not None:
        if "slippage_bps" in friction or not isinstance(scenarios,list) or not scenarios or any(type(v) not in (int,float) or not 0<=v<=100 for v in scenarios):
            raise ValueError("invalid cost scenarios")
        friction["slippage_bps"]=max(scenarios)
    return entry,PaperLane("unified",Limits(**settings["limits"]),**friction)

def empty(reason):
    return dict(schema=SCHEMA,state=reason,positions=[],recent_events=[],candidate_gates=[],
                live_execution=False,broker_positions=False,profitability_verified=False)

def unavailable(state,reason):
    """Retain prior signal evidence, never label it current."""
    prior=state.get("manual_unified",{}).get("report",{})
    return {**empty(reason),"positions":prior.get("positions",[]),
            "recent_events":prior.get("recent_events",[]),
            "last_observed_at":prior.get("received_at",prior.get("last_observed_at"))}

def report(lane,gates,receipt):
    positions=[]
    for p in lane.positions.values():
        c=p.intent.contract
        positions.append(dict(key=p.intent.key,contract=c["key"],side=c["side"],quantity=c["lot_size"],
                              entry_proxy=p.premium,entry_at=p.entry_at,stop_net_inr=p.premium_guard.stop_net_inr,
                              initial_risk_inr=p.premium_guard.risk_inr,stage=p.premium_guard.stage,
                              peak_net_inr=p.premium_guard.peak_net_inr,exit_reason=p.exit_reason,
                              target_extension=p.target_extension.evidence() if p.target_extension else None))
    events=[e for e in lane.events if e["kind"] in ("ENTRY_INTENT","PAPER_OPEN","EXIT_INTENT","PAPER_CLOSED","ENTRY_CANCELLED","TARGET_EXTENDED")][-30:]
    return dict(schema=SCHEMA,state="OBSERVED",received_at=receipt.isoformat(),positions=positions,
                recent_events=events,candidate_gates=gates,slippage_bps=lane.slippage_bps,
                session_halted=lane.session_halted,closed_net=lane.net,missing_mark_frames=lane.missing_mark_frames,
                live_execution=False,broker_positions=False,profitability_verified=False)

def prepare(state,scope):
    try:
        settings,revision=config_for(scope)
    except (OSError,ValueError,TypeError,KeyError):
        return None,"ADOPTED_CONFIG_UNAVAILABLE"
    current=state.get("manual_unified")
    if current is not None:
        if current["revision"]!=revision:
            current["blocked"]=True
        if current.get("blocked"):
            return None,"ADOPTED_LIFECYCLE_BLOCKED"
        return current,None
    try:
        entry,lane=build(settings)
    except (ValueError,TypeError,KeyError):
        return None,"ADOPTED_CONFIG_INVALID"
    current=dict(revision=revision,entry=entry,lane=lane,at=-1,report=empty("AWAITING_OPTION_EVIDENCE"))
    state["manual_unified"]=current
    return current,None

def select_frame(choices,catalog,master,day,segments,lane):
    idx=index_master(master)
    selected={r["key"]:select_contract(catalog[r["key"]],r,idx,day,segments) for r in choices}
    required=lane.required_contracts()
    for c in selected.values():
        if c:
            if c["key"] in required and required[c["key"]]["instrument_token"]!=c["instrument_token"]:
                raise ValueError("contract identity conflict")
            required[c["key"]]=c
    return selected,required

def evaluate_frame(current,choices,checked,rows,selected,required,quotes,observed,started,receipt,book,plan,outcomes):
    entry,lane=current["entry"],current["lane"]
    observations={k:preview(c,quotes.get(k),receipt) for k,c in required.items()}
    entry.observe_frame(required,observations,receipt)
    # A later recheck may veto a candidate, never introduce a new one.
    valid={r["key"]:r for r in checked["qualified_all"]["unified"]}
    kept=[]
    for r in choices:
        latest=valid.get(r["key"])
        if latest and latest["transitions"]==r["transitions"] and latest["direction"]==r["direction"]:
            kept.append(latest)
    keys={r["key"] for r in kept}
    raw=[r for r in checked["raw_watches"] if r["key"] in keys]
    # An existing pending intent cannot be confirmed against a newly chosen ATM.
    invalid_pending=set()
    for intent in lane.pending.values():
        selected_contract=selected.get(intent.key)
        if (not selected_contract or selected_contract["key"]!=intent.contract["key"]
                or selected_contract["instrument_token"]!=intent.contract["instrument_token"]):
            invalid_pending.add(intent.key)
            raw=[r for r in raw if r["key"]!=intent.key]
    kept=[r for r in kept if r["key"] not in invalid_pending]
    correlation_keys={**plan["candidates"],**plan["references"]}
    def corr(a,b):
        return aligned_correlation(book,correlation_keys.get(a),correlation_keys.get(b),ms(receipt),lane.limits.min_paired_returns)
    # The original raw list supplies the authoritative decision membership.
    event_start=len(lane.events)
    lane.step(rows,{"raw_watches":raw,"lanes":{"unified":kept}},selected,quotes,observed,started,receipt,
              original_outcomes=outcomes,correlation=corr,premium_entry_gate=entry.rejection)
    frame_rejections={tuple(e["signal_id"]):e["reason"] for e in lane.events[event_start:]
                      if e["kind"] in ("ENTRY_REJECTED_OBSERVED","PORTFOLIO_REJECTED","ENTRY_CANCELLED")
                      and isinstance(e.get("reason"),str)}
    gates=[]
    for r in choices:
        c=selected.get(r["key"])
        if r["key"] not in keys:
            reason="UNDERLYING_NO_LONGER_CURRENT"
        elif r["key"] in invalid_pending:
            reason="PENDING_CONTRACT_CHANGED"
        elif not c:
            reason="NO_MATCHING_CONTRACT"
        else:
            _, economics_reason=lane.entry_check(c,quotes.get(c["key"]),receipt)
            reason=frame_rejections.get((r["economic_id"],r["transitions"])) or economics_reason or entry.rejection(c)
            if lane.session_halted:
                reason="SESSION_LOSS_LIMIT"
        gates.append(dict(key=r["key"],side="CE" if r["direction"]=="BUY" else "PE",contract=c["key"] if c else None,
                          state="WAIT" if reason else "PREMIUM_CONFIRMED",reason=reason))
    current["report"]=report(lane,gates,receipt)
    return current["report"]
