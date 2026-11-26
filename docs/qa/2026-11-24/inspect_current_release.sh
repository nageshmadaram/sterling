#!/usr/bin/env bash
set -uo pipefail
export SYSTEMD_PAGER=cat GIT_PAGER=cat
cd "$HOME/Sterling" || exit 2

# Require an operator-selected immutable release; historical receipts are not
# defaults for the current deployment. This diagnostic never promotes a build.
: "${EXPECTED_BACKEND_SHA:?Set the expected running backend full SHA}"
: "${EXPECTED_FRONTEND_SHA:?Set the expected published frontend full SHA}"
export EXPECTED_BACKEND_SHA EXPECTED_FRONTEND_SHA
expected_pattern='^[0-9a-f]{40}$'
[[ "$EXPECTED_BACKEND_SHA" =~ $expected_pattern && "$EXPECTED_FRONTEND_SHA" =~ $expected_pattern ]] || exit 2

printf 'CHECKOUT '; git rev-parse HEAD
git status --short
df -h /
service_status=0
for service in sterling-backend.service sterling-web.service; do
  printf '\n%s\n' "$service"
  systemctl --user --no-pager show "$service" \
    -p ActiveState -p SubState -p MainPID || service_status=1
  state="$(systemctl --user show "$service" -p ActiveState --value)" || service_status=1
  pid="$(systemctl --user show "$service" -p MainPID --value)" || service_status=1
  [[ "$state" == active && "$pid" =~ ^[1-9][0-9]*$ ]] || service_status=1
done

python3 - <<'PY'
import json, os, pathlib, re, subprocess, urllib.error, urllib.request
def validate_identity(payload, field, expected):
    """Require a complete immutable identity and an exact release match."""
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise ValueError("Expected identity must be a full lowercase Git SHA")
    if not isinstance(payload, dict):
        raise ValueError("Health/build response must be a JSON object")
    actual = payload.get(field)
    if not isinstance(actual, str) or not re.fullmatch(r"[0-9a-f]{40}", actual):
        raise ValueError("Response identity is missing or malformed")
    if actual != expected:
        raise ValueError("Response identity does not match the pinned release")
    return actual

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
            expected = os.environ["EXPECTED_BACKEND_SHA" if label == "backend" else "EXPECTED_FRONTEND_SHA"]
            value = validate_identity(json.load(r), field, expected)
            print(json.dumps({"check": label, "http": r.status, "sha": value}))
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
(( service_status == 0 )) || exit "$service_status"
exit "$safe_status"
