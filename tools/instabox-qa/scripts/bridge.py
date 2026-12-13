#!/usr/bin/env python3
"""Fixed-operation research bridge; no arbitrary job shell or live trading."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import tempfile
import time

SHA = re.compile(r"[a-f0-9]{40}")
JOB = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
REQUEST = "tools/instabox-qa/requests/current.json"
EVIDENCE = "refs/heads/preserve/instabox-evidence"
REPO = "https://github.com/nageshmadaram/sterling.git"
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "LogLevel=QUIET",
       "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=20",
       "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
       "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
       "-o", "ClearAllForwardings=yes", "sterling-instabox"]
REMOTE = r"""
set -Eeuo pipefail
umask 077
target="$1"
root="$HOME/sterling"
state="${XDG_STATE_HOME:-$HOME/.local/state}/sterling/instabox/research"
mkdir -p "$state"
exec 9>"$state/.compute.lock"
flock -n 9 || exit 75
stage=''
trap 'if [[ -n $stage ]]; then rm -rf -- "$stage"; fi' EXIT
if [[ ! -e $root && ! -L $root ]]; then
    stage=$(mktemp -d "$HOME/.sterling-source.XXXXXXXX")
    git -C "$stage" init -q
    git -C "$stage" remote add origin https://github.com/nageshmadaram/sterling.git
    work="$stage"
else
    [[ ! -L $root && -d $root/.git && ! -L $root/.git ]]
    work="$root"
