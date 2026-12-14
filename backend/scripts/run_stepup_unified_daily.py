"""Opt-in unattended Unified research launcher; never starts trading services.

Run from a pinned clean checkout with the dedicated research environment loaded.
A nonblocking OS lock protects the entire daily capture, replay and optional
summary publication. Incomplete captures are preserved, not overwritten.
"""
import argparse
from contextlib import closing
from datetime import datetime, time
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from zoneinfo import ZoneInfo

from app.core.exchange_calendar import special_session
from app.services.kite_engine.market_hours import is_trading_day
from scripts.run_stepup_unified_research import source_commit, read
from app.services.stepup_unified_portfolio import Limits
from app.services.stepup_unified_paper import PaperLane
from app.services.strategy_universe import validate_config
from app.services.stepup_classification import validate_document

IST=ZoneInfo("Asia/Kolkata")


def attempt_status(directory,commit,state,reason=None):
    """Private operational receipt, never market evidence or credentials."""
    import tempfile
    doc={"schema":"stepup-unified-daily-status-v1","source_commit":commit,
         "checked_at":datetime.now(IST).isoformat(),"state":state,"reason":reason,
         "live_execution":False,"market_evidence":False}
    with tempfile.NamedTemporaryFile(dir=directory,prefix=".status-",delete=False) as f:
        temporary=Path(f.name)
        f.write((json.dumps(doc,sort_keys=True)+"\n").encode())
        f.flush();os.fsync(f.fileno())
    try:
        os.replace(temporary,directory/"status.json")
    finally:
        temporary.unlink(missing_ok=True)


def require_private_directory(path):
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.is_symlink() or path.stat().st_uid!=os.getuid() or path.stat().st_mode&0o077:
        raise ValueError("research directory must be owned by operator and private")
    return path


def snapshot_bytes(source):
    """Estimate the logical database size including committed WAL pages."""
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=5)) as src:
        src.execute("PRAGMA query_only=ON")
        pages=src.execute("PRAGMA page_count").fetchone()[0]
        size=src.execute("PRAGMA page_size").fetchone()[0]
        return max(source.stat().st_size,pages*size)


def allocate_attempt(day_dir, now):
    """Allow one bounded pre-open retry only before any observation was written.

    Caller holds the daily lock. Preserve the original attempt in its original
    location, including its snapshot and any manifest. Never silently resume
    or replace an intraday path or completed report.
    """
    if not time(8,45)<=now.time()<time(9,15):
        raise ValueError("attempt allocation requires pre-open start")
    if day_dir.is_symlink():
        raise ValueError("unsafe attempt directory")
    if not day_dir.exists():
        return require_private_directory(day_dir)
    require_private_directory(day_dir)
    retry=day_dir/"preopen-retry"
    if retry.exists() or retry.is_symlink():
        raise ValueError("pre-open retry already allocated")
    capture=day_dir/"capture"
    if capture.is_symlink() or (capture.exists() and not capture.is_dir()):
        raise ValueError("unsafe existing capture directory")
    for p in (day_dir/"summary.json",capture/"report.json"):
        if p.exists() or p.is_symlink():
            raise ValueError("existing report; preserve and review instead of recapture")
    frames=capture/"frames.jsonl"
    if frames.is_symlink() or (frames.exists() and
            (not frames.is_file() or frames.stat().st_size>0)):
        raise ValueError("existing observed frames; recovery only, no same-day restart")
    return require_private_directory(retry)


def snapshot(source,dest, *, deadline=None):
    """Copy read-only source, abandoning preparation when opening is missed.

    SQLite invokes progress on busy retries as well as copied page batches.
    Preserve an interrupted destination for diagnosis; it is never a capture.
    The deadline is checked at progress boundaries, not a hard I/O timeout.
    """
    def check_deadline(*_):
        if deadline is not None and datetime.now(IST)>=deadline:
            raise TimeoutError("snapshot preparation exceeded pre-open window; preserve attempt")

    check_deadline()
    if not source.is_file() or dest.exists():
        raise ValueError("existing source database and unused snapshot destination required")
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=30)) as src:
        src.execute("PRAGMA query_only=ON")
        # Pin one WAL read snapshot. Without this transaction, concurrent
        # production writes can repeatedly restart SQLite's incremental copy.
        src.execute("BEGIN")
        src.execute("SELECT rootpage FROM sqlite_master LIMIT 1").fetchone()
        with closing(sqlite3.connect(dest)) as out:
            src.backup(out,pages=256,sleep=.1,progress=check_deadline)
            check_deadline()
            if out.execute("PRAGMA quick_check").fetchone()!=("ok",):
                raise ValueError("isolated database snapshot failed quick check")
            check_deadline()
    os.chmod(dest,0o600)


