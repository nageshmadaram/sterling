#!/usr/bin/env python3
"""Opt-in Linux write containment for managed Sterling subprocesses.

Landlock ABI >= 3 is required (including truncate and cross-directory moves).
Reads and ordinary network operations are unchanged. This is not a complete
security sandbox: inherited descriptors, IPC, and filesystem metadata changes
outside the handled Landlock rights are not covered.
"""
import argparse
import ctypes
import errno
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from sterling_storage_card import StorageError, load_config
from sterling_card_workspace import require_workspace_paths

# Linux x86-64 and arm64 have the same Landlock syscall numbers.
CREATE_RULESET, ADD_RULE, RESTRICT_SELF = 444, 445, 446
WRITE_FILE = 1 << 1
TRUNCATE = 1 << 14
WRITE_RIGHTS = WRITE_FILE | sum(1 << n for n in range(4, 15))


class Ruleset(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class PathRule(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def kernel():
    if sys.platform != "linux" or platform.machine() not in ("x86_64", "aarch64"):
        raise StorageError("unsupported Landlock architecture")
    lib = ctypes.CDLL(None, use_errno=True)
    lib.syscall.restype = ctypes.c_long
    return lib


def checked(result):
    if result < 0:
        raise OSError(ctypes.get_errno(), "Landlock operation refused")
    return result


def abi_version(lib):
    return checked(lib.syscall(CREATE_RULESET, ctypes.c_void_p(),
                               ctypes.c_size_t(0), ctypes.c_uint(1)))


def restrict_writes(mount):
    # A mounted child filesystem could otherwise inherit a writable rule
    # despite being physically separate from the verified card.
    targets = subprocess.check_output(
        ["findmnt","-rn","-R","-M",str(mount),"-o","TARGET"],
        text=True,timeout=10).splitlines()
    if targets != [str(mount)]:
        raise StorageError("unexpected nested or ambiguous card mounts")
    lib = kernel()
    if abi_version(lib) < 3:
        raise StorageError("Landlock ABI 3 or later required")
    attrs = Ruleset(WRITE_RIGHTS)
    ruleset = checked(lib.syscall(CREATE_RULESET, ctypes.byref(attrs),
                                 ctypes.c_size_t(ctypes.sizeof(attrs)), ctypes.c_uint(0)))
    try:
        for path, rights in ((mount, WRITE_RIGHTS), (Path("/dev/null"), WRITE_FILE)):
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW)
            try:
                rule = PathRule(rights, fd)
                checked(lib.syscall(ADD_RULE, ctypes.c_int(ruleset), ctypes.c_int(1),
                                    ctypes.byref(rule), ctypes.c_uint(0)))
            finally:
                os.close(fd)
        # PR_SET_NO_NEW_PRIVS. Policy is inherited by exec and descendants.
        checked(lib.prctl(38, 1, 0, 0, 0))
        checked(lib.syscall(RESTRICT_SELF, ctypes.c_int(ruleset), ctypes.c_uint(0)))
    finally:
        os.close(ruleset)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--probe", action="store_true")
    modes.add_argument("--self-test", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        config = load_config(Path.home()/".config/sterling/storage-card.json")
        mount = require_workspace_paths(config, [Path.cwd()])
        if args.probe:
            # No write or application launch. A successful ABI query alone
            # is not a proof that a restricted process can run the workload.
            abi=abi_version(kernel())
            if abi < 3:
                raise StorageError("Landlock ABI 3 or later required")
            print("LANDLOCK_ABI="+str(abi))
            return 0
        if args.self_test:
            marker = Path.home()/".config/sterling/storage-card.json"
            if marker.stat().st_dev != Path("/").stat().st_dev:
                raise StorageError("root-backed marker required for this self-test")
            # Establish ordinary write-open permission without altering the
            # marker contents. Then require the kernel to deny the same open.
            os.close(os.open(marker, os.O_WRONLY | os.O_NOFOLLOW))
            restrict_writes(mount)
            try:
                fd = os.open(marker, os.O_WRONLY | os.O_NOFOLLOW)
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EPERM):
                    raise
            else:
                os.close(fd)
                raise StorageError("root write-open unexpectedly allowed")
            with tempfile.TemporaryDirectory(prefix=".sterling-write-proof-",dir=Path.cwd()) as name:
                path=Path(name)/"probe"
                path.write_bytes(b"card-only probe")
                path.write_bytes(b"replacement")
                path.rename(Path(name)/"renamed")
            print("CARD_WRITE_SELF_TEST=PASS ROOT_MARKER_UNCHANGED")
            return 0
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        if not command or not Path(command[0]).is_absolute():
            raise StorageError("absolute executable required")
        restrict_writes(mount)
        os.execv(command[0], command)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print("CARD_WRITE_GUARD_BLOCKED:", type(exc).__name__, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
