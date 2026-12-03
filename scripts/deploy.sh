#!/usr/bin/env bash
# Sterling private-development deploy: one command, no mandatory reviews/tests
# or full recovery jobs. The normal runtime trading safeguards remain active.
set -Eeuo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 SYSTEMD_PAGER=cat GIT_PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
ROOT="$(pwd -P)"
fail() { printf 'DEPLOY NOT COMPLETE: %s\n' "$*" >&2; exit 2; }
mode="${1:-}"
[[ $# -le 1 && ( -z "$mode" || "$mode" == --install || "$mode" == --poll ) ]] || fail 'Usage: bash scripts/deploy.sh [--install|--poll]'
if [[ "$mode" == --install ]]; then
  # The installed timer invokes the same checked-out deployment command.
  # No additional repository clone, backup job, or CI runner is created.
  [[ "$(realpath "$HOME/Sterling")" == "$ROOT" ]] || fail 'Install on the Sterling host at ~/Sterling'
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/sterling-routine-deploy.service" <<'UNIT'
[Unit]
Description=Sterling private-development main branch publisher
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=%h/Sterling
ExecStart=/bin/bash scripts/deploy.sh --poll
TimeoutStartSec=25min
UNIT
  cat > "$HOME/.config/systemd/user/sterling-routine-deploy.timer" <<'UNIT'
[Unit]
Description=Follow Sterling main after Git push

[Timer]
OnActiveSec=60s
OnUnitInactiveSec=60s
Unit=sterling-routine-deploy.service

[Install]
WantedBy=timers.target
UNIT
  # Enable only after the source checkout contains this entrypoint.
fi
exec 9>"${XDG_RUNTIME_DIR:?}/sterling-routine-deploy.lock"
if ! flock -n 9; then
  [[ "$mode" == --poll ]] && exit 0
  fail 'A deployment is already running'
fi
[[ "$(git branch --show-current)" == main ]] || fail 'Production checkout must be on main'
git diff --quiet HEAD -- && git diff --cached --quiet || fail 'Preserving local tracked changes; commit them first'
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
target="$(git rev-parse 'origin/main^{commit}')"
head="$(git rev-parse HEAD)"
git merge-base --is-ancestor "$head" "$target" || fail 'Local main has diverged; no forced overwrite'
backend_sha() {
  curl -fsS --max-time 8 http://127.0.0.1:8000/api/v1/health/live |
    python3 -c 'import json,re,sys; d=json.load(sys.stdin); s=d.get("backend_sha",""); assert d.get("alive") is True and re.fullmatch("[0-9a-f]{40}",s); print(s)'
}
running="$(backend_sha)" || fail 'Backend health unavailable; preserve current services and trading protection'
git merge-base --is-ancestor "$running" "$target" || fail 'Running backend is not an ancestor of main'
if ! git diff --quiet "$running" "$target" -- backend/requirements.txt backend/requirements.lock.txt backend/alembic backend/alembic.ini deploy/systemd; then
  fail 'Dependency, explicit database migration or service-unit change requires its installation/migration procedure; no automatic backup or restart'
fi
restart=false
if ! git diff --quiet "$running" "$target" -- backend scripts/serve_frontend.mjs frontend/vite.config.ts frontend/buildBackendFingerprint.ts frontend/src/utils/api.ts frontend/src/appearance/preferences.ts; then
  restart=true
fi
if [[ "$restart" == true ]]; then
  # Read safety and fresh exposure using the current on-disk backend code,
  # not a cached green dashboard or the new unstarted implementation.
  git diff --quiet "$running" "$head" -- backend || fail 'Running backend source differs from checkout; reconcile before restart'
  STERLING_ROOT="$ROOT" bash -c "$(git show "$target:scripts/sterlingctl")" sterlingctl restart-ready
  [[ "$(backend_sha)" == "$running" ]] || fail 'Backend changed while reading restart safety'
fi
if [[ "$head" != "$target" ]]; then
  git merge --ff-only "$target"
fi
if [[ "$mode" == --install ]]; then
  systemctl --user daemon-reload
  systemctl --user enable --now sterling-routine-deploy.timer
  printf '%s\n' 'Automatic main-branch deployment timer enabled.'
fi
if [[ "$restart" == true ]]; then
  printf 'Restarting halted backend for %s\n' "$target"
  systemctl --user restart --no-block sterling-backend.service
  deadline=$((SECONDS+180))
  until [[ "$(backend_sha 2>/dev/null || true)" == "$target" ]]; do
    (( SECONDS < deadline )) || fail 'Backend did not report target identity; inspect service journal'
    sleep 3
  done
fi
# A healthy already-published build needs no repeated npm build or restart.
# The existing publisher performs atomic build promotion and public checks.
if python3 - "$target" <<'PY'
import json, subprocess, sys
try:
    s=json.loads(subprocess.check_output(["./sterling.sh","status"],timeout=12))
    assert s.get("release_ref")=="origin/main" and s.get("release_auto_fetch") is True
    from scripts.sterling_release import verified_local
    assert s.get("release_commit")==sys.argv[1] and verified_local(sys.argv[1])
except Exception:
    sys.exit(1)
PY
then
  if [[ "$mode" == --poll ]]; then
    # No rebuild/restart for an already serving release. Cleanup verifies public
    # identity itself and does nothing when no safely merged candidates exist.
    python3 scripts/cleanup_merged_branches.py "$target" || echo 'Branch cleanup deferred; deployment unchanged' >&2
    exit 0
  fi
  python3 scripts/sterling_release.py verify --sha "$target"
else
  python3 scripts/sterling_release.py deploy --sha "$target" --yes --updates auto --ci advisory --public required
fi
printf 'DEPLOYED=%s\n' "$target"
python3 scripts/cleanup_merged_branches.py "$target" || echo 'Branch cleanup deferred; deployment unchanged' >&2
printf '%s\n' 'No full tests, CI approval, independent review, backup capture or restore drill requested by routine deploy.'
