"""One-command original-source StepUp Unified ablation on real capture evidence.

This coordinator can run from a newer checkout without replaying an older tape
under changed strategy code. Every replay subprocess uses the original clean
source revision and the same frozen baseline settings. No broker calls.
"""
import argparse
from copy import deepcopy
from datetime import date, datetime, time
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
from zoneinfo import ZoneInfo

from scripts.stepup_research_storage import validate as validate_storage, guard_write, select_new

IST=ZoneInfo("Asia/Kolkata")
OVERLAYS=("premium_entry_filter","premium_trailing","target_extension")
FILES=("master.json","manifest.json","frames.jsonl","report.json")
SCHEMA="stepup-unified-frozen-ablation-v1"

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def digest(path):
    h=sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def write(path,doc):
    with path.open("x",encoding="utf-8") as f:
        f.write(canonical(doc).decode()+"\n")
        f.flush()
        os.fsync(f.fileno())

def alternatives(baseline,overlays):
    if not isinstance(baseline,dict) or not isinstance(baseline.get("friction"),dict):
        raise ValueError("explicit baseline friction settings required")
    if not isinstance(overlays,dict) or set(overlays)!=set(OVERLAYS):
        raise ValueError("explicit settings for all three overlays required")
    if any(baseline["friction"].get(k) is not None for k in OVERLAYS):
        raise ValueError("baseline must disable all three overlays")
    out={}
    for name in OVERLAYS:
        if not isinstance(overlays[name],dict) or not overlays[name]:
            raise ValueError("nonempty explicit overlay configuration required")
        alt=deepcopy(baseline)
        alt["friction"][name]=deepcopy(overlays[name])
        canonical(alt)
        out[name]=alt
    return out

def clock(value):
    stamp=datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("timezone-aware evidence clock required")
    return stamp.astimezone(IST)

def plan_for(day,source,baseline,overlays,frozen_at):
    if date.fromisoformat(day).isoformat()!=day:
        raise ValueError("invalid session day")
    if clock(frozen_at)>=datetime.combine(date.fromisoformat(day),time(9,10),tzinfo=IST):
        raise ValueError("freeze before scheduled session capture")
    alternatives(baseline,overlays)
    return dict(schema=SCHEMA,day=day,source_commit=source,frozen_at=frozen_at,
                baseline=baseline,overlays=overlays,research_only=True,live_execution=False,
                qualification="Local operator clock and explicit research hypotheses; not externally timestamped or calibrated.")

def match_plan(plan,manifest):
    if plan.get("schema")!=SCHEMA or plan.get("live_execution") is not False or plan.get("research_only") is not True:
        raise ValueError("invalid frozen plan")
    expected=plan_for(plan["day"],plan["source_commit"],plan["baseline"],plan["overlays"],plan["frozen_at"])
    if plan!=expected:
        raise ValueError("unexpected frozen plan fields")
    if manifest.get("schema")!="stepup-unified-original-ticker-v1" or manifest.get("live_execution") is not False:
        raise ValueError("original-source read-only capture required")
    if (plan["day"]!=manifest["day"] or plan["source_commit"]!=manifest["source_commit"]
            or canonical(plan["baseline"])!=canonical(manifest["settings"])
            or clock(plan["frozen_at"])>=clock(manifest["master_received"])):
        raise ValueError("capture differs from frozen day/source/settings or predates plan")
    return alternatives(plan["baseline"],plan["overlays"])

def card_path(path,*,exists=True):
    card=Path(os.environ["STERLING_CARD"])
    p=Path(path)
    if not p.is_absolute() or p.resolve()!=p or not p.is_relative_to(card):
        raise ValueError("absolute canonical SD-card path required")
    if exists and not p.exists():
        raise ValueError("required SD-card path missing")
    ancestor=p
    while not ancestor.exists():
        ancestor=ancestor.parent
    mount=subprocess.check_output(["findmnt","-rn","-o","TARGET","-T",str(ancestor)],text=True).strip()
    if mount!=str(card) or ancestor.stat().st_dev!=card.stat().st_dev:
        raise ValueError("SD-card mount mismatch")
    return p

