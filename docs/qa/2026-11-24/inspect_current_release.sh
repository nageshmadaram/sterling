#!/usr/bin/env bash
set -uo pipefail
export SYSTEMD_PAGER=cat GIT_PAGER=cat
cd "$HOME/Sterling" || exit 2

printf 'CHECKOUT '; git rev-parse HEAD
git status --short
df -h /
for service in sterling-backend.service sterling-web.service; do
  printf '\n%s\n' "$service"
  systemctl --user --no-pager show "$service" \
    -p ActiveState -p SubState -p MainPID
done

python3 - <<'PY'
import json, pathlib, subprocess, urllib.error, urllib.request
source_sha = "c8c30e39cdf85073c0dc7a14f2ff610e9bec1111"
ns = {"__file__": str(pathlib.Path.cwd() / "scripts/release_probe.py"),
      "__name__": "sterling_readonly_probe"}
source = subprocess.check_output(
    ["git", "show", source_sha + ":scripts/release_probe.py"], text=True)
exec(compile(source, ns["__file__"], "exec"), ns)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
checks = [("backend", "http://127.0.0.1:8000/api/v1/health/live", "backend_sha")]
for label, origin in [
    ("local", "http://127.0.0.1:5180"),
    ("dev", "http://127.0.0.1:5174"),
    ("public", "https://www.sterlinghq.me"),
]:
    checks.extend([
        (label + "-health", origin + "/__sterling_web_health", "release_commit"),
        (label + "-build", origin + "/sterling-build.json", "sha"),
    ])
failed = False
for label, url, field in checks:
    try:
        headers = {"User-Agent": "Sterling-Presentation-Release/1",
                   "Accept": "application/json", "Cache-Control": "no-cache",
                   **ns["probe_headers"](url)}
        with opener.open(urllib.request.Request(url, headers=headers), timeout=12) as r:
            value = json.load(r).get(field)
            print(json.dumps({"check": label, "http": r.status, "sha": value}))
            failed |= not isinstance(value, str) or len(value) != 40
    except urllib.error.HTTPError as e:
        print(json.dumps({"check": label, "http": e.code}))
        failed = True
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"check": label, "error": type(e).__name__}))
        failed = True
raise SystemExit(1 if failed else 0)
PY
probe_status=$?
./scripts/sterlingctl safe status
safe_status=$?
(( probe_status == 0 )) || exit "$probe_status"
exit "$safe_status"
