"""Single-command, offline StepUp research validation.

Run in a dedicated clean checkout, never a production worktree. Inputs must
be completed captures, not growing files. No database copy, broker access,
orders or production service changes. Results are never promotion authority.
"""
from __future__ import annotations
import argparse
from datetime import date,datetime,time
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from scripts.evaluate_stepup_standalone import clock,IST
from scripts.run_stepup_next_paper import digest,read_expanded_universe,run
from scripts.compare_stepup_unified_results import BPS,summarize
from scripts.stepup_paper_cards import export_cards

MIN_FREE=3*1024**3
ROOT=Path(__file__).resolve().parents[2]
TESTS=(
    "test_stepup_capture_scope.py","test_stepup_next_exhaustion.py",
    "test_stepup_next_exit_ablation.py","test_stepup_next_paper_session.py",
    "test_stepup_next_paper_runner.py","test_stepup_next_reference_comparator.py",
    "test_stepup_paired_quote_results.py","test_stepup_unified_results.py",
    "test_stepup_next_pullback.py","test_stepup_next_strikes.py",
    "test_stepup_next_portfolio.py","test_stepup_next_correlation.py",
    "test_stepup_holdout.py","test_stepup_next_quality.py","test_stepup_next_economic.py",
    "test_stepup_next_utilization_quotes.py","test_stepup_next_utilization.py",
    "test_stepup_standalone_options.py","test_stepup_research_book.py",
    "test_stepup_paper_cards.py","test_stepup_paper_history.py",
    "test_stepup_next_followthrough.py","test_stepup_dec9_entries.py",
)


def preflight(day,capture,tape,output,summary_path):
    day_value=date.fromisoformat(day)
    if datetime.now(IST).date()<day_value or (datetime.now(IST).date()==day_value
            and datetime.now(IST).time()<time(15,30)):
        raise ValueError("market session not completed")
    paths={"kite":capture/"paired.jsonl","universe":capture/"option-universe.json",
           "tape":tape,"capture_summary":summary_path}
    for name,path in paths.items():
        if not path.is_file() or path.stat().st_size<=0:
            raise ValueError(f"missing evidence: {name}")
    summary=json.loads(summary_path.read_text())
    if (summary.get("live_execution") is not False or summary.get("probe")
            or summary.get("option_capture_requested") is not True
            or clock(summary["started"]).date()!=day_value or clock(summary["ended"]).date()!=day_value
            or clock(summary["ended"])<clock(summary["started"])):
        raise ValueError("invalid research capture summary")
    if not output.parent.is_dir() or output.exists():
        raise ValueError("output parent must exist and output directory must be new")
    if output.resolve().is_relative_to(ROOT) or output.resolve().is_relative_to(capture.resolve()):
        raise ValueError("output must be outside source checkout and capture directory")
    if shutil.disk_usage(output.parent).free<MIN_FREE:
        raise ValueError("insufficient output storage reserve")
    _,primary,alternatives=read_expanded_universe(paths["universe"],day_value)
    expanded=any(len(g)>1 for g in alternatives.values())
    return paths,summary,expanded


def validate(day,capture,tape,output,commit):
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise ValueError("research execution guard required")
    paths,summary,expanded=preflight(day,capture,tape,output,capture/"capture-summary.json")
    # Validate checkout before executing tests or generating artifacts.
    import re
    if not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("full immutable source commit required")
    def git(*args):
        return subprocess.check_output(["git","-C",str(ROOT),*args],text=True).strip()
    if git("rev-parse","HEAD")!=commit or git("status","--porcelain","--untracked-files=normal"):
        raise ValueError("source checkout mismatch or dirty worktree")
    before={k:digest(v) for k,v in paths.items()}
    output.mkdir(mode=0o700,exist_ok=False)
    state=output/"isolated-state"
    state.mkdir(mode=0o700)
    env={**os.environ,"STERLING_LIVE_EXECUTION":"0",
         "STERLING_STATE_ROOT":str(state),"STERLING_DB_PATH":str(state/"research.sqlite3"),
         "STERLING_ROOT":str(ROOT),"PYTHONPATH":str(ROOT/"backend")+":"+str(ROOT),
         "PYTHONDONTWRITEBYTECODE":"1","PYTHONUNBUFFERED":"1"}
    print("TEST_LOG="+str(output/"tests.log"),flush=True)
    with (output/"tests.log").open("x") as fh:
        subprocess.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider",
                        *["tests/unit/"+t for t in TESTS]],cwd=ROOT/"backend",
                       env=env,stdout=fh,stderr=subprocess.STDOUT,check=True)
    # Direct replay is offline and consumes only paths above. No imports of
    # production database state are needed by its paper strategy.
    for bps in BPS:
        if shutil.disk_usage(output).free<MIN_FREE:
            raise ValueError("output storage reserve exhausted")
        print("REPLAY_SLIPPAGE_BPS",bps,flush=True)
        run(day,paths["kite"],paths["universe"],paths["tape"],output/f"quote-{bps}",
            20000,bps,economic=True,quality_research=True,exhaustion_research=True,
            utilization_research=True,paired_benchmark=True,pullback_research=True,
            strike_research=expanded,account_risk_research=True,portfolio_research=True,
            expected_commit=commit,minimum_free_bytes=MIN_FREE)
    if any(digest(v)!=before[k] for k,v in paths.items()):
        raise ValueError("evidence changed during validation; no unified report")
    if shutil.disk_usage(output).free<MIN_FREE:
        raise ValueError("output storage reserve exhausted before consolidation")
    result=summarize(output,summary)
    result["evidence_sha256"]=before
    result["test_status"]="PASSED"
    result["alternate_strikes"]="INCLUDED" if expanded else "NOT_OBSERVED"
    result["capture_summary_sha256"]=before["capture_summary"]
    cards=export_cards(output/"quote-25"/"events.jsonl",day)
    with (output/"paper-cards.json").open("x") as fh:
        json.dump(cards,fh,indent=2,allow_nan=False)
    with (output/"unified-results.json").open("x") as fh:
        json.dump(result,fh,indent=2,allow_nan=False)
    print("RESEARCH_COMPLETE=YES")
    print("LIVE_EXECUTION=DISABLED")
    print("UPLOAD_THIS_FILE="+str(output/"unified-results.json"))
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--day",required=True)
    ap.add_argument("--capture",type=Path,required=True)
    ap.add_argument("--tape",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--commit",required=True)
    a=ap.parse_args()
    validate(a.day,a.capture.resolve(),a.tape.resolve(),a.output.resolve(),a.commit)


if __name__=="__main__":
    main()
