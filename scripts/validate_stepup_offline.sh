#!/usr/bin/env bash
# Run only in a previously created isolated research worktree. Never deploy.
set -Eeuo pipefail
umask 077
export GIT_OPTIONAL_LOCKS=0 GIT_TERMINAL_PROMPT=0
export GIT_PAGER=cat SYSTEMD_PAGER=cat
ROOT="$(cd -P "$HOME/Sterling" && pwd)"
FIX="${1:?full reliability commit SHA required}"
RESEARCH="${2:?full research commit SHA required}"
RUN="${3:?existing isolated evidence directory required}"
DAY="${4:?completed session date required}"
CAP="${5:?capture directory required}"
TAPE="${6:?ticker tape required}"
PY="$ROOT/backend/.venv/bin/python"
phase=preflight
fail() { echo "BLOCKED PHASE=$phase: $*" >&2; exit 2; }
trap 'rc=$?; echo "VALIDATION_FAILED PHASE=$phase EXIT=$rc" >&2; exit "$rc"' ERR
[[ "$FIX" =~ ^[0-9a-f]{40}$ && "$RESEARCH" =~ ^[0-9a-f]{40}$ ]] || fail "immutable source SHAs required"
[[ "$DAY" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || fail "invalid session date"
RUN="$(realpath -e "$RUN")"
WORK="$RUN/fixes"
[[ "$RUN" == "$ROOT"/.runtime/stepup-offline-validation-* ]] || fail "unexpected validation directory"
[[ -d "$WORK" && ! -L "$WORK" && -x "$PY" ]] || fail "missing research worktree or Python"
[[ "$(git -C "$WORK" rev-parse --show-toplevel)" == "$WORK" ]] || fail "not an isolated worktree"
[[ "$(git -C "$WORK" rev-parse --git-dir)" != "$(git -C "$ROOT" rev-parse --git-dir)" ]] || fail "production checkout refused"
[[ -z "$(git -C "$WORK" branch --show-current)" ]] || fail "detached worktree required"
[[ -z "$(git -C "$WORK" status --porcelain --untracked-files=normal)" ]] || fail "preserve local worktree changes first"
for file in "$CAP/paired.jsonl" "$CAP/option-universe.json" "$CAP/capture-summary.json" "$TAPE"; do
    [[ -f "$file" && -s "$file" ]] || fail "missing market evidence: $file"
done
for unit in \
    "sterling-stepup-capture-recovery-$DAY.service" \
    "sterling-stepup-option-capture-$DAY.service" \
    "sterling-stepup-evaluation-$DAY.service"; do
    state="$(systemctl --user show "$unit" -p ActiveState --value)"
    case "$state" in inactive|failed) ;; *) fail "$unit is $state";; esac
done
check_space() {
    local free
    free="$(df -Pk "$RUN" | awk 'NR==2 {print $4}')"
    [[ "$free" =~ ^[0-9]+$ && "$free" -ge 3145728 ]] || fail "3 GiB SD card reserve required"
}
check_space
# Serialize retries of this existing worktree. Never acquire or remove Git's
# native index.lock, nor stop the production deployment service.
exec 9>"$RUN/offline-validation.flock"
flock -n 9 || fail "another offline validation holds this worktree"
ATTEMPT="$(mktemp -d "$RUN/attempt-XXXXXX")"
mkdir -p "$ATTEMPT/home" "$ATTEMPT/tmp" "$ATTEMPT/state"
echo "EVIDENCE_DIRECTORY=$ATTEMPT"
offline() {
    env -i PATH=/usr/bin:/bin HOME="$ATTEMPT/home" TMPDIR="$ATTEMPT/tmp" \
        GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
        PYTHONPATH="$WORK/backend:$WORK" STERLING_ROOT="$WORK" \
        STERLING_STATE_ROOT="$ATTEMPT/state" \
        STERLING_DB_PATH="$ATTEMPT/state/research.sqlite3" \
        STERLING_LIVE_EXECUTION=0 "$PY" "$@"
}
switch_exact() {
    local target="$1"
    [[ -z "$(git -C "$WORK" status --porcelain --untracked-files=normal)" ]] || fail "dirty isolated source"
    git -C "$WORK" cat-file -e "$target^{commit}"
    git -C "$WORK" switch --detach "$target"
    [[ "$(git -C "$WORK" rev-parse HEAD)" == "$target" ]] || fail "wrong source commit"
}
phase=regression
switch_exact "$FIX"
bash -n "$WORK/scripts/deploy.sh"
(
    cd "$WORK/backend"
    offline -m pytest -q -p no:cacheprovider \
        tests/unit/test_readonly_git_index.py \
        tests/unit/test_stepup_signals.py \
        tests/unit/test_stepup_next.py \
        tests/unit/test_stepup_ticker_audit.py
) 2>&1 | tee "$ATTEMPT/regression.log"
echo "REGRESSION=PASS"
phase=ticker_audit
check_space
offline "$WORK/backend/scripts/audit_stepup_ticker_history.py" \
    --day "$DAY" --tape "$TAPE" \
    --output "$ATTEMPT/ticker-audit.json" --commit "$FIX" \
    2>&1 | tee "$ATTEMPT/ticker-audit.log"
phase=profitability
check_space
switch_exact "$RESEARCH"
offline "$WORK/backend/scripts/validate_stepup_research.py" \
    --day "$DAY" --capture "$CAP" --tape "$TAPE" \
    --output "$ATTEMPT/results" --commit "$RESEARCH" \
    2>&1 | tee "$ATTEMPT/research.log"
echo "VALIDATION_COMPLETE=YES"
echo "DEPLOYMENT=NOT_PERFORMED"
echo "UPLOAD_TICKER=$ATTEMPT/ticker-audit.json"
echo "UPLOAD_COMPARISON=$ATTEMPT/results/unified-results.json"
