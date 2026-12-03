#!/usr/bin/env bash
# Offline exact-commit acceptance; does not start services, read production
# .env, access the broker, publish a frontend or change the live checkout.
set -Eeuo pipefail
umask 077
export GIT_OPTIONAL_LOCKS=0 GIT_TERMINAL_PROMPT=0
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
TARGET="${1:?usage: bash scripts/verify_release_ops_candidate.sh FULL_SHA}"
[[ "$TARGET" =~ ^[a-f0-9]{40}$ ]] || { echo "BLOCKED: full SHA required" >&2; exit 2; }
[[ "$(git rev-parse "$TARGET^{commit}")" == "$TARGET" ]] || exit 2
PYTHON="${STERLING_PYTHON:-$ROOT/backend/.venv/bin/python}"
[[ -x "$PYTHON" ]] || { echo "BLOCKED: existing test interpreter unavailable" >&2; exit 2; }
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/sterling-release-ops-XXXXXXXX")"
trap 'rm -rf -- "$STAGE"' EXIT
trap 'printf "BLOCKED: offline candidate check failed at line %s\n" "$LINENO" >&2' ERR
FILES=(
  .gitignore
  scripts/sterlingctl
  scripts/activate_reviewed_presentation.sh
  scripts/deploy_backend_compatible_media.sh
  scripts/deploy_presentation.sh
  scripts/promote_prebuilt_ui.sh
  scripts/web_release_lock.sh
  scripts/operator_progress.py
  scripts/release_checkpoint.py
  scripts/release_probe.py
  scripts/sterling_release.py
  scripts/web_entrypoint.py
  scripts/tests/test_operator_progress.py
  scripts/tests/test_release_probe.py
  scripts/tests/test_sterling_release_v2.py
  scripts/tests/test_web_release_reliability.py
  scripts/tests/test_routine_deployment_recovery.py
  scripts/tests/test_frozen_restore_deploy_contract.py
  scripts/recover_frozen_identity_and_deploy.sh
  scripts/maintenance_reuse.py
  scripts/deploy_apex_history_20261203.sh
)
echo "Candidate: $TARGET"
echo "=== Isolated immutable source ==="
git archive "$TARGET" "${FILES[@]}" | tar -xf - -C "$STAGE"
cd "$STAGE"
echo "=== Shell syntax ==="
for file in scripts/sterlingctl scripts/activate_reviewed_presentation.sh \
            scripts/deploy_backend_compatible_media.sh scripts/deploy_presentation.sh \
            scripts/promote_prebuilt_ui.sh scripts/web_release_lock.sh \
            scripts/recover_frozen_identity_and_deploy.sh scripts/deploy_apex_history_20261203.sh; do
  bash -n "$file"
  echo "PASS $file"
done
echo "=== Python syntax (including quoted Python heredocs) ==="
"$PYTHON" - <<'PY'
import ast
from pathlib import Path
import re
for path in Path("scripts").rglob("*.py"):
    ast.parse(path.read_text(), filename=str(path))
for path in [Path("scripts/sterlingctl"), *Path("scripts").glob("*.sh")]:
    text = path.read_text()
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.search(r"<<\s*'(?P<tag>PY[A-Z0-9_]*)'", line)
        if not match:
            continue
        tag = match.group("tag")
        end = next((i for i in range(index + 1, len(lines)) if lines[i] == tag), None)
        if end is None:
            raise ValueError(f"Missing heredoc delimiter in {path}:{index + 1}")
        ast.parse("\n".join(lines[index + 1:end]), filename=f"{path}:{index + 1}")
    if path.name == "sterlingctl":
        match = re.search(r'\$PYTHON" -u -c \'\n(.*?)\n\'', text, re.S)
        if match is None:
            raise ValueError("sterlingctl Python dispatcher missing")
        ast.parse(match.group(1), filename=f"{path}:run_py")
print("PYTHON SYNTAX: PASS")
PY
echo "=== Offline regression tests ==="
export PYTHONPATH="$STAGE" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
"$PYTHON" -m pytest -q scripts/tests/test_operator_progress.py \
  scripts/tests/test_release_probe.py scripts/tests/test_sterling_release_v2.py \
  scripts/tests/test_web_release_reliability.py \
  scripts/tests/test_routine_deployment_recovery.py \
  scripts/tests/test_frozen_restore_deploy_contract.py
"$PYTHON" scripts/maintenance_reuse.py --self-test
echo "=== Exact generated-artifact ignore rule ==="
git init -q
PIN="scripts/.sterling-web-$(printf '%040d' 0).py"
git check-ignore --no-index -q "$PIN"
if git check-ignore --no-index -q scripts/.sterling-web-not-a-sha.py; then
  echo "BLOCKED: generated artifact rule is too broad" >&2
  exit 2
fi
echo "GENERATED ARTIFACT RULE: PASS"
echo "RELEASE OPERATIONS OFFLINE ACCEPTANCE: PASS"
echo "CANDIDATE=$TARGET"
echo "No services, live state or trading permissions changed."
