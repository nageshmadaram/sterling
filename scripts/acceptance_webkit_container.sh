#!/usr/bin/env bash
# Offline WebKit acceptance without sudo/install-deps on the production host.
# Requirements: usable Podman / Docker; Node deps and built dist in a review checkout.
set -Eeuo pipefail

fail() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
frontend="${FRONTEND_DIR:-$here/../frontend}"
frontend="$(cd -- "$frontend" && pwd -P)" || fail "Frontend directory missing"
mode="${1:-all}"
case "$mode" in v3|lightv2|all) ;; *) fail "Usage: $0 [v3|lightv2|all]" ;; esac

image="mcr.microsoft.com/playwright:v1.64.1-resolute"
expected="${EXPECTED_BUILD_SHA:-}"
[[ "$expected" =~ ^[0-9a-f]{40}$ ]] || fail "Set EXPECTED_BUILD_SHA to the exact 40-character published frontend SHA"
[[ -f "$frontend/dist/sterling-build.json" ]] || fail "Missing built dist. Build the exact SHA in a separate review worktree first."
[[ -x "$frontend/node_modules/.bin/playwright" ]] || fail "Missing local Playwright; run npm ci in the isolated review worktree first."
actual="$(node -e 'const fs=require("node:fs"); console.log(JSON.parse(fs.readFileSync(process.argv[1],"utf8")).sha)' "$frontend/dist/sterling-build.json")"
[[ "$actual" == "$expected" ]] || fail "Build SHA mismatch: expected $expected, found $actual"
version="$(node -e 'console.log(require(process.argv[1]).version)' "$frontend/node_modules/@playwright/test/package.json")"
[[ "$version" == "1.64.1" ]] || fail "Playwright package $version does not match pinned container v1.64.1"

# No sudo, chmod of Docker socket, host apt, or install-deps.
runtime=""
for candidate in podman docker; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" info >/dev/null 2>&1; then
    runtime="$candidate"
    break
  fi
done
[[ -n "$runtime" ]] || fail "No usable Podman / Docker connection. Do not sudo or change Docker socket permissions; arrange an isolated runner."

free_kb() { df -Pk "$1" | awk 'NR==2 {print $4}'; }
[[ "$(free_kb "$HOME")" -ge 4194304 ]] || fail "At least 4 GiB free required on HOME filesystem"
if ! "$runtime" image inspect "$image" >/dev/null 2>&1; then
  [[ "$(free_kb /)" -ge 6291456 ]] || fail "At least 6 GiB free required before pulling Playwright container image"
  printf 'Pulling pinned image %s via %s\n' "$image" "$runtime"
  "$runtime" pull "$image"
fi

evidence="${EVIDENCE_DIR:-$HOME/sterling-webkit-$(date +%Y%m%d-%H%M%S)}"
mkdir -p -- "$evidence"
evidence="$(cd -- "$evidence" && pwd -P)"
[[ "$(free_kb "$evidence")" -ge 2097152 ]] || fail "Insufficient space for browser traces"
printf 'WebKit image: %s\nSource: %s\nBuild: %s\nEvidence: %s\n' "$image" "$frontend" "$actual" "$evidence"

# Network-isolated; test specs route their own fixtures. Production is not reached.
args=(run --rm --init --network none --read-only
  --cap-drop ALL --security-opt no-new-privileges
  --pids-limit 256 --memory 4g --shm-size 512m
  --user "$(id -u):$(id -g)"
  --tmpfs /tmp:rw,nosuid,exec,size=1536m
  --mount "type=bind,src=$frontend,dst=/work,readonly"
  --mount "type=bind,src=$evidence,dst=/evidence"
  --workdir /work
  --env CI=1 --env HOME=/tmp
  --env STELLAR_AUDIT_BROWSER=webkit
  "$image" npx --no-install playwright test --workers=1)

failures=0
run_suite() {
  local name="$1"
  shift
  printf '\n=== %s ===\n' "$name"
  if "$runtime" "${args[@]}" --output="/evidence/$name-results" "$@" >"$evidence/$name.log" 2>&1; then
    printf 'PASS %s\n' "$name"
  else
    local rc="$?"
    printf 'FAIL %s (exit %s)\n' "$name" "$rc"
    failures=$((failures + 1))
  fi
  tail -35 "$evidence/$name.log"
  printf 'Evidence: %s/%s.log\n' "$evidence" "$name"
}

if [[ "$mode" == "v3" || "$mode" == "all" ]]; then
  run_suite v3-webkit \
    --config=playwright.sterling-v3.config.ts --project=webkit \
    e2e/sterling-v3-login-acceptance.spec.ts \
    e2e/sterling-v3-mobile-acceptance.spec.ts \
    e2e/mobile-overlays-pr-report.spec.ts
fi
if [[ "$mode" == "lightv2" || "$mode" == "all" ]]; then
  run_suite lightv2-account-webkit \
    --config=playwright.stellar.config.ts \
    e2e/lightv2-release.spec.ts e2e/stellar-account.spec.ts
fi

printf '\n=== SUMMARY ===\nBuild SHA: %s\nFailed suites: %d\nEvidence: %s\n' "$actual" "$failures" "$evidence"
if ((failures)); then
  exit 1
fi
printf 'Offline WebKit selected suites passed; physical iPhone Safari, MFA/admin and public security acceptance are separate gates.\n'
