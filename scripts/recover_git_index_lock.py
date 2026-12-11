"""Conservative automatic recovery of an abandoned, empty Git index lock.

Called by the serialized deployment worker before modifying the checkout.
Never remove a nonempty, recent, foreign, linked or apparently active lock.
Quarantine preserves the original inode. External Git clients do not share
Sterling's advisory lock; owner checks cannot prove absence of every writer.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

MIN_AGE_SECONDS = 120
RETRY = 75


def fingerprint(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_nlink,
            st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def canonical_blob_reader(argv):
    """Only the deployment worker's explicit blob reads are known nonwriters."""
    return (len(argv) == 3 and Path(argv[0]).name == "git"
            and argv[1] == "show"
            and (argv[2] == "origin/main:scripts/deploy.sh"
                 or re.fullmatch(r"[0-9a-f]{40}:scripts/recover_git_index_lock\.py", argv[2]) is not None))


def git_process_present():
    """Check same-user Git processes, including Git helper subprocesses."""
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            comm = (proc / "comm").read_text().strip()
            if not re.fullmatch(r"git(?:-.*)?", comm):
                continue
            status = (proc / "stat").read_text().rsplit(")", 1)[1].strip()
            if status.split()[0] in ("Z", "X"):
                continue
            if comm == "git":
                argv = [os.fsdecode(x) for x in (proc / "cmdline").read_bytes().split(b"\0") if x]
                if canonical_blob_reader(argv):
                    continue
            return True
        except (FileNotFoundError, ProcessLookupError):
            continue
        except (PermissionError, OSError, IndexError):
            try:
                comm = (proc / "comm").read_text().strip()
            except (OSError, UnicodeError):
                continue
            if re.fullmatch(r"git(?:-.*)?", comm):
                return True
    return False


def apparent_owner(path):
    """fuser's normal no-owner exit is 1, with no diagnostic output."""
    try:
        p = subprocess.run(["fuser", str(path)], capture_output=True,
                           text=True, timeout=5,
                           env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return True
    return p.returncode != 1 or bool(p.stdout.strip() or p.stderr.strip())


def recover(path):
    def defer(reason):
        print("GIT_INDEX_LOCK_DEFERRED=" + reason, flush=True)
        return RETRY

    try:
        initial = path.lstat()
    except FileNotFoundError:
        return 0

    if (not stat.S_ISREG(initial.st_mode) or initial.st_uid != os.getuid()
            or initial.st_nlink != 1 or initial.st_size != 0):
        return defer("not an empty private regular lock; original preserved")
    if time.time_ns() - initial.st_mtime_ns < MIN_AGE_SECONDS * 10**9:
        return defer("recent lock; automatic retry")
    # Git can briefly close its lock fd before renaming. Check both open
    # handles and Git processes, twice, before moving an unchanged inode.
    for attempt in range(2):
        if apparent_owner(path) or git_process_present():
            return defer("active owner or owner inspection unavailable")
        try:
            if fingerprint(path.lstat()) != fingerprint(initial):
                return defer("lock changed during inspection")
        except FileNotFoundError:
            return 0
        if attempt == 0:
            time.sleep(1)

    destination = Path(tempfile.mkdtemp(prefix="sterling-lock-recovery-",
                                        dir=path.parent)) / "index.lock"
    try:
        if fingerprint(path.lstat()) != fingerprint(initial):
            destination.parent.rmdir()
            return defer("lock changed before quarantine")
        os.rename(path, destination)
    except FileNotFoundError:
        destination.parent.rmdir()
        return 0
    except OSError:
        destination.parent.rmdir()
        raise

    # Rename changes ctime. Confirm the original inode and content size.
    after = destination.lstat()
    if (after.st_dev, after.st_ino, after.st_size) != (
            initial.st_dev, initial.st_ino, initial.st_size):
        # Never overwrite a newly acquired native Git lock.
        try:
            os.link(destination, path, follow_symlinks=False)
        except OSError:
            pass
        return defer("unexpected quarantine identity; inspect " + str(destination))
    print("GIT_INDEX_LOCK_RECOVERED=" + str(destination), flush=True)
    return 0


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: recover_git_index_lock.py ABSOLUTE_INDEX_LOCK")
    path = Path(sys.argv[1])
    if not path.is_absolute() or path.name != "index.lock":
        raise SystemExit("expected an absolute Git index.lock path")
    raise SystemExit(recover(path))


if __name__ == "__main__":
    main()
