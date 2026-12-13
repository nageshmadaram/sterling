#!/usr/bin/env bash
# Install only an environment drop-in; do not restart either service.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
export STERLING_RUNTIME_ENV_ROOT="$ROOT"
/usr/bin/python3 -B <<'PY'
import os, stat, subprocess, tempfile
from pathlib import Path

root=Path(os.environ["STERLING_RUNTIME_ENV_ROOT"])
work=Path(os.environ["STERLING_WORK"])
keys=("TMPDIR","TMP","TEMP","XDG_CACHE_HOME","npm_config_cache",
      "PIP_CACHE_DIR","UV_CACHE_DIR","PYTHONDONTWRITEBYTECODE")
envfile=work/"config/card-runtime-cache.env"
units=Path(os.environ.get("XDG_CONFIG_HOME",str(Path.home()/".config")))/"systemd/user"
def call(*args):
    return subprocess.check_output(["systemctl","--user",*args],text=True).strip()
def put(path,data):
    if path.exists() or path.is_symlink():
        s=path.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid():
            raise ValueError("unsafe managed configuration")
        if path.read_bytes()==data and not s.st_mode&0o077:
            return False
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
    return True

targets=[]
for unit,expected in (("sterling-backend.service",root/"backend"),("sterling-web.service",root)):
    if call("show",unit,"-p","LoadState","--value")!="loaded":
        raise ValueError("managed application unit missing")
    directory=call("show",unit,"-p","WorkingDirectory","--value")
    if not directory or Path(directory).resolve()!=expected:
        raise ValueError("application working directory not on configured card")
    d=units/(unit+".d")
    if d.is_symlink():
        raise ValueError("unsafe systemd drop-in directory")
    d.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not d.is_dir() or d.stat().st_uid!=os.getuid():
        raise ValueError("unsafe systemd drop-in directory")
    targets.append(d/"99-sterling-card-runtime-cache.conf")
# Only fixed non-secret path variables; never replace production DB or state.
values={}
for k in keys:
    v=os.environ[k]
    if any(c in v for c in ('\n','\r','"','\\')):
        raise ValueError("unsupported environment path")
    values[k]=v
changed=put(envfile,("".join(f'{k}="{v}"\n' for k,v in values.items())).encode())
for path in targets:
    changed=put(path,("[Service]\nEnvironmentFile="+str(envfile)+"\n").encode()) or changed
if changed:
    subprocess.run(["systemctl","--user","daemon-reload"],check=True)
print("STERLING_CARD_RUNTIME_CACHE=INSTALLED RESTART_NOT_REQUESTED",flush=True)
PY