fi
cd "$work"
[[ $(git remote get-url origin) == https://github.com/nageshmadaram/sterling.git ]]
[[ -z $(git status --porcelain --untracked-files=all) ]]
for p in .env .env.runtime .env.runtime.enc sterling.env .runtime backend/.env backend/.env.runtime backend/.env.runtime.enc backend/sterling.env backend/.runtime; do
    [[ ! -e $p && ! -L $p ]]
done
git index-pack --stdin
[[ ! -L .git/shallow ]]
if ! grep -Fxq "$target" .git/shallow 2>/dev/null; then
    temp=$(mktemp .git/shallow.XXXXXXXX)
    if [[ -f .git/shallow ]]; then cat .git/shallow > "$temp"; fi
    printf '%s\n' "$target" >> "$temp"
    mv -T "$temp" .git/shallow
fi
git fsck --connectivity-only --no-reflogs "$target"
git checkout --detach "$target"
[[ $(git rev-parse HEAD) == "$target" ]]
if [[ -n $stage ]]; then
    mv -T -n "$stage" "$root"
    [[ ! -e $stage ]]
    stage=''
fi
echo REMOTE_SOURCE_UPDATE=PASS
"""
QA = r"""set -eu; umask 077; d=$(mktemp -d); trap 'rm -rf -- "$d"' EXIT
tar -xf - -C "$d"
cd "$d/tools/instabox-qa"
node --test tests/*.test.mjs
python3 -I -m unittest discover -s tests -p test_transport.py
echo REMOTE_QA=PASS
"""
SYNC_PIPE = r'''git rev-list --objects --no-walk "$1" | git pack-objects --stdout --threads=1 --window=0 | timeout --kill-after=10s 8m "${@:2}"'''
QA_PIPE = r'''git archive --format=tar "$1" tools/instabox-qa | timeout --kill-after=10s 12m "${@:2}"'''

def parse_request(raw):
    if len(raw) > 4096:
        raise ValueError("request too large")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate request key")
            result[key] = value
        return result
    d = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(d, dict):
        raise ValueError("invalid request fields")
    action = d.get("action")
    keys = {"schema", "id", "action"}
    if action == "snapback_replay":
        keys.add("dataset_sha256")
    if set(d) != keys:
        raise ValueError("invalid request fields")
    if type(d["schema"]) is not int or d["schema"] != 1:
        raise ValueError("invalid schema")
    if not isinstance(d["id"], str) or not JOB.fullmatch(d["id"]):
        raise ValueError("invalid job id")
    if action not in ("sync_qa", "snapback_synthetic", "snapback_replay"):
        raise ValueError("unsupported action")
    if action == "snapback_replay" and (not isinstance(d["dataset_sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", d["dataset_sha256"])):
        raise ValueError("invalid dataset identity")
    return d

def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(value, out, sort_keys=True)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
        temp = out.name
    os.replace(temp, path)

def main(root, sha):
    os.umask(0o077)
    if not SHA.fullmatch(sha):
        raise ValueError("invalid source revision")
    root = Path(root).resolve()
    if root != (Path.home() / "Sterling").resolve():
        raise ValueError("canonical Ubuntu host required")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0",
               STERLING_LIVE_EXECUTION="0")
    def git(*args, data=None, timeout=60):
        return sp.check_output(["git", "-C", str(root), *args], input=data,
                               stderr=sp.DEVNULL, timeout=timeout, env=env)
    git("merge-base", "--is-ancestor", sha, "origin/main")
    if git("remote", "get-url", "origin").decode().strip() not in (
            REPO, "git@github.com:nageshmadaram/sterling.git",
            "https://github.com/nageshmadaram/sterling"):
        raise ValueError("unexpected origin")
    job = parse_request(git("show", sha + ":" + REQUEST))
    state = Path(os.environ.get("XDG_STATE_HOME", str(Path.home()/".local/state"))) / "sterling/instabox/bridge"
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (state / "DISABLED").exists():
        return
    with (state / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        receipt = state / (job["id"] + ".json")
        published = state / (job["id"] + ".published")
        def publish(r):
            raw = (json.dumps(r, sort_keys=True, indent=2) + "\n").encode()
            digest = hashlib.sha256(raw).hexdigest()
            if published.exists() and json.loads(published.read_text()).get("digest") == digest:
                return
            blob = git("hash-object", "-w", "--stdin", data=raw).decode().strip()
            lines = git("ls-remote", "--heads", "origin", EVIDENCE).decode().splitlines()
            parent = None
            if lines:
                if len(lines) != 1:
                    raise ValueError("unexpected evidence ref")
                parent, ref = lines[0].split("\t")
                if ref != EVIDENCE or not SHA.fullmatch(parent):
                    raise ValueError("invalid evidence head")
                git("fetch", "--no-tags", "--no-write-fetch-head", "origin", parent, timeout=120)
            tree = git("mktree", data=("100644 blob "+blob+"\treceipt.json\n").encode()).decode().strip()
            args = ["-c", "user.name=Sterling Research Bridge", "-c",
                    "user.email=sterling-research@users.noreply.github.com",
                    "commit-tree", tree]
            if parent:
                args += ["-p", parent]
            commit = git(*args, "-m", "InstaBox receipt "+job["id"]).decode().strip()
            git("push", "origin", commit+":"+EVIDENCE, timeout=120)
            write_json(published, {"digest": digest, "commit": commit})
        if receipt.exists():
            r = json.loads(receipt.read_text())
            sha = r["source_commit"]
            if not SHA.fullmatch(sha) or r["job_id"] != job["id"]:
                raise ValueError("invalid local receipt")
            git("merge-base", "--is-ancestor", sha, "origin/main")
            if parse_request(git("show", sha + ":" + REQUEST)) != job:
                raise ValueError("job ID reused for a different request")
            try:
                publish(r)
            except (OSError, ValueError, sp.SubprocessError):
                print("INSTABOX_RECEIPT_PUBLICATION_PENDING", file=sys.stderr)
                if r["status"] == "passed" or r["attempt"] >= 8:
                    raise
            if r["status"] == "passed" or r["attempt"] >= 8:
                return
            if time.time() - r["finished_at"] < 300:
                return
        else:
            r = {"attempt": 0}
        r = {"schema": 1, "job_id": job["id"], "action": job["action"],
             "source_commit": sha, "attempt": r["attempt"]+1,
             "started_at": int(time.time()), "status": "failed",
             "stage": "ssh_config", "live_trading_authorized": False}
        # Persist the source and attempt before touching the remote host. An
        # interrupted process must retry this exact source, never the new main.
        r["status"] = "interrupted"
        r["finished_at"] = r["started_at"]
        write_json(receipt, r)
        r["status"] = "failed"
        log = state / (job["id"]+".log")
        try:
            with log.open("wb") as out:
                def run(args, timeout, data=None):
                    sp.run(args, cwd=root, input=data, stdout=out, stderr=out,
                           timeout=timeout, check=True, env=env)
                cfg = sp.check_output(["ssh", "-G", "sterling-instabox"],
                                      stderr=sp.DEVNULL, timeout=10, env=env).decode()
                fields = dict(line.split(" ", 1) for line in cfg.splitlines() if " " in line)
                if (fields.get("hostname") != "ssh.instabox.sh" or fields.get("port") != "2222"
                        or not fields.get("user", "").startswith("ibssh_")):
                    raise ValueError("SSH alias not configured")
                r["stage"] = "sync"
                run(["bash", "-o", "pipefail", "-c", SYNC_PIPE,
                     "--", sha, *SSH, "bash -c "+shlex.quote(REMOTE)+" -- "+sha], 510)
                r["stage"] = "provision"
                run(["timeout", "--kill-after=15s", "40m", *SSH,
                     'export PATH="$HOME/.local/bin:$PATH"; bash -s -- --remote '+sha],
                    2420, git("show", sha+":tools/instabox-qa/scripts/provision.sh"))
                r["stage"] = "qa"
                run(["bash", "-o", "pipefail", "-c", QA_PIPE,
                     "--", sha, *SSH, QA], 740)
                if job["action"] != "sync_qa":
                    r["stage"] = "replay"
                    # Large inputs and durable checkpoints live beside the
                    # canonical checkout (on the mounted Sterling card).
                    research = root.parent / "Sterling-InstaBox-Research"
                    research.mkdir(mode=0o700, exist_ok=True)
                    if research.is_symlink() or research.stat().st_uid != os.getuid() or research.stat().st_mode & 0o077:
                        raise ValueError("research directory must be private and owned by operator")
                    # Independent shallow checkout; no production worktree,
                    # runtime env, Git index or local modifications copied.
                    with tempfile.TemporaryDirectory(prefix=".source-", dir=research) as temp:
                        run(["bash", "-o", "pipefail", "-c", SYNC_PIPE, "--", sha,
                             "env", "HOME="+temp, "XDG_STATE_HOME="+temp+"/state",
                             "bash", "-c", REMOTE, "--", sha], 510)
                        result = Path(temp) / "aggregate.json"
                        run(["timeout", "--kill-after=15s", "45m", sys.executable, "-I",
                             temp+"/sterling/tools/instabox-qa/scripts/replay-job.py",
                             job["action"], job["id"], job.get("dataset_sha256", "-"),
                             str(research), str(result)], 2720)
                        if result.stat().st_size > 16384:
                            raise ValueError("unexpected aggregate size")
                        r["research_result"] = json.loads(result.read_text())
                r["stage"] = "complete"
                r["status"] = "passed"
        except (OSError, ValueError, sp.SubprocessError) as exc:
            r["error_type"] = type(exc).__name__
            if isinstance(exc, sp.CalledProcessError):
                r["exit_code"] = exc.returncode
        r["finished_at"] = int(time.time())
        if log.exists():
            with log.open("rb") as source:
                r["log_sha256"] = hashlib.file_digest(source, "sha256").hexdigest()
        write_json(receipt, r)
        publish(r)
        print("INSTABOX_BRIDGE="+r["status"]+" JOB="+job["id"])

if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise ValueError("expected canonical root and pinned commit")
        main(sys.argv[1], sys.argv[2])
    except (OSError, ValueError, sp.SubprocessError) as exc:
        # No exception text: subprocess args may contain sensitive configuration.
        print("INSTABOX_BRIDGE_BLOCKED="+type(exc).__name__, file=sys.stderr)
        sys.exit(1)
