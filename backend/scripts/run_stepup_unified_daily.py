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
from app.services.stepup_unified_session import prospective_friction
from app.services.strategy_universe import validate_config
from app.services.stepup_classification import validate_document
from app.services.stepup_next_observed_history import _verify_card_path

IST=ZoneInfo("Asia/Kolkata")
ROOT=Path(__file__).resolve().parents[2]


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


def snapshot(source,dest):
    if not source.is_file() or dest.exists():
        raise ValueError("existing source database and unused snapshot destination required")
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=30)) as src:
        src.execute("PRAGMA query_only=ON")
        with closing(sqlite3.connect(dest)) as out:
            src.backup(out,pages=256,sleep=.1)
            if out.execute("PRAGMA quick_check").fetchone()!=("ok",):
                raise ValueError("isolated database snapshot failed quick check")
    os.chmod(dest,0o600)


def require_card_path(path):
    """Scheduled research requires an installed card, never an implicit fallback."""
    marker=Path.home()/".config/sterling/storage-card.json"
    if not marker.exists() and not marker.is_symlink():
        raise ValueError("Sterling card configuration required for scheduled research")
    _verify_card_path(path)


def research_process_paths(run_dir):
    """Contain child-process temporary files and caches on the verified card."""
    require_card_path(run_dir)
    paths={}
    for key,name in (("TMPDIR","tmp"),("XDG_CACHE_HOME","cache")):
        path=run_dir/name
        require_card_path(path)
        paths[key]=str(require_private_directory(path))
        require_card_path(path)
    paths.update(TMP=paths["TMPDIR"],TEMP=paths["TMPDIR"],
                 PYTHONPYCACHEPREFIX=str(Path(paths["XDG_CACHE_HOME"])/"pycache"))
    return paths


def preflight(config):
    """Validate local setup without database writes or broker requests."""
    if not isinstance(config,dict):
        raise ValueError("research config object required")
    if config.get("signal_source","original") not in ("original","experimental"):
        raise ValueError("invalid research signal source")
    if config.get("authorized") is not True:
        raise ValueError("explicit operator market data authorization required")
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise ValueError("STERLING_LIVE_EXECUTION=0 required")
    require_card_path(ROOT)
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
    require_card_path(base)
    require_card_path(source)
    require_card_path(Path(config["settings"]).expanduser())
    for k in ("universe_config","classification"):
        if config.get(k):
            path=Path(config[k]).expanduser()
            if not path.is_absolute():
                raise ValueError("absolute path required: "+k)
            require_card_path(path)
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
    controls=friction.pop("prospective_challenger",None)
    if "target_extension_controls" in friction:
        raise ValueError("target extension requires a prospective challenger, not baseline friction")
    signal_source=config.get("signal_source","original")
    if signal_source!="original" and "max_signal_age_ms" in (friction.get("entry_controls") or {}):
        raise ValueError("original ticker required for signal age control")
    if "slippage_scenarios" in friction:
        scenarios=friction.pop("slippage_scenarios")
        if ("slippage_bps" in friction or not isinstance(scenarios,list) or not scenarios
                or any(type(v) not in (int,float) or not 0<=v<=100 for v in scenarios)
                or len(set(scenarios))!=len(scenarios)):
            raise ValueError("invalid slippage scenarios")
        trial=prospective_friction(friction,controls,signal_source)
        for bps in scenarios:
            PaperLane("unified",limits,slippage_bps=bps,**friction)
            if trial is not None:
                PaperLane("unified",limits,slippage_bps=bps,**trial)
    else:
        PaperLane("unified",limits,**friction)
        trial=prospective_friction(friction,controls,signal_source)
        if trial is not None:
            PaperLane("unified",limits,**trial)
    if config.get("universe_config"):
        validate_config(read(Path(config["universe_config"]).expanduser()))
    if config.get("classification"):
        validate_document(read(Path(config["classification"]).expanduser()),datetime.now(IST))
    if config.get("publish_state_root"):
        root=Path(config["publish_state_root"]).expanduser()
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("publication state root must exist")
        require_card_path(root)
    print("UNIFIED_PREFLIGHT=PASS LOCAL_CONFIG_ONLY LIVE_EXECUTION=FALSE")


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
    require_card_path(base)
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
    env["STERLING_ROOT"]=str(ROOT)
    env["PYTHONPATH"]=str(ROOT/"backend")+os.pathsep+env["STERLING_ROOT"]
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
        require_card_path(day_dir)
        run_dir=allocate_attempt(day_dir,now)
        state=require_private_directory(run_dir/"state")
        db=state/"research.sqlite3"
        require_card_path(db)
        snapshot(source,db)
        require_card_path(db)
        if shutil.disk_usage(base).free<reserve:
            raise ValueError("storage reserve exhausted during snapshot")
        if datetime.now(IST).time()>=time(9,15):
            raise ValueError("snapshot preparation exceeded pre-open window; preserve attempt")
        env.update(research_process_paths(run_dir))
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
        subprocess.run(command,cwd=ROOT,env=env,check=True)
        if read(capture/"manifest.json")["account_scope"]!=scope:
            raise ValueError("capture scope changed")
        require_card_path(run_dir)
        summary=run_dir/"summary.json"
        subprocess.run([sys.executable,"-m","scripts.publish_stepup_unified_summary",
                        "--capture",str(capture),"--output",str(summary),
                        "--minimum-free-bytes",str(reserve)],cwd=ROOT,env=env,check=True)
        # The research process never publishes into production by default.
        # An explicit operator-selected state root enables atomic no-overwrite
        # publication only for this verified scope.
        if config.get("publish_state_root"):
            dest=Path(config["publish_state_root"]).expanduser().resolve(strict=True)/"data"/"stepup-unified"/scope
            require_card_path(dest)
            dest=require_private_directory(dest)
            target=dest/(day+".json")
            temp=dest/("."+day+"."+str(os.getpid())+".tmp")
            try:
                require_card_path(temp)
                payload=summary.read_bytes()
                if shutil.disk_usage(dest).free<reserve+len(payload):
                    raise ValueError("storage reserve insufficient for summary publication")
                with temp.open("xb") as f:
                    f.write(payload)
                    f.flush()
                    os.fsync(f.fileno())
                require_card_path(dest)
                os.link(temp,target)
                fd=os.open(dest,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            finally:
                temp.unlink(missing_ok=True)
        print("UNIFIED_DAILY=COMPLETE",day,"SUMMARY="+str(summary),"LIVE_EXECUTION=FALSE")


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--check",action="store_true",help="validate setup without capture or database writes")
    args=p.parse_args()
    if not args.config.expanduser().is_absolute():
        raise ValueError("absolute scheduler config path required")
    require_card_path(args.config.expanduser())
    config=read(args.config.expanduser())
    if args.check:
        preflight(config)
    else:
        run(config)


if __name__=="__main__":
    main()