def preflight(config, *, require_authorization=True):
    """Validate local setup without database writes or broker requests."""
    if not isinstance(config,dict):
        raise ValueError("research config object required")
    if config.get("signal_source","original") not in ("original","experimental"):
        raise ValueError("invalid research signal source")
    if type(config.get("php_reference_authorized",False)) is not bool:
        raise ValueError("explicit boolean PHP reference authorization required")
    if config.get("php_reference_authorized") and (not os.environ.get("STERLING_CARD") or config.get("signal_source","original")!="original"):
        raise ValueError("PHP reference requires managed original-source research")
    if type(config.get("authorized")) is not bool:
        raise ValueError("explicit boolean market data authorization required")
    if require_authorization and config["authorized"] is not True:
        raise ValueError("explicit operator market data authorization required")
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise ValueError("STERLING_LIVE_EXECUTION=0 required")
    if config.get("source_commit")!=source_commit():
        raise ValueError("configured source revision does not match checkout")
    if not isinstance(config.get("account_scope"),str) or not re.fullmatch(r"[0-9a-f]{24}",config["account_scope"]):
        raise ValueError("explicit account scope required")
    for k in ("source_db","research_root","settings"):
        if not isinstance(config.get(k),str) or not Path(config[k]).expanduser().is_absolute():
            raise ValueError("absolute path required: "+k)
    for k in ("source_db","settings"):
        if not Path(config[k]).expanduser().is_file():
            raise ValueError("required file unavailable: "+k)
    source=Path(config["source_db"]).expanduser().resolve()
    base=Path(config["research_root"]).expanduser()
    if base.is_symlink() or source.is_relative_to(base.resolve()):
        raise ValueError("research root must be separate from source database")
    if base.exists() and (not base.is_dir() or base.stat().st_uid!=os.getuid() or base.stat().st_mode&0o077):
        raise ValueError("existing research root must be private")
    reserve=config.get("minimum_free_bytes")
    if type(reserve) is not int or reserve<=0:
        raise ValueError("positive storage reserve required")
    parent=base
    while not parent.exists():
        parent=parent.parent
    if shutil.disk_usage(parent).free<reserve+snapshot_bytes(source):
        raise ValueError("insufficient storage reserve")
    interval=config.get("interval",15)
    if type(interval) is not int or not 15<=interval<=25:
        raise ValueError("capture interval must be 15–25 seconds")
    settings=read(Path(config["settings"]).expanduser())
    limits=Limits(**settings["limits"])
    friction=dict(settings["friction"])
    # These configure the session, not PaperLane's constructor.
    premium_entry=friction.pop("premium_entry_filter",None)
    if premium_entry is not None:
        from app.services.stepup_unified_premium_entry import PremiumEntryBook
        PremiumEntryBook(premium_entry)
    rank_limit=friction.pop("unified_rank_limit",5)
    if not (type(rank_limit) is int and rank_limit==5 or rank_limit=="all" and config.get("signal_source","original")=="original"):
        raise ValueError("unified rank limit must be 5 or original-source all")
    if friction.get("target_extension") is not None and config.get("signal_source","original")!="original":
        raise ValueError("target extension requires original ticker outcomes")
    if "slippage_scenarios" in friction:
        scenarios=friction.pop("slippage_scenarios")
        if ("slippage_bps" in friction or not isinstance(scenarios,list) or not scenarios
                or any(type(v) not in (int,float) or not 0<=v<=100 for v in scenarios)
                or len(set(scenarios))!=len(scenarios)):
            raise ValueError("invalid slippage scenarios")
        for bps in scenarios:
            PaperLane("unified",limits,slippage_bps=bps,**friction)
    else:
        PaperLane("unified",limits,**friction)
    if config.get("universe_config"):
        validate_config(read(Path(config["universe_config"]).expanduser()))
    if config.get("classification"):
        validate_document(read(Path(config["classification"]).expanduser()),datetime.now(IST))
    if config.get("publish_state_root"):
        root=Path(config["publish_state_root"]).expanduser()
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("publication state root must exist")
    if config.get("php_reference_external_root"):
        external=Path(config["php_reference_external_root"])
        if not external.is_absolute() or external.is_symlink() or not config.get("php_reference_authorized"):
            raise ValueError("authorized absolute external reference root required")
    print("UNIFIED_PREFLIGHT=PASS LOCAL_CONFIG_ONLY CAPTURE_AUTHORIZED="+str(config["authorized"]).upper()+" LIVE_EXECUTION=FALSE")


