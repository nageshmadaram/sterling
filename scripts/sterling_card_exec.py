#!/usr/bin/env python3
"""Managed research subprocess launcher; never use implicit root-backed scratch.

The operator home remains unchanged for the private card marker and credential
metadata. This is environment/path containment, not an OS write sandbox.
"""
import argparse
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

from sterling_storage_card import StorageError, load_config
from sterling_card_workspace import require_workspace_paths
from sterling_scratch_budget import require_scratch_budget


def process_environment(scratch, inherited):
    env = dict(inherited)
    for key in ("TMPDIR","TMP","TEMP","SQLITE_TMPDIR","JOBLIB_TEMP_FOLDER"):
        env[key] = str(scratch/"tmp")
    for key in ("XDG_CACHE_HOME","PIP_CACHE_DIR","npm_config_cache","MPLCONFIGDIR"):
        env[key] = str(scratch/"cache")
    env.update(XDG_DATA_HOME=str(scratch/"data"),
               XDG_STATE_HOME=str(scratch/"state"),
               PYTHONUSERBASE=str(scratch/"userbase"),
               PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPYCACHEPREFIX=str(scratch/"cache"/"pycache"))
    # Venv selection belongs to the validated executable, not inherited
    # Python installation overrides.
    env.pop("PYTHONHOME", None)
    return env


def launch(config, workspace, python, args, *, inherited=None):
    env = os.environ if inherited is None else inherited
    workspace = Path(workspace).resolve(strict=True)
    python = Path(python)
    # Scheduled research imports must start in the pinned checkout, never
    # in the updating production checkout containing this launcher.
    import_paths = [Path(p).resolve(strict=True) for p in env.get("PYTHONPATH","").split(os.pathsep) if p]
    if import_paths:
        if len(import_paths)!=2 or import_paths[0]!=import_paths[1]/"backend":
            raise StorageError("expected pinned backend and source import paths")
        pinned=import_paths[1]
        require_workspace_paths(config,[pinned,*import_paths])
        if not (pinned/"backend/scripts/run_stepup_unified_daily.py").is_file():
            raise StorageError("pinned Unified research source missing")
        workspace=pinned
    if not python.is_absolute() or not python.is_file() or not os.access(python,os.X_OK):
        raise StorageError("absolute installed research Python required")
    # Venv python normally symlinks to the OS interpreter. Check the actual
    # environment directory and pyvenv.cfg, not the symlink target executable.
    venv = python.parent.parent.resolve(strict=True)
    if python.parent.name!="bin" or python.parent.resolve()!=venv/"bin":
        raise StorageError("dedicated card-backed Python environment required")
    cfg=venv/"pyvenv.cfg"
    if not cfg.is_file() or cfg.is_symlink():
        raise StorageError("installed Python virtual environment required")
    base = workspace/".runtime"/"card-process"
    require_workspace_paths(config,[workspace,venv,python.parent,cfg,base])
    for item in env.get("PYTHONPATH","").split(os.pathsep):
        if item:
            require_workspace_paths(config,[Path(item)])
    # Reject empty path components, which would implicitly include cwd.
    if env.get("PYTHONPATH") and "" in env["PYTHONPATH"].split(os.pathsep):
        raise StorageError("explicit card-backed Python import paths required")
    require_scratch_budget(base)
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    require_workspace_paths(config,[base])
    info=base.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise StorageError("private process workspace required")
    with tempfile.TemporaryDirectory(prefix="research-",dir=base) as name:
        scratch=Path(name)
        require_workspace_paths(config,[scratch])
        for subdir in ("tmp","cache","data","state","userbase"):
            (scratch/subdir).mkdir(mode=0o700)
        require_workspace_paths(config,[scratch,venv,workspace])
        return subprocess.run([str(python),*args],cwd=workspace,
            env=process_environment(scratch,env),check=False).returncode


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True,type=Path)
    parser.add_argument("--python",required=True,type=Path)
    parser.add_argument("args",nargs=argparse.REMAINDER)
    ns=parser.parse_args()
    args=ns.args[1:] if ns.args[:1]==["--"] else ns.args
    if not args:
        parser.error("explicit research arguments required")
    try:
        config=load_config(Path.home()/".config/sterling/storage-card.json")
        return launch(config,ns.workspace,ns.python,args)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        print("CARD_PROCESS_BLOCKED: workspace or launch verification failed",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
