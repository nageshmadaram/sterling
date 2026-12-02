"""Pure helpers for verifying the effective web-only systemd entrypoint.

Do not rewrite arbitrary operator-owned drop-ins, or infer that a filename
wins without checking systemd's loaded ExecStart after daemon-reload.
"""
from __future__ import annotations

from pathlib import Path
import re
import shlex

# One stable managed slot. Other configuration (including the SD-card mount
# dependencies and Cloudflare transport) stays in its original files.
SLOT = "z" * 96 + "-sterling-reviewed-web.conf"
MARKER = "# Sterling managed canonical web entrypoint"
PIN = re.compile(r"\.sterling-web-[a-f0-9]{40}\.py")
FLAGS = (["run", "--skip-build"], ["run", "--skip-build", "--dev"])


def parse_execstart(value: str) -> list[str]:
    matches = re.findall(r"argv\[\]=(.*?)\s+;", value)
    if len(matches) != 1:
        raise ValueError("Expected one effective ExecStart")
    return shlex.split(matches[0])


def reviewed_argv(current: list[str], root: Path, pin: Path) -> list[str]:
    root = root.resolve()
    interpreter = root / "backend/.venv/bin/python"
    if len(current) not in (4, 5):
        raise ValueError("Unrecognized web entrypoint length")
    if Path(current[0]).resolve() != interpreter.resolve():
        raise ValueError("Unrecognized web interpreter")
    source = Path(current[1])
    if source.parent.resolve() != root / "scripts":
        raise ValueError("Web manager outside source directory")
    if not (PIN.fullmatch(source.name) or source.name == "sterling_stack.py"):
        raise ValueError("Unrecognized web manager")
    if current[2:] not in FLAGS:
        raise ValueError("Unrecognized web startup flags")
    if pin.parent.resolve() != root / "scripts" or not PIN.fullmatch(pin.name):
        raise ValueError("Invalid reviewed manager")
    result = [str(interpreter), str(pin), *current[2:]]
    if not all(re.fullmatch(r"[A-Za-z0-9_./-]+", part) for part in result):
        raise ValueError("Systemd escaping required; refusing ambiguous entrypoint")
    return result


def managed_slot(directory: Path, active_paths: list[Path], root: Path) -> Path:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Unsafe web drop-in directory")
    slot = directory / SLOT
    # Refuse, before any config mutation, rather than create a new ever-longer
    # file or delete a higher-priority operator-controlled configuration.
    conflicts = [p.name for p in active_paths
                 if p.name >= SLOT and p != slot]
    if conflicts:
        raise ValueError("Higher-priority web override: " + ", ".join(conflicts))
    if slot.is_symlink() or (slot.exists() and not slot.is_file()):
        raise ValueError("Unsafe managed web drop-in")
    if slot.exists():
        lines = slot.read_text().splitlines()
        if (len(lines) != 4 or lines[:3] != [MARKER, "[Service]", "ExecStart="]
                or not lines[3].startswith("ExecStart=")):
            raise ValueError("Existing managed slot contains unknown directives")
        old = shlex.split(lines[3].split("=", 1)[1])
        if len(old) < 2:
            raise ValueError("Existing managed slot is malformed")
        reviewed_argv(old, root, Path(old[1]))
    return slot


def render_dropin(argv: list[str]) -> str:
    return MARKER + "\n[Service]\nExecStart=\nExecStart=" + " ".join(argv) + "\n"


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "check"))
    parser.add_argument("root", type=Path)
    parser.add_argument("pin", type=Path)
    parser.add_argument("current")
    parser.add_argument("directory", type=Path)
    parser.add_argument("active_paths")
    parser.add_argument("--expected")
    args = parser.parse_args()
    try:
        current = parse_execstart(args.current)
        desired = reviewed_argv(current, args.root, args.pin)
        if args.action == "plan":
            slot = managed_slot(args.directory,
                                [Path(p) for p in shlex.split(args.active_paths)],
                                args.root)
            print(slot)
            print(" ".join(desired))
        else:
            if current != desired or " ".join(current) != args.expected:
                raise ValueError("Effective web ExecStart mismatch")
    except (OSError, ValueError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