def run(config):
    preflight(config)
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise ValueError("STERLING_LIVE_EXECUTION=0 required")
    if config.get("authorized") is not True:
        raise ValueError("explicit operator market data authorization required")
    scope=config["account_scope"]
    if not isinstance(scope,str) or not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("explicit account scope required")
    source=Path(config["source_db"]).expanduser().resolve(strict=True)
    base=Path(config["research_root"]).expanduser().absolute()
    if base.is_symlink():
        raise ValueError("research root must not be a symlink")
    base=require_private_directory(base.resolve())
    commit=source_commit()
    if commit!=config["source_commit"]:
        raise ValueError("configured source revision does not match checkout")
    now=datetime.now(IST)
    if not is_trading_day(now.date(),exchange="NSE") or special_session(now.date()) is not None:
        print("UNIFIED_DAILY=SKIPPED_NONREGULAR_SESSION")
        return
    if not time(8,45)<=now.time()<time(9,15):
        raise ValueError("daily launcher requires pre-open start; late partial captures use manual command")
    day=now.date().isoformat()
    reserve=config["minimum_free_bytes"]
    if type(reserve) is not int or reserve<=0 or shutil.disk_usage(base).free<reserve+snapshot_bytes(source):
        raise ValueError("insufficient storage reserve for isolated snapshot")
    settings=Path(config["settings"]).expanduser().resolve(strict=True)
    Limits(**read(settings)["limits"])
    if source.is_relative_to(base):
        raise ValueError("source database must be outside isolated research directory")
    env=os.environ.copy()
    env["STERLING_LIVE_EXECUTION"]="0"
    env["STERLING_ROOT"]=str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"]=str(Path(__file__).resolve().parents[1])+os.pathsep+env["STERLING_ROOT"]
    env["PYTHONDONTWRITEBYTECODE"]="1"
    env["GIT_OPTIONAL_LOCKS"]="0"
    lock_fd=os.open(base/".daily.flock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(lock_fd,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        day_dir=base/scope/day
        require_private_directory(day_dir.parent)
        # Recheck after lock acquisition; do not allocate after the opening.
        now=datetime.now(IST)
        if now.date().isoformat()!=day:
            raise ValueError("daily allocation date changed")
        if shutil.disk_usage(base).free<reserve+snapshot_bytes(source):
            raise ValueError("insufficient storage reserve before attempt")
        run_dir=allocate_attempt(day_dir,now)
        attempt_status(run_dir,commit,"PREPARING_DATABASE")
        state=require_private_directory(run_dir/"state")
        db=state/"research.sqlite3"
        try:
            snapshot(source,db,deadline=datetime.combine(now.date(),time(9,15),tzinfo=IST))
        except Exception as exc:
            attempt_status(run_dir,commit,"PREPARATION_FAILED",
                           "SNAPSHOT_DEADLINE_EXCEEDED" if isinstance(exc,TimeoutError) else "SNAPSHOT_FAILED")
            raise
        if shutil.disk_usage(base).free<reserve:
            raise ValueError("storage reserve exhausted during snapshot")
        if datetime.now(IST).time()>=time(9,15):
            raise ValueError("snapshot preparation exceeded pre-open window; preserve attempt")
        env["STERLING_STATE_ROOT"]=str(state)
        env["STERLING_DB_PATH"]=str(db)
        capture=run_dir/"capture"
        command=[sys.executable,"-m","scripts.run_stepup_unified_research","capture",
                 "--output",str(capture),"--settings",str(settings),"--account-scope",scope,
                 "--end",datetime.combine(now.date(),time(15,30),tzinfo=IST).isoformat(),
                 "--minimum-free-bytes",str(reserve),"--interval",str(config.get("interval",15)),"--authorized",
                 "--signal-source",config.get("signal_source","original")]
        for k,arg in (("classification","--classification"),("universe_config","--universe-config")):
            if config.get(k):
                command.extend([arg,str(Path(config[k]).expanduser().resolve(strict=True))])
        reference=None
        reference_failed=False
        overlap_failed=False
        external_reference=config.get("php_reference_external_root")
        reference_dir=(Path(external_reference)/day if external_reference else run_dir/"php-reference")
        if config.get("php_reference_authorized") is True and not external_reference:
            try:
                reference=subprocess.Popen([sys.executable,"-m","scripts.capture_stepup_unified_php",
                    "--output",str(run_dir/"php-reference"),"--end",
                    datetime.combine(now.date(),time(15,30),tzinfo=IST).isoformat(),
                    "--minimum-free-bytes",str(reserve),"--authorized"],env=env)
            except OSError as exc:
                reference_failed=True
                print("UNIFIED_PHP_REFERENCE_START_FAILED",type(exc).__name__,flush=True)
        try:
            attempt_status(run_dir,commit,"CAPTURING")
            subprocess.run(command,env=env,check=True)
        except BaseException:
            attempt_status(run_dir,commit,"CAPTURE_FAILED","CAPTURE_PROCESS_INTERRUPTED_OR_FAILED")
            if reference is not None and reference.poll() is None:
                reference.terminate()
                try:
                    reference.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    reference.kill()
                    reference.wait()
            raise
        if reference is not None:
            try:
                ref_rc=reference.wait(timeout=40)
            except subprocess.TimeoutExpired:
                reference.terminate()
                try:
                    ref_rc=reference.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    reference.kill()
                    ref_rc=reference.wait()
            reference_failed=ref_rc!=0
            print("UNIFIED_PHP_REFERENCE_EXIT_CODE="+str(ref_rc),flush=True)
        elif external_reference:
            # The independent source-only service survives a failed broker
            # capture. Allow its bounded final write to finish before joining.
            import time as wait_clock
            until=wait_clock.monotonic()+40
            while not (reference_dir/"summary.json").is_file() and wait_clock.monotonic()<until:
                wait_clock.sleep(1)
            reference_failed=not (reference_dir/"summary.json").is_file()
            if not reference_failed:
                ref_summary=read(reference_dir/"summary.json")
                reference_failed=(ref_summary.get("reason")!="SCHEDULED_END"
                    or not ref_summary.get("snapshots")
                    or ref_summary.get("complete_snapshots")!=ref_summary.get("snapshots"))
        attempt_status(run_dir,commit,"POST_PROCESSING")
        if read(capture/"manifest.json")["account_scope"]!=scope:
            raise ValueError("capture scope changed")
        summary=run_dir/"summary.json"
        summary_result=subprocess.run([sys.executable,"-m","scripts.publish_stepup_unified_summary",
                        "--capture",str(capture),"--output",str(summary)],env=env,check=False)
        summary_failed=summary_result.returncode!=0
        if summary_failed:
            print("UNIFIED_SUMMARY=FAILED", "EXIT_CODE="+str(summary_result.returncode),flush=True)
        # The research process never publishes into production by default.
        # An explicit operator-selected state root enables atomic no-overwrite
        # publication only for this verified scope.
        publication_failed=False
        try:
            if not summary_failed and config.get("publish_state_root"):
                dest=Path(config["publish_state_root"]).expanduser().resolve(strict=True)/"data"/"stepup-unified"/scope
                from app.services.stepup_next_observed_history import _verify_card_path
                _verify_card_path(dest)
                dest=require_private_directory(dest)
                _verify_card_path(dest)
                if shutil.disk_usage(dest).free<reserve+summary.stat().st_size:
                    raise ValueError("summary publication storage reserve")
                target=dest/(day+".json")
                temp=dest/("."+day+"."+str(os.getpid())+".tmp")
                try:
                    with temp.open("xb") as f:
                        f.write(summary.read_bytes())
                        f.flush()
                        os.fsync(f.fileno())
                    os.link(temp,target)
                    fd=os.open(dest,os.O_RDONLY|os.O_DIRECTORY)
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                finally:
                    temp.unlink(missing_ok=True)
        except (OSError,ValueError) as exc:
            publication_failed=True
            print("UNIFIED_SUMMARY_PUBLICATION=FAILED",type(exc).__name__,flush=True)
        print("UNIFIED_DAILY=CAPTURE_COMPLETE",day,"SUMMARY_OK="+str(not summary_failed),"LIVE_EXECUTION=FALSE",flush=True)
        reconstruction_failed=False
        rank_failed=False
        if config.get("signal_source","original")=="original":
            command=[sys.executable,"-m","scripts.export_stepup_unified_reconstructed_history",
                     "--capture",str(capture),"--output",str(run_dir/"reconstructed-history.json"),
                     "--minimum-free-bytes",str(reserve)]
            if config.get("publish_state_root"):
                command.extend(["--publish-state-root",str(Path(config["publish_state_root"]).expanduser().resolve(strict=True))])
            result=subprocess.run(command,env=env,check=False)
            reconstruction_failed=result.returncode!=0
            print("UNIFIED_RECONSTRUCTION="+("COMPLETE" if result.returncode==0 else "FAILED"),
                  "EXIT_CODE="+str(result.returncode),"LIVE_EXECUTION=FALSE",flush=True)
        # The completed capture/summary survives any offline comparison failure.
        # No additional broker calls and no automatic strategy promotion.
        manifest=read(capture/"manifest.json")
        if (config.get("signal_source","original")=="original"
                and manifest["settings"]["friction"].get("unified_rank_limit",5)==5):
            destination=run_dir/"rank-comparison.json"
            result=subprocess.run([sys.executable,"-m","scripts.run_stepup_unified_research",
                "rank-compare","--capture",str(capture),"--output",str(destination),
                "--minimum-free-bytes",str(reserve)],env=env,check=False)
            rank_failed=result.returncode!=0
            print("UNIFIED_RANK_COMPARE="+("COMPLETE" if result.returncode==0 else "FAILED"),
                  "EXIT_CODE="+str(result.returncode),"LIVE_EXECUTION=FALSE",flush=True)
        # PHP is only an independent reference stream. A causal observation
        # join can quantify comparable coverage, not model absent option fills.
        if config.get("php_reference_authorized") is True:
            if ((reference_dir/"summary.json").is_file()
                    and (run_dir/"reconstructed-history.json").is_file()):
                result=subprocess.run([sys.executable,"-m","scripts.compare_stepup_unified_php_observations",
                    "--history",str(run_dir/"reconstructed-history.json"),
                    "--reference",str(reference_dir),"--output",str(run_dir/"php-observation-overlap.json"),
                    "--minimum-free-bytes",str(reserve)],env=env,check=False)
                overlap_failed=result.returncode!=0
                print("UNIFIED_PHP_OVERLAP_EXIT_CODE="+str(result.returncode),flush=True)
            else:
                overlap_failed=True
                print("UNIFIED_PHP_OVERLAP=EVIDENCE_UNAVAILABLE",flush=True)
        paper_comparison_failed=False
        if config.get("php_reference_authorized") is True:
            if ((reference_dir/"summary.json").is_file()
                    and (reference_dir/"snapshots.jsonl").is_file()):
                result=subprocess.run([sys.executable,"-m","scripts.compare_stepup_unified_php_paper",
                    "--capture",str(capture),"--reference",str(reference_dir),
                    "--output",str(run_dir/"php-common-paper-comparison.json"),
                    "--minimum-free-bytes",str(reserve)],env=env,check=False)
                paper_comparison_failed=result.returncode!=0
                print("UNIFIED_PHP_COMMON_PAPER_EXIT_CODE="+str(result.returncode),flush=True)
            else:
                paper_comparison_failed=True
                print("UNIFIED_PHP_COMMON_PAPER=EVIDENCE_UNAVAILABLE",flush=True)
        # Failed reference collection is independent of original evidence;
        # failed post-processing is visible in systemd without deleting data.
        if summary_failed or publication_failed or reconstruction_failed or rank_failed or reference_failed or overlap_failed or paper_comparison_failed:
            attempt_status(run_dir,commit,"POST_PROCESSING_INCOMPLETE","CAPTURE_PRESERVED_REVIEW_STEP_FAILURES")
            raise ValueError("completed capture has incomplete post-processing")
        attempt_status(run_dir,commit,"COMPLETE")
        print("UNIFIED_DAILY=COMPLETE",day,"SUMMARY="+str(summary),"LIVE_EXECUTION=FALSE",flush=True)


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--check",action="store_true",help="validate setup without capture or database writes")
    args=p.parse_args()
    config=read(args.config)
    if args.check:
        preflight(config, require_authorization=False)
    else:
        run(config)


if __name__=="__main__":
    main()
