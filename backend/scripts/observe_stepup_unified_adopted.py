"""Observe a provisionally adopted Unified paper lane on the armed capture.

Run under the exact pinned capture interpreter/source; no broker requests.
The original capture stays unchanged. Missing alternate held contracts remain
missing. No order placement or live authorization. Output is sampled evidence.
"""
import argparse
from datetime import datetime,time,timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time as monotonic

# The managed wrapper supplies PYTHONPATH pointing at the original pin.
from scripts.run_stepup_unified_research import make_session,source_commit,clock,digest
from app.services.stepup_unified_attribution import OVERLAYS
from zoneinfo import ZoneInfo
IST=ZoneInfo("Asia/Kolkata")
SCHEMA="stepup-unified-adopted-observer-v1"
MAX_FRAME=32*1024*1024
RESERVE=2*1024**3
HEARTBEAT_SECONDS=5
STALE_SECONDS=30

def canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def adopted_settings(plan,manifest):
    if (plan.get("schema")!="stepup-unified-frozen-ablation-v1"
            or plan.get("research_only") is not True or plan.get("live_execution") is not False
            or manifest.get("schema")!="stepup-unified-original-ticker-v1"
            or manifest.get("live_execution") is not False
            or plan["source_commit"]!=manifest["source_commit"] or plan["day"]!=manifest["day"]
            or canonical(plan["baseline"])!=canonical(manifest["settings"])
            or clock(plan["frozen_at"])>=clock(manifest["master_received"])
            or set(plan["overlays"])!=OVERLAYS):
        raise ValueError("frozen original capture identity mismatch")
    if any(plan["baseline"]["friction"].get(k) is not None for k in OVERLAYS):
        raise ValueError("baseline overlays must be disabled")
    return {**plan["baseline"],"friction":{**plan["baseline"]["friction"],**plan["overlays"]}}

def card_path(p,exists=True):
    p=Path(p)
    card=Path(os.environ["STERLING_CARD"])
    if not p.is_absolute() or p.resolve()!=p or not p.is_relative_to(card):
        raise ValueError("canonical SD path required")
    if exists and not p.exists():
        raise ValueError("required SD path missing")
    a=p
    while not a.exists():
        a=a.parent
    if a.stat().st_dev!=card.stat().st_dev or not card.is_mount():
        raise ValueError("SD mount unavailable")
    return p

def capture_candidate(root,day,scope):
    if not re.fullmatch(r"[a-f0-9]{24}",scope):
        raise ValueError("invalid account scope")
    parent=card_path(root/scope/day,False)
    paths=[parent/"capture",parent/"preopen-retry"/"capture"]
    available=[]
    for p in paths:
        card_path(p,False)
        if (p/"frames.jsonl").exists():
            frames=card_path(p/"frames.jsonl")
            if frames.stat().st_size:
                available.append(p)
    if len(available)>1:
        raise ValueError("ambiguous observed capture attempts")
    return available[0] if available else None

def process(session,rec,sequence,last,known):
    if rec["sequence"]!=sequence:
        raise ValueError("noncontiguous observed sequence")
    u0,u1,o0,o1=(clock(rec[k]) for k in ("underlying_started","underlying_received","option_started","option_received"))
    if not known<=u0<=u1<=o0<=o1 or (last is not None and u0<last):
        raise ValueError("noncausal recorded receipt")
    usable=(u1-u0).total_seconds()<=10
    if rec["underlying_usable"] is not usable:
        raise ValueError("recorded underlying usability mismatch")
    recorded=rec["requested_options"]
    if not isinstance(recorded,list) or len(recorded)!=len(set(recorded)):
        raise ValueError("invalid recorded contract identity")
    required=session.observe_underlyings(rec["underlyings"] if usable else {},u1,**rec["underlying_ticker"])
    quotes={k:v for k,v in rec["options"].items() if k in recorded}
    session.receive_options(quotes,o0,o1,**rec["option_ticker"])
    return o1,len(set(required)-set(recorded))

def snapshot(session):
    return {name:dict(closed_trades=len(lane.trades),closed_net=lane.net,
                      open_positions=len(lane.positions),pending_entries=len(lane.pending),
                      pending_exits=sum(p.exit_reason is not None for p in lane.positions.values()),
                      missing_mark_frames=lane.missing_mark_frames,
                      observed_mark_drawdown=lane.mark_drawdown if lane.mark_frames else None,
                      entry_rejections={k:dict(v) for k,v in lane.entry_rejections.items()})
            for name,lane in session.lanes.items()}

