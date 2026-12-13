#!/usr/bin/env python3
"""Prepare persistent service scratch on a verified Sterling card.

Only transient/cache locations are redirected. Broker credentials and
explicitly configured application state are not moved or rewritten.
"""
import os
from pathlib import Path
import stat

from sterling_storage_card import load_config, StorageError
from sterling_card_workspace import require_workspace_paths
from sterling_scratch_budget import require_scratch_budget

def configure_runtime(root, component, env=None):
    env = os.environ if env is None else env
    marker = Path.home()/".config/sterling/storage-card.json"
    if not (marker.exists() or marker.is_symlink() or env.get("STERLING_CARD_REQUIRED")=="1"):
        return False
    if component not in ("backend","web","deploy"):
        raise StorageError("unknown service component")
    config=load_config(marker)
    root=Path(root).resolve(strict=True)
    base=root/".runtime"/"service-storage"/component
    paths={name:base/name for name in ("tmp","cache")}
    require_workspace_paths(config,[root,base,*paths.values()])
    # Keep the safety-critical backend restart path available; its usage is
    # reported separately. New builds and deployments are admission-bounded.
    if component != "backend":
        require_scratch_budget(base)
    for path in (base,*paths.values()):
        path.mkdir(mode=0o700,parents=True,exist_ok=True)
        info=path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise StorageError("private service scratch required")
    require_workspace_paths(config,[base,*paths.values()])
    tmp,cache=map(str,(paths["tmp"],paths["cache"]))
    for key in ("TMPDIR","TMP","TEMP","SQLITE_TMPDIR","JOBLIB_TEMP_FOLDER"):
        env[key]=tmp
    for key in ("XDG_CACHE_HOME","PIP_CACHE_DIR","npm_config_cache","MPLCONFIGDIR"):
        env[key]=cache
    env["PYTHONPYCACHEPREFIX"]=str(paths["cache"]/"pycache")
    env["PYTHONDONTWRITEBYTECODE"]="1"
    return True


def main():
    import argparse
    import subprocess
    import sys
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("component",choices=("backend","web","deploy"))
    args=parser.parse_args()
    try:
        configured=configure_runtime(args.root,args.component)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        print("SERVICE_STORAGE_BLOCKED",file=sys.stderr)
        return 2
    print("CARD" if configured else "PORTABLE")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