def source_revision(root):
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
    if git("--no-optional-locks","status","--porcelain","--untracked-files=no"):
        raise ValueError("tracked pinned source is dirty")
    return git("rev-parse","HEAD")

def invoke(root,python,args,*,stdin=None):
    env=dict(os.environ,STERLING_ROOT=str(root),PYTHONPATH=str(root/"backend")+os.pathsep+str(root),
             STERLING_LIVE_EXECUTION="0",GIT_OPTIONAL_LOCKS="0",PYTHONDONTWRITEBYTECODE="1")
    # Replay/validation require no broker DB. Do not inherit a production DB override.
    with tempfile.TemporaryDirectory(prefix="unified-ablation-",dir=card_path(Path(os.environ["STERLING_WORK"])/"tmp")) as scratch:
        env["STERLING_STATE_ROOT"]=scratch
        env["STERLING_DB_PATH"]=str(Path(scratch)/"offline.sqlite3")
        subprocess.run([str(python),"-B",*args],cwd=root,env=env,check=True,input=stdin,text=True)

def validate_overlays(root,python,overlays):
    code="""import json,sys
from app.services.stepup_unified_premium_entry import PremiumEntryBook
from app.services.stepup_unified_premium_trail import validate_config as trail
from app.services.stepup_unified_target_extension import validate_config as extension
c=json.load(sys.stdin)
PremiumEntryBook(c['premium_entry_filter'])
trail(c['premium_trailing'])
extension(c['target_extension'])
"""
    invoke(root,python,["-c",code],stdin=canonical(overlays).decode())

def unified_metrics(report):
    fields=("closed_trades","net_closed_pnl","complete_net_pnl","net_expectancy","profit_factor",
            "win_rate","observed_mark_drawdown","complete_mark_drawdown","missing_mark_frames",
            "unresolved_positions","by_side","observed_excursions","entry_rejection_observations_by_side")
    lanes={name:{k:lane[k] for k in fields} for name,lane in report["policies"].items()
           if name=="unified" or name.startswith("unified@")}
    if not lanes:
        raise ValueError("Unified paper lane missing")
    return lanes

