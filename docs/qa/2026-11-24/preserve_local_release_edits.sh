#!/usr/bin/env bash
# Preserve the two observed local source edits and report bounded QA summaries.
# Never installs templates, changes refs, restarts services or changes trading.
set -Eeuo pipefail
umask 077
cd "$HOME/Sterling"
python3 - <<'PY'
import hashlib, json, os, pathlib, re, stat, subprocess, tempfile

root = pathlib.Path.cwd().resolve()
paths = [
    pathlib.Path("backend/app/media_templates/tv.html"),
    pathlib.Path("scripts/.sterling-web-5cce9efbcd1442619f8ff34e3aff6e2b746bf428.py"),
]
sources = []
for relative in paths:
    path = root / relative
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid():
            raise SystemExit("BLOCKED: unexpected source ownership/type: " + str(relative))
        if metadata.st_size > 4 * 1024 * 1024:
            raise SystemExit("BLOCKED: source exceeds diagnostic limit")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(4 * 1024 * 1024 + 1)
        if len(data) != metadata.st_size:
            raise SystemExit("BLOCKED: source changed while reading")
    finally:
        os.close(fd)
    sources.append((relative, data, metadata))

parent = root / ".runtime/maintenance-evidence"
parent.mkdir(parents=True, exist_ok=True)
evidence = pathlib.Path(tempfile.mkdtemp(prefix="release-preserve-20261124-", dir=parent))
rows = []
for relative, data, metadata in sources:
    destination = evidence / relative.name
    with destination.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    path = root / relative
    current = path.stat(follow_symlinks=False)
    current_data = path.read_bytes() if stat.S_ISREG(current.st_mode) else b""
    stable = ((metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns)
              == (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
              and current_data == data)
    row = {"path": str(relative), "sha256": hashlib.sha256(data).hexdigest(),
           "git_blob": subprocess.check_output(
               ["git", "hash-object", "--stdin"], input=data).decode().strip(),
           "stable": stable}
    rows.append(row)
    if not stable:
        print("EVIDENCE=" + str(evidence))
        raise SystemExit("BLOCKED: source changed; snapshot retained, do not install anything")
matches = []
for label, ref in [
    ("installed-backend", "da35478086d324173b2033c01e79681c234f8845"),
    ("published-ui", "c8c30e39cdf85073c0dc7a14f2ff610e9bec1111"),
    ("main-review", "b535eca9bbcfc840f6f421404b0b447d9b925552"),
    ("candidate", "a9d8454fdce2b96a9af2b9570de2848516330a9c"),
]:
    result = subprocess.run(["git", "rev-parse", "--verify", ref + ":" + str(paths[0])],
                            capture_output=True, text=True)
    known = result.stdout.strip() if result.returncode == 0 else None
    matches.append({"source": label, "available": known is not None,
                    "tv_matches": known == rows[0]["git_blob"] if known else None})
summary = {"files": rows, "tv_comparison": matches}
(evidence / "snapshot.json").write_text(json.dumps(summary, indent=2) + "\n")
print("EVIDENCE=" + str(evidence))
print(json.dumps(summary))

logs = []
for directory in (root / ".runtime/qa", parent):
    if not directory.is_dir():
        continue
    result = subprocess.run(["rg", "--files", "--hidden", "-g", "*.log", str(directory)],
                            capture_output=True, text=True)
    if result.returncode not in (0, 1):
        print("QA_LOG_SCAN_UNAVAILABLE=" + str(directory))
        continue
    for name in result.stdout.splitlines():
        if re.search(r"pr764|hls|native|navigation|media|iphone|webkit", name, re.I):
            path = pathlib.Path(name)
            try:
                info = path.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid():
                    logs.append((info.st_mtime, path))
            except FileNotFoundError:
                pass
for _, path in sorted(logs, reverse=True)[:12]:
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 2 * 1024 * 1024))
            text = stream.read().decode("utf-8", errors="replace")
    except OSError:
        continue
    lines = re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines()
    headers = [line.strip()[:350] for line in lines
               if re.match(r"^\s*(?:FAIL(?:ED)?\s|[×✘]\s|\d+\)\s+\[)", line)]
    print(json.dumps({"qa_log": str(path.relative_to(root)),
                      "failure_headers": headers[-12:]}))
print("PRESERVED_ONLY: no source installation or deployment attempted.")
PY
