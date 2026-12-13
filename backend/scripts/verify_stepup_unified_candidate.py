"""Offline acceptance gate for the current StepUp Unified candidate.

Run only from a dedicated clean checkout on the installed Sterling card.
Uses existing dependencies, synthetic regression fixtures and a fresh isolated
test environment. Never logs in to a broker, deploys, or enables live orders.
A passing source gate does not establish authenticated runtime or profitability.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
MIN_FREE=3*1024**3


def require_card_path(path):
    """Stdlib-only preflight: do not import application before test isolation."""
    marker=Path.home()/".config/sterling/storage-card.json"
    st=marker.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("unsafe card configuration")
    mount=Path(json.loads(marker.read_text())["mountpoint"])
    if not mount.is_absolute() or not mount.is_mount() or mount.resolve()!=mount:
        raise ValueError("Sterling card unavailable")
    target=path.resolve()
    if not target.is_relative_to(mount):
        raise ValueError("validation path outside Sterling card")
    parent=target
    while not parent.exists():
        parent=parent.parent
    if parent.stat().st_dev!=mount.stat().st_dev:
        raise ValueError("validation path on wrong filesystem")


SOURCE_IMPORT_CHECK = """
import importlib
import sys
from pathlib import Path
def deny_import_network(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto"):
        raise RuntimeError("Network access blocked during source imports")
sys.addaudithook(deny_import_network)
from app.core import runtime_env
from tests.hermetic_env import isolate_dotenv
isolate_dotenv(runtime_env)
paths=sorted(Path("app/services").glob("stepup_unified*.py"))
paths+=list(map(Path,("app/services/stepup_dynamic_scan.py",
    "app/services/stepup_dynamic_book.py","app/services/stepup_market_breadth.py",
    "app/services/stepup_next.py","app/services/stepup_next_dynamic_ticker.py",
    "app/services/stepup_next_qualification.py","app/services/stepup_next_observed_history.py",
    "app/services/strategy_universe.py","app/services/strategy_universe_config.py",
    "app/api/v1/endpoints/stepup.py","scripts/run_stepup_unified_research.py",
    "scripts/run_stepup_unified_daily.py","scripts/publish_stepup_unified_summary.py",
    "scripts/compare_stepup_unified_sessions.py")))
for path in paths:
    compile(path.read_text(encoding="utf-8"),str(path),"exec")
    importlib.import_module(".".join(path.with_suffix("").parts))
from app.api.v1.endpoints.stepup import router
routes={r.path:set(r.methods or ()) for r in router.routes}
for path in ("/stepup/unified-history","/stepup/dynamic-scan",
             "/stepup/next-observed-history","/stepup/next-runtime-status"):
    if routes.get(path)!={"GET"}:
        raise ValueError("read-only route contract failed: "+path)
print("UNIFIED_SOURCE_IMPORTS_AND_ROUTES=PASS",len(paths))
"""


def git(*args):
    return subprocess.check_output(["git","--no-optional-locks","-C",str(ROOT),*args],text=True)


def check_revision(commit):
    if not re.fullmatch(r"[0-9a-f]{40}",commit) or git("rev-parse","HEAD").strip()!=commit:
        raise ValueError("exact candidate commit required")
    if git("status","--porcelain","--untracked-files=normal").strip():
        raise ValueError("dedicated clean checkout required")


def reject_runtime_env_files(root):
    """A clean Git status does not rule out ignored credential-bearing files."""
    # Backend settings read .env directly; Vite reads mode-specific dotenv
    # files from its project directory. The gate must not load either.
    names=(".env",".env.local",".env.development",".env.development.local",
           ".env.production",".env.production.local",".env.test",".env.test.local")
    for directory in (root,root/"backend",root/"frontend"):
        for name in names:
            path=directory/name
            if path.exists() or path.is_symlink():
                raise ValueError("dedicated checkout must not contain runtime dotenv files: "
                                 +str(path.relative_to(root)))


INGESTION_TESTS=(
    "backend/tests/test_kite_ticker_account_binding.py",
    "backend/tests/test_kite_ticker_subscription_safety.py",
    "backend/tests/test_kite_ticker_transport.py",
    "backend/tests/test_kite_shared_rate_limiter.py",
    "backend/tests/services/test_ticker_subscription_ownership.py",
)


def select_tests(paths):
    paths=set(paths)
    if not set(INGESTION_TESTS)<=paths:
        raise ValueError("required Kite ingestion regression suite missing")
    backend=sorted(p.removeprefix("backend/") for p in paths
        if p in INGESTION_TESTS or (p.startswith("backend/tests/unit/") and
        (Path(p).name.startswith("test_stepup") and p.endswith(".py")
         or Path(p).name=="test_strategy_universe.py")))
    frontend=sorted(p.removeprefix("frontend/") for p in paths
        if p.startswith("frontend/src/") and "stepup" in Path(p).name.lower()
        and ".e2e." not in Path(p).name.lower()
        and re.search(r"\.(test|spec)\.[jt]sx?$",p))
    if "tests/unit/test_stepup_original_integration.py" not in backend:
        raise ValueError("current original Unified integration suite missing")
    if "tests/unit/test_stepup_paper_lifecycle.py" not in backend:
        raise ValueError("paper lifecycle regression suite missing")
    if not frontend:
        raise ValueError("StepUp frontend test suite missing")
    return backend,frontend


def card_check(path):
    require_card_path(path)
    if shutil.disk_usage(path if path.is_dir() else path.parent).free<MIN_FREE:
        raise ValueError("insufficient offline validation storage reserve")


def run(commit,output):
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise ValueError("STERLING_LIVE_EXECUTION=0 required")
    check_revision(commit)
    require_card_path(ROOT)
    require_card_path(ROOT/"frontend/node_modules")
    # The venv executable can legitimately symlink to the system Python.
    # Its installed packages and metadata must reside on the card.
    if sys.prefix==sys.base_prefix:
        raise ValueError("dedicated installed Python virtual environment required")
    require_card_path(Path(sys.prefix))
    for executable in ("vitest","tsc"):
        path=ROOT/"frontend/node_modules/.bin"/executable
        if not path.is_file() or not os.access(path,os.X_OK):
            raise ValueError("installed frontend dependency missing: "+executable)
        require_card_path(path)
    reject_runtime_env_files(ROOT)
    guard=ROOT/"frontend/scripts/offline_test_guard.py"
    if not guard.is_file() or guard.is_symlink():
        raise ValueError("offline test transport guard missing")
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise ValueError("absolute unused validation directory required")
    output=output.resolve()
    if output.is_relative_to(ROOT) or not output.parent.is_dir():
        raise ValueError("existing card parent outside checkout required")
    card_check(output.parent)
    backend,frontend=select_tests(git("ls-files","-z").split("\0"))
    output.mkdir(mode=0o700)
    card_check(output)
    dirs={name:output/name for name in ("home","tmp","state","cache","config","data")}
    for path in dirs.values():
        path.mkdir(mode=0o700)
        require_card_path(path)
    # No inherited broker credentials, private dotenv paths, or operator DB.
    env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_ALL","LC_CTYPE","TZ")}
    env.update(HOME=str(dirs["home"]),TMPDIR=str(dirs["tmp"]),
        TMP=str(dirs["tmp"]),TEMP=str(dirs["tmp"]),
        XDG_CACHE_HOME=str(dirs["cache"]),XDG_CONFIG_HOME=str(dirs["config"]),
        XDG_DATA_HOME=str(dirs["data"]),npm_config_cache=str(dirs["cache"]/"npm"),
        ENVIRONMENT="development",STERLING_LIVE_EXECUTION="0",STERLING_UNDER_TEST="1",
        STERLING_ROOT=str(ROOT),STERLING_STATE_ROOT=str(dirs["state"]),
        STERLING_DB_PATH=str(dirs["tmp"]/"research-test.sqlite3"),
        PYTHONPATH=os.pathsep.join(map(str,(ROOT/"backend",ROOT,ROOT/"frontend/scripts"))),
        PYTHONDONTWRITEBYTECODE="1",PYTHONUNBUFFERED="1",GIT_OPTIONAL_LOCKS="0")
    stages=[
        ("backend_imports",[sys.executable,"-c",SOURCE_IMPORT_CHECK],ROOT/"backend"),
        ("backend_stepup",[sys.executable,"-m","pytest","-q","-p","no:cacheprovider",
                           "-p","offline_test_guard",*backend],ROOT/"backend"),
        ("frontend_stepup",[str(ROOT/"frontend/node_modules/.bin/vitest"),"run",*frontend],ROOT/"frontend"),
        ("frontend_types",[str(ROOT/"frontend/node_modules/.bin/tsc"),"--noEmit"],ROOT/"frontend"),
        ("frontend_build",["npm","run","build","--","--outDir",str(output/"frontend-build")],ROOT/"frontend")]
    results={}
    for name,cmd,cwd in stages:
        card_check(output)
        log=output/(name+".log")
        require_card_path(log)
        with log.open("x",encoding="utf-8") as fh:
            try:
                code=subprocess.run(cmd,cwd=cwd,env=env,stdout=fh,
                    stderr=subprocess.STDOUT,check=False).returncode
            except OSError as exc:
                fh.write(type(exc).__name__+": "+str(exc)+"\n")
                code=None
            fh.flush()
            os.fsync(fh.fileno())
        results[name]={"exit_code":code,"status":"PASS" if code==0 else
                       "NOT_RUN" if code is None else "FAIL","log":log.name}
        print(name,results[name]["status"],flush=True)
    card_check(output)
    check_revision(commit)
    passed=all(v["status"]=="PASS" for v in results.values())
    receipt={"schema":"stepup-unified-source-acceptance-v1","source_commit":commit,
             "backend_test_files":backend,"frontend_test_files":frontend,
             "stages":results,"source_tests_passed":passed,
             "authenticated_runtime_verified":False,"profitability_verified":False,
             "deployment_performed":False,"promotion_eligible":False,"live_execution":False}
    target=output/"source-acceptance.json"
    require_card_path(target)
    with target.open("x",encoding="utf-8") as fh:
        json.dump(receipt,fh,indent=2,allow_nan=False)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    print("SOURCE_ACCEPTANCE="+("PASS" if passed else "FAIL"),flush=True)
    print("RUNTIME_AND_PROFITABILITY=NOT_VERIFIED",flush=True)
    return 0 if passed else 1


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    return run(args.commit,args.output.expanduser())


if __name__=="__main__":
    raise SystemExit(main())