def run_batch(root,python,capture,plan_path,out):
    plan_hash=digest(plan_path)
    plan=read(plan_path)
    before={name:digest(validate_storage(capture/name, exists=True)[0]) for name in FILES}
    manifest=read(capture/"manifest.json")
    variants=match_plan(plan,manifest)
    if source_revision(root)!=plan["source_commit"]:
        raise ValueError("replay must use exact original source")
    original=read(capture/"report.json")
    if original.get("capture_completed") is not True:
        raise ValueError("complete original report required")
    if digest(plan_path)!=plan_hash or before!={name:digest(capture/name) for name in FILES}:
        raise ValueError("capture or plan changed while opening")
    # Conservative preflight for four full reports; exact disk use depends on
    # observed events. Do not consume the managed card's 2 GiB reserve.
    reserve=validate_storage(out)[1]
    estimated=8*(capture/"report.json").stat().st_size+64*1024**2
    guard_write(out, reserve, estimated)
    out.mkdir(mode=0o700,exist_ok=False)
    write(out/"frozen-plan.json",plan)
    invoke(root,python,["-m","scripts.run_stepup_unified_research","replay","--capture",str(capture),"--output",str(out/"baseline.json")])
    baseline=read(out/"baseline.json")
    if baseline!=original:
        raise ValueError("baseline did not reproduce")
    reports={}
    for name,settings in variants.items():
        guard_write(out, reserve, max(estimated//4,64*1024**2))
        settings_path=out/(name+".settings.json")
        result_path=out/(name+".json")
        write(settings_path,settings)
        invoke(root,python,["-m","scripts.run_stepup_unified_research","sensitivity","--capture",str(capture),
                            "--settings",str(settings_path),"--output",str(result_path)])
        result=read(result_path)
        attribution=result["matched_opportunity_analysis"]
        if (attribution["status"]!="DESCRIPTIVE_ONLY" or attribution["overlay"]!=name
                or result["alternative_settings"]!=settings or result["original_report_sha256"]!=before["report.json"]
                or result["manifest_sha256"]!=before["manifest.json"] or result["frames_sha256"]!=before["frames.jsonl"]):
            raise ValueError("alternative replay provenance mismatch")
        metrics=unified_metrics(result)
        if set(metrics)!=set(unified_metrics(baseline)):
            raise ValueError("Unified lane mismatch")
        reports[name]={"metrics":metrics,"coverage_issues":attribution["coverage_issues"],
                       "unobserved_alternative_contract_requests":result["unobserved_alternative_contract_requests"],
                       "matched_closed_net_delta":{lane:attribution["policies"][lane]["closed_net_delta"] for lane in metrics},
                       "complete_net_delta":{lane:attribution["policies"][lane]["complete_net_delta"] for lane in metrics},
                       "report_sha256":digest(result_path)}
    if (before!={name:digest(capture/name) for name in FILES} or digest(plan_path)!=plan_hash
            or source_revision(root)!=plan["source_commit"]):
        raise ValueError("source, capture or plan changed during batch")
    guard_write(out, reserve, 64*1024**2)
    summary=dict(schema="stepup-unified-ablation-summary-v1",day=manifest["day"],
                 source_commit=plan["source_commit"],frozen_plan_sha256=plan_hash,capture_sha256=before,
                 baseline=unified_metrics(baseline),challengers=reports,research_only=True,live_execution=False,
                 promotion_eligible=False,qualification="Descriptive paper comparison on identical recorded observations. No ranking, actual fills or independent out-of-sample proof.")
    write(out/"comparison.json",summary)
    return summary

def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--python",type=Path,required=True)
    sub=p.add_subparsers(dest="command",required=True)
    freeze=sub.add_parser("freeze")
    freeze.add_argument("--day",required=True)
    freeze.add_argument("--baseline",type=Path,required=True)
    freeze.add_argument("--overlays",type=Path,required=True)
    freeze.add_argument("--output",type=Path,required=True)
    run=sub.add_parser("run")
    run.add_argument("--capture",type=Path,required=True)
    run.add_argument("--plan",type=Path,required=True)
    destination=run.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output",type=Path)
    destination.add_argument("--auto-output",type=Path)
    a=p.parse_args()
    root=card_path(a.source_root)
    card_path(a.python.parent)
    if not a.python.is_file() or not os.access(a.python,os.X_OK):
        raise ValueError("installed SD-backed interpreter required")
    if a.command=="run" and a.auto_output is not None:
        capture_input=validate_storage(a.capture, exists=True)[0]
        estimate=8*(capture_input/"report.json").stat().st_size+64*1024**2
        a.output=select_new(a.auto_output, expected_bytes=estimate)
        print("UNIFIED_BATCH_STORAGE="+str(a.output),flush=True)
    out=guard_write(a.output)
    if out.exists() or not out.parent.is_dir():
        raise ValueError("new output in existing private directory required")
    if out.parent.stat().st_uid!=os.getuid() or out.parent.stat().st_mode&0o077:
        raise ValueError("private output parent required")
    if a.command=="freeze":
        baseline=read(card_path(a.baseline))
        overlays=read(card_path(a.overlays))
        revision=source_revision(root)
        validate_overlays(root,a.python,overlays)
        if source_revision(root)!=revision:
            raise ValueError("source changed during plan freeze")
        plan=plan_for(a.day,revision,baseline,overlays,datetime.now(IST).isoformat())
        write(out,plan)
        print("UNIFIED_ABLATION_PLAN=FROZEN LIVE_EXECUTION=FALSE")
    else:
        capture=validate_storage(a.capture, exists=True)[0]
        plan=validate_storage(a.plan, exists=True)[0]
        if out.is_relative_to(capture):
            raise ValueError("output must be outside immutable capture")
        run_batch(root,a.python,capture,plan,out)
        print("UNIFIED_ABLATION=COMPLETE LIVE_EXECUTION=FALSE PROMOTION_ELIGIBLE=FALSE")

if __name__=="__main__":
    os.umask(0o077)
    main()
