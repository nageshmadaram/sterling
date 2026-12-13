"""Run explicit prior-session recovery using an isolated copy of the broker DB.

Print aggregate evidence only. Never start a ticker, submit an order, change
the scheduled capture or publish an inferred option fill.
"""
import argparse
import asyncio
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zoneinfo import ZoneInfo

IST=ZoneInfo("Asia/Kolkata")
ROOT=Path(__file__).resolve().parents[2]


def emit(doc):
    print(json.dumps(doc,allow_nan=False,separators=(",",":")),flush=True)


def on_card(path,card):
    p=Path(path)
    if not p.is_absolute() or p.resolve(strict=True)!=p or not p.is_relative_to(card):
        raise ValueError("path must exist on the verified card")
    if p.stat().st_dev!=card.stat().st_dev:
        raise ValueError("wrong filesystem")
    return p


def private_json(path,limit=1024*1024):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>limit:
            raise ValueError("unsafe private research document")
        raw=f.read(limit+1)
    if len(raw)>limit:
        raise ValueError("oversized research document")
    return json.loads(raw)


def git_sha(path):
    def git(*args):
        return subprocess.check_output(["git","--no-optional-locks","-C",str(path),*args],text=True).strip()
    if git("status","--porcelain","--untracked-files=no"):
        raise ValueError("tracked checkout is dirty")
    return git("rev-parse","HEAD")


def option_evidence(days,scope,base,work,card,scratch):
    """Exact capture reproduction only. A missing capture is not zero P&L."""
    from app.services.stepup_unified_history import validate_summary
    current=git_sha(ROOT)
    for day in days:
        status="NO_COMPLETED_ORIGINAL_CAPTURE"
        for suffix in ("capture","preopen-retry/capture"):
            source=base/scope/day/suffix
            if not source.is_dir():
                continue
            try:
                source=on_card(source,card)
                m=private_json(source/"manifest.json")
                sha=m["source_commit"]
                if (m["day"]!=day or m["account_scope"]!=scope or m["live_execution"] is not False
                        or m.get("schema")!="stepup-unified-original-ticker-v1"
                        or not re.fullmatch(r"[0-9a-f]{40}",sha)):
                    continue
                if not (source/"report.json").is_file() or not (source/"frames.jsonl").is_file():
                    status="CAPTURE_INCOMPLETE"
                    continue
                pin=ROOT if sha==current else on_card(work/"source-pins"/sha,card)
                if git_sha(pin)!=sha:
                    status="EXACT_SOURCE_UNAVAILABLE"
                    continue
                destination=scratch/(day+"-"+suffix.replace("/","-")+".json")
                env={**os.environ,"STERLING_ROOT":str(pin),"PYTHONPATH":str(pin/"backend")+os.pathsep+str(pin)}
                result=subprocess.run([sys.executable,"-B","-m","scripts.publish_stepup_unified_summary",
                    "--capture",str(source),"--output",str(destination)],cwd=pin,env=env,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=180,check=False)
                if result.returncode:
                    status="EXACT_REPLAY_FAILED"
                    continue
                report=validate_summary(private_json(destination),day,scope)
                emit({"kind":"OPTION_EVIDENCE","day":day,"status":"REPRODUCED_PAPER_QUOTE_PROXY",
                    "source_commit":sha,"frames":report["frames"],"capture_issues":report["capture_issues"],
                    "ticker_seeded":report.get("ticker_seeded"),"ticker_supported":report.get("ticker_supported"),
                    "requested_option_quotes":report["requested_option_quotes"],
                    "missing_required_option_quotes":report["missing_required_option_quotes"],
                    "policies":{k:v for k,v in report["policies"].items() if k.split("@")[0] in ("stock","unified")},
                    "profitability_verified":False,"live_execution":False})
                break
            except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
                status="EXACT_REPLAY_UNAVAILABLE"
        else:
            emit({"kind":"OPTION_EVIDENCE","day":day,"status":status,"net_pnl":None,
                  "profitability_verified":False,"live_execution":False})


def aggregate(r):
    report=r.get("report") or {}
    return {"kind":"CANDLE_EVIDENCE","day":r["session_date"],"status":r["status"],"reason":r.get("reason"),
        "membership":r.get("membership"),"candidate_count":r.get("candidate_count"),
        "supported_count":r.get("supported_count"),"requested_count":r.get("requested_count"),
        "covered_count":r.get("covered_count"),"pending_count":r.get("pending_count"),
        "unsupported_count":len(r.get("unsupported",{})),"missing_grids":len(r.get("errors",{})),
        "candidate_covered":report.get("candidate_covered"),"reference_covered":report.get("reference_covered"),
        "reference_count":r.get("reference_count"),"candidate_count_proxy":report.get("row_count"),
        "context_counts":report.get("context_counts"),"context_reasons":report.get("context_reasons"),
        "replay_errors":len(report.get("replay_errors",{})),"row_cap_reached":report.get("row_cap_reached"),
        "option_economics_verified":False,"live_execution":False}