def heartbeat(doc,now):
    """Refresh clock evidence only; never advance simulated strategy state."""
    result={**doc,"status_checked_at":now.isoformat()}
    last=doc.get("last_receipt")
    if last is None:
        result["observer_lag_seconds"]=None
        result["state"]="WAITING_FOR_CAPTURE"
    else:
        lag=max(0.,(now-clock(last)).total_seconds())
        result["observer_lag_seconds"]=lag
        result["state"]="STALE_INPUT" if lag>STALE_SECONDS else "OBSERVING"
    return result

def atomic_status(out,doc):
    if shutil.disk_usage(out).free<RESERVE+1024**2:
        raise ValueError("observer SD reserve reached")
    tmp=out/".status.tmp"
    with tmp.open("x",encoding="utf-8") as f:
        f.write(canonical(doc).decode()+"\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,out/"status.json")

def observe(config,plan,plan_hash,out):
    if config.get("authorized") is not True or config.get("signal_source","original")!="original":
        raise ValueError("authorized original research capture required")
    if source_commit()!=plan["source_commit"] or config["source_commit"]!=plan["source_commit"]:
        raise ValueError("exact research source mismatch")
    day=plan["day"]
    d=datetime.fromisoformat(day).date()
    now=datetime.now(IST)
    if d!=now.date() or not time(8,45)<=now.time()<time(15,30):
        raise ValueError("start observer on the scheduled market session")
    root=card_path(config["research_root"])
    scope=config["account_scope"]
    deadline=datetime.combine(d,time(9,30),tzinfo=IST)
    end=datetime.combine(d,time(15,35),tzinfo=IST)
    cap=None
    status=dict(schema=SCHEMA,day=day,source_commit=plan["source_commit"],plan_sha256=plan_hash,
                frames=0,last_receipt=None,unobserved_alternative_contract_requests=0,
                policies={},paper_only=True,actionable=False,live_execution=False)
    next_heartbeat=0.
    def publish_status(force=False):
        nonlocal next_heartbeat
        if force or monotonic.monotonic()>=next_heartbeat:
            current=heartbeat(status,datetime.now(IST))
            atomic_status(out,current)
            next_heartbeat=monotonic.monotonic()+HEARTBEAT_SECONDS
            return current
        return None
    while cap is None and datetime.now(IST)<deadline:
        publish_status()
        cap=capture_candidate(root,day,scope)
        if cap is None:
            monotonic.sleep(2)
    if cap is None:
        raise ValueError("no observed baseline capture before observer deadline")
    manifest_path=card_path(cap/"manifest.json")
    master_path=card_path(cap/"master.json")
    manifest_hash=digest(manifest_path)
    manifest=read(manifest_path)
    if manifest["account_scope"]!=scope or digest(master_path)!=manifest["master_sha256"]:
        raise ValueError("capture scope or master digest mismatch")
    settings=adopted_settings(plan,manifest)
    session,_=make_session({**manifest,"settings":settings},read(master_path))
    # Keep only Unified capital/cost lanes; never alter other policy positions.
    session.lanes={k:v for k,v in session.lanes.items() if k=="unified" or k.startswith("unified@")}
    if not session.lanes:
        raise ValueError("missing Unified lane")
    frames_path=card_path(cap/"frames.jsonl")
    last=None
    missing=0
    n=0
    known=clock(manifest["master_received"])
    hash_frames=sha256()
    complete=False
    with frames_path.open("rb") as f:
        inode=os.fstat(f.fileno())
        while datetime.now(IST)<end:
            card_path(frames_path)
            st=frames_path.stat()
            if (st.st_dev,st.st_ino)!=(inode.st_dev,inode.st_ino) or st.st_size<f.tell():
                raise ValueError("capture replaced or truncated")
            offset=f.tell()
            raw=f.readline(MAX_FRAME+1)
            if len(raw)>MAX_FRAME:
                raise ValueError("capture frame exceeds observer bound")
            if raw and raw.endswith(b"\n"):
                last,unseen=process(session,json.loads(raw),n+1,last,known)
                n+=1
                missing+=unseen
                hash_frames.update(raw)
                status.update(frames=n,last_receipt=last.isoformat(),
                              unobserved_alternative_contract_requests=missing,policies=snapshot(session))
                current=publish_status(force=True)
                if n==1 or n%20==0:
                    print(json.dumps(current,allow_nan=False),flush=True)
                continue
            f.seek(offset)
            publish_status()
            report_path=cap/"report.json"
            if not raw and report_path.exists():
                try:
                    report=read(card_path(report_path))
                except json.JSONDecodeError:
                    monotonic.sleep(1)
                    continue
                if (report.get("capture_completed") is not True or report.get("frames")!=n
                        or report.get("frames_sha256")!=hash_frames.hexdigest()
                        or report.get("manifest_sha256")!=manifest_hash):
                    raise ValueError("completed baseline report does not match observed frames")
                complete=True
                break
            monotonic.sleep(1)
    if not n:
        raise ValueError("no complete observation")
    if (digest(manifest_path)!=manifest_hash or digest(master_path)!=manifest["master_sha256"]
            or source_commit()!=plan["source_commit"]):
        raise ValueError("capture identity changed")
    if shutil.disk_usage(out).free<RESERVE+1024**2:
        raise ValueError("observer SD reserve reached before finalization")
    result=session.finish()
    result.update(observer_schema=SCHEMA,plan_sha256=plan_hash,baseline_manifest_sha256=manifest_hash,
                  observed_frames_sha256=hash_frames.hexdigest(),
                  original_capture_completed=complete,
                  unobserved_alternative_contract_requests=missing,
                  qualification="Combined adopted Unified paper hypothesis; no additional quote requests, actual fills, or promotion claim.")
    encoded=canonical(result)+b"\n"
    if shutil.disk_usage(out).free<RESERVE+len(encoded)+1024**2:
        raise ValueError("observer SD reserve insufficient for final report")
    with (out/"report.json").open("xb") as f:
        f.write(encoded)
        f.flush()
        os.fsync(f.fileno())
    final=heartbeat(status,datetime.now(IST))
    final.update(state="CAPTURE_OBSERVED" if complete else "PARTIAL_ONLY",
                 policies=snapshot(session))
    atomic_status(out,final)
    print("UNIFIED_ADOPTED_OBSERVER="+("COMPLETE" if complete else "PARTIAL_ONLY"),flush=True)
    return complete

def main():
    os.umask(0o077)
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--plan-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    config=read(card_path(a.config))
    plan_path=card_path(a.plan)
    if digest(plan_path)!=a.plan_sha256:
        raise ValueError("frozen plan digest mismatch")
    plan=read(plan_path)
    if digest(plan_path)!=a.plan_sha256:
        raise ValueError("frozen plan changed")
    out=card_path(a.output,False)
    if out.parent.stat().st_uid!=os.getuid() or out.parent.stat().st_mode&0o077:
        raise ValueError("private output parent required")
    if out.is_relative_to(Path(config["research_root"])):
        raise ValueError("observer output must be separate from source capture")
    out.mkdir(mode=0o700,exist_ok=False)
    try:
        ok=observe(config,plan,a.plan_sha256,out)
    except Exception as exc:
        # Keep any prior observations; never leave a stale successful status.
        (out/".status.tmp").unlink(missing_ok=True)
        previous=read(out/"status.json") if (out/"status.json").exists() else {}
        reason_code={
            "no observed baseline capture before observer deadline":"BASELINE_CAPTURE_ABSENT",
            "no complete observation":"NO_COMPLETE_OBSERVATION",
            "exact research source mismatch":"SOURCE_PIN_MISMATCH",
            "capture scope or master digest mismatch":"CAPTURE_IDENTITY_MISMATCH",
            "capture replaced or truncated":"CAPTURE_REPLACED_OR_TRUNCATED",
            "observer SD reserve reached":"STORAGE_RESERVE_REACHED",
        }.get(str(exc),"OBSERVER_FAILURE_REVIEW_LOCAL_LOG")
        atomic_status(out,dict(previous,schema=SCHEMA,state="FAILED",reason=type(exc).__name__,reason_code=reason_code,
                              status_checked_at=datetime.now(IST).isoformat(),
                              paper_only=True,actionable=False,live_execution=False))
        raise
    if not ok:
        raise SystemExit(2)

if __name__=="__main__":
    main()
