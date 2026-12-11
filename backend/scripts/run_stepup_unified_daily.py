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

IST=ZoneInfo("Asia/Kolkata")


def require_private_directory(path):
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.is_symlink() or path.stat().st_uid!=os.getuid() or path.stat().st_mode&0o077:
        raise ValueError("research directory must be owned by operator and private")
    return path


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


def run(config):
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
    if type(reserve) is not int or reserve<=0 or shutil.disk_usage(base).free<reserve+source.stat().st_size:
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
        run_dir=base/scope/day
        require_private_directory(run_dir.parent)
        run_dir.mkdir(mode=0o700,exist_ok=False)
        state=require_private_directory(run_dir/"state")
        db=state/"research.sqlite3"
        snapshot(source,db)
        env["STERLING_STATE_ROOT"]=str(state)
        env["STERLING_DB_PATH"]=str(db)
        capture=run_dir/"capture"
        command=[sys.executable,"-m","scripts.run_stepup_unified_research","capture",
                 "--output",str(capture),"--settings",str(settings),"--account-scope",scope,
                 "--end",datetime.combine(now.date(),time(15,30),tzinfo=IST).isoformat(),
                 "--minimum-free-bytes",str(reserve),"--interval",str(config.get("interval",15)),"--authorized"]
        for k,arg in (("classification","--classification"),("universe_config","--universe-config")):
            if config.get(k):
                command.extend([arg,str(Path(config[k]).expanduser().resolve(strict=True))])
        subprocess.run(command,env=env,check=True)
        if read(capture/"manifest.json")["account_scope"]!=scope:
            raise ValueError("capture scope changed")
        summary=run_dir/"summary.json"
        subprocess.run([sys.executable,"-m","scripts.publish_stepup_unified_summary",
                        "--capture",str(capture),"--output",str(summary)],env=env,check=True)
        # The research process never publishes into production by default.
        # An explicit operator-selected state root enables atomic no-overwrite
        # publication only for this verified scope.
        if config.get("publish_state_root"):
            dest=Path(config["publish_state_root"]).expanduser().resolve(strict=True)/"data"/"stepup-unified"/scope
            dest=require_private_directory(dest)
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
        print("UNIFIED_DAILY=COMPLETE",day,"SUMMARY="+str(summary),"LIVE_EXECUTION=FALSE")


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    args=p.parse_args()
    run(read(args.config))


if __name__=="__main__":
    main()
