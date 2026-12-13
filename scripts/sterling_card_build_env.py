"""Managed-build environment; never silently use root-backed package caches."""
import json
import os
from pathlib import Path
import subprocess

KEYS = ("TMPDIR", "TMP", "TEMP", "XDG_CACHE_HOME", "npm_config_cache",
        "PIP_CACHE_DIR", "UV_CACHE_DIR", "PYTHONDONTWRITEBYTECODE")


def configure(root):
    # Standalone/non-managed development installations retain their existing
    # behavior. A present managed marker (even a broken symlink) fails closed.
    marker=Path.home()/".config/sterling/storage-card.json"
    if not marker.exists() and not marker.is_symlink():
        return
    root=Path(root).resolve(strict=True)
    shell=root/"scripts/sterling_sd_workspace.sh"
    if not shell.is_file() or shell.is_symlink():
        raise ValueError("managed card workspace helper unavailable")
    proc=subprocess.run(["/bin/bash","-c",'''
set -Eeuo pipefail
source "$1"
sterling_card_workspace >&2
sterling_card_path "$2"
exec /usr/bin/python3 -B -c 'import json,os,sys; print(json.dumps({k:os.environ[k] for k in sys.argv[1:]}))' "${@:3}"
''',"sterling-card-build",str(shell),str(root),*KEYS],
        capture_output=True,text=True,check=True,timeout=35)
    values=json.loads(proc.stdout)
    if set(values)!=set(KEYS) or any(not isinstance(v,str) or not v for v in values.values()):
        raise ValueError("incomplete card build environment")
    # The helper verified each destination and exact mount. No HOME or
    # production state/database configuration is changed by this function.
    os.environ.update(values)