async def backfill(days,scope,data_root,retry):
    from app.services import db, stepup_dynamic_minute_history as h
    from app.services.exchanges.kite import accounts
    from scripts.stepup_capture_scope import select_account
    if Path(db._DB_PATH).resolve()!=Path(os.environ["STERLING_DB_PATH"]).resolve() or not db.init():
        raise ValueError("isolated DB initialization failed")
    accounts.bootstrap()
    acct=select_account(accounts.live_accounts(),scope)
    user=SimpleNamespace(user_id=acct.user_id,view="real")
    aid=str(acct.id)
    try:
        for day in days:
            previous=None
            for n in range(86):
                r=await h.recover(user,day,aid,retry_failed=retry and n==0,data_root=data_root)
                if r.get("reason") or r.get("report") is not None or r.get("pending_count") is None:
                    emit(aggregate(r))
                    break
                state=(r["pending_count"],r["covered_count"],len(r.get("errors",{})))
                if previous==state:
                    emit({**aggregate(r),"reason":"NO_RECOVERY_PROGRESS"})
                    break
                previous=state
                emit({"kind":"CANDLE_PROGRESS","day":day,"batch":n+1,
                    "covered":r["covered_count"],"requested":r["requested_count"],"pending":r["pending_count"]})
            else:
                emit({**aggregate(r),"reason":"BATCH_CAP_REACHED"})
    finally:
        await accounts.release_client(aid)


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--days",nargs="+",required=True)
    p.add_argument("--authorized",action="store_true")
    p.add_argument("--retry-failed",action="store_true")
    p.add_argument("--options-only",action="store_true")
    args=p.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0" or not args.authorized:
        raise ValueError("explicit research authorization and disabled live execution required")
    if not 1<=len(args.days)<=5 or len(set(args.days))!=len(args.days):
        raise ValueError("one to five distinct sessions required")
    for day in args.days:
        if date.fromisoformat(day).isoformat()!=day or day>=datetime.now(IST).date().isoformat():
            raise ValueError("completed prior dates only")
    card=Path(os.environ["STERLING_CARD"])
    if not card.is_mount() or card.resolve()!=card or card.stat().st_dev==Path("/").stat().st_dev:
        raise ValueError("verified storage card required")
    work=on_card(os.environ["STERLING_WORK"],card)
    on_card(ROOT,card)
    git_sha(ROOT)
    config=private_json(on_card(args.config,card))
    scope=config["account_scope"]
    if config.get("authorized") is not True or not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("configured research scope and authorization required")
    reserve=config["minimum_free_bytes"]
    if type(reserve) is not int or reserve<2*1024**3:
        raise ValueError("invalid research storage reserve")
    source=on_card(config["source_db"],card)
    base=on_card(config["research_root"],card)
    data=on_card(Path(config["publish_state_root"])/"data",card)
    if source.is_relative_to(base):
        raise ValueError("live DB must remain outside isolated research root")
    tmp=on_card(work/"tmp",card)
    with TemporaryDirectory(prefix="dynamic-history-",dir=tmp) as d:
        scratch=Path(d)
        os.environ.update(STERLING_STATE_ROOT=d,STERLING_DB_PATH=str(scratch/"research.sqlite3"),
                          STERLING_ROOT=str(ROOT),STERLING_LIVE_EXECUTION="0")
        # Import app modules only after isolating all mutable runtime paths.
        from scripts.run_stepup_unified_daily import snapshot,snapshot_bytes
        from app.services import stepup_dynamic_minute_history as h
        h.MIN_FREE=max(h.MIN_FREE,reserve)
        option_evidence(args.days,scope,base,work,card,scratch)
        if args.options_only:
            return
        if shutil.disk_usage(card).free<reserve+snapshot_bytes(source)+5*h.MAX_BYTES:
            raise ValueError("insufficient SD reserve for historical recovery")
        snapshot(source,scratch/"research.sqlite3")
        try:
            asyncio.run(backfill(args.days,scope,data,args.retry_failed))
        except (OSError,ValueError,RuntimeError) as exc:
            # Never print credentials or raw broker error details.
            emit({"kind":"RECOVERY_BLOCKED","error_type":type(exc).__name__,"live_execution":False})
            raise SystemExit(2) from None


if __name__=="__main__":
    main()
