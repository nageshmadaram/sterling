#!/usr/bin/env bash
# One-shot publication of an ALREADY BUILT, immutable frontend release.
# Preserves the running broker backend and current Cloudflare tunnel.
# Run from ~/Sterling after reviewing the merged origin/main commit.
set -Eeuo pipefail
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
umask 077
source "$ROOT/scripts/web_release_lock.sh"
sterling_web_release_lock
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0
umask 077

[[ -f scripts/sterling_stack.py && -f sterling.sh ]] || {
  echo "BLOCKED: Not the Sterling checkout" >&2
  exit 2
}
[[ ! -L scripts && -d scripts ]] || {
  echo "BLOCKED: Untrusted scripts directory" >&2
  exit 2
}
# Do not let a full disk compromise the broker's journals or databases.
free_kib="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$free_kib" =~ ^[0-9]+$ ]] && (( free_kib >= 2097152 )) || {
  echo "BLOCKED: Less than 2 GiB free; leave existing release running" >&2
  exit 2
}

timeout 90s git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
target="$(git rev-parse --verify 'refs/remotes/origin/main^{commit}')"
[[ "$target" =~ ^[a-f0-9]{40}$ ]] || {
  echo "BLOCKED: Remote main identity is invalid" >&2
  exit 2
}
if [[ -n "${STERLING_DEPLOY_EXPECTED_SHA:-}" && "$target" != "$STERLING_DEPLOY_EXPECTED_SHA" ]]; then
  echo "BLOCKED: origin/main moved during the pinned presentation deploy" >&2
  exit 2
fi

# Import the reviewed publisher from the immutable Git revision, not a dirty
# working tree. The temporary module is a sibling of the canonical script,
# so its ROOT and STATE still target the existing running presentation stack.
temp="$(mktemp "$ROOT/scripts/.sterling-promote-ui-XXXXXXXX.py")"
trap 'rm -f "$temp"' EXIT
git show "$target:scripts/sterling_stack.py" > "$temp"
[[ -s "$temp" ]] || {
  echo "BLOCKED: Publisher source missing from target commit" >&2
  exit 2
}

python_bin="$ROOT/backend/.venv/bin/python"
[[ -x "$python_bin" ]] || python_bin="$(command -v python3)"
# Validate the *entire* reviewed manager source before executing it. Parse
# from bytes without generating .pyc or touching a running service.
if ! "$python_bin" - "$temp" <<'PY'
import ast
import pathlib
import sys

try:
    target = pathlib.Path(sys.argv[1])
    ast.parse(target.read_text(encoding="utf-8"), filename=str(target))
except (OSError, SyntaxError, UnicodeError) as error:
    print(f"BLOCKED: reviewed publisher Python syntax invalid: {type(error).__name__}", file=sys.stderr)
    raise SystemExit(2)
PY
then
  exit 2
fi
echo "Reviewed remote target: ${target:0:12}"
echo "Promotion: immutable, prebuilt UI only; no backend restart or tunnel rotation"
"$python_bin" "$temp" promote-ui --port 5180
