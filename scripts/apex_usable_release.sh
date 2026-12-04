#!/usr/bin/env bash
# Validate the exact candidate in isolation. Optional guarded publication uses
# the established maintenance deployment path, never live order authorization.
set -Eeuo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0 SYSTEMD_PAGER=cat
ROOT="$(realpath "$HOME/Sterling")"
MEDIA="/run/media/$USER/STERLING-CARD"
BASE=dca3fc5ff362208db8088f66717770209dae0e1f
TARGET="${1:?exact candidate SHA required}"
MODE="${2:---validate}"
BRANCH=engineering/apex-recorder-durability-20261204
REPO=nageshmadaram/sterling
PY="$ROOT/backend/.venv/bin/python"
fail(){ echo "BLOCKED: $* | EVIDENCE=${E:-not-created}" >&2; exit 2; }
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || fail "invalid candidate SHA"
[[ "$MODE" == --validate || "$MODE" == --apply ]] || fail "invalid mode"
mountpoint -q "$MEDIA" || fail "SD filesystem unavailable"
[[ -x "$PY" ]] || fail "existing backend interpreter unavailable"
cd "$ROOT"
E="$MEDIA/apex-usable-release-$TARGET"
[[ ! -L "$E" ]] || fail "unexpected evidence symlink"
mkdir -p "$E"
echo "EVIDENCE=$E"
trap 'echo "STOPPED at line $LINENO | EVIDENCE=$E" >&2' ERR
exec 8>"$E/runner.lock"
flock -n 8 || fail "candidate runner already active"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
git cat-file -e "$TARGET^{commit}"
git merge-base --is-ancestor "$BASE" "$TARGET"
git diff --check "$BASE" "$TARGET"
main="$(git rev-parse origin/main)"
if [[ "$main" != "$BASE" ]]; then
  [[ "$(git rev-parse "$main^{tree}")" == "$(git rev-parse "$TARGET^{tree}")" ]] || fail "main changed; do not publish a different tree"
fi
if [[ ! -f "$E/validated-sha" || "$(cat "$E/validated-sha")" != "$TARGET" ]]; then
  [[ "$(df -PB1 "$MEDIA" | awk 'NR==2{print $4}')" -ge 4294967296 ]] || fail "less than 4 GiB available for isolated validation"
  STAGE="$(mktemp -d "$E/stage.XXXXXXXX")"
  trap 'rm -rf -- "$STAGE"' EXIT
  mkdir -p "$STAGE/source" "$STAGE/home" "$STAGE/tmp" "$STAGE/state"
  git archive "$TARGET" | tar -xf - -C "$STAGE/source"
  [[ ! -e "$STAGE/source/backend/.env" && ! -L "$STAGE/source/backend/.env" ]] || fail "unexpected tracked backend environment"
  # The preceding candidate completed the entire APEX backend suite before
  # failing frontend parsing. Reuse that result only for identical backend
  # and supporting source trees; never treat a partial test run as passing.
  PRIOR=20fcd078370053db96f693a390d7c300c40418df
  PRIOR_LOG="$MEDIA/apex-usable-release-$PRIOR/backend.log"
  if git cat-file -e "$PRIOR^{commit}" 2>/dev/null &&
     git merge-base --is-ancestor "$PRIOR" "$TARGET" &&
     git diff --quiet "$PRIOR" "$TARGET" -- . ':!frontend' ':!scripts/apex_usable_release.sh' &&
     [[ -f "$PRIOR_LOG" && ! -L "$PRIOR_LOG" ]] &&
     grep -Eq '^351 passed, 1 warning in [0-9.]+s' "$PRIOR_LOG" &&
     ! grep -Eq '(^FAILED |^ERROR |^=+ FAILURES =+|[0-9]+ failed,)' "$PRIOR_LOG"
  then
    cp -- "$PRIOR_LOG" "$E/backend.log"
    printf '%s\n' "$PRIOR" > "$E/backend-evidence-source"
    echo "BACKEND_SOURCE_PARITY: PASS"
    echo "REUSED_BACKEND_REGRESSION: 351 passed (source $PRIOR)"
  else
    echo "=== Backend APEX regression ==="
    (cd "$STAGE/source/backend"; env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 TMPDIR="$STAGE/tmp" PYTHONPATH="$STAGE/source/backend:$STAGE/source" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STERLING_ROOT="$STAGE/source" STERLING_STATE_ROOT="$STAGE/state" STERLING_APEX_ADAPTIVE_PREVIEW=0 STERLING_APEX_DURABLE_WRITER=0 STERLING_APEX_RESEARCH_TAPE=0 timeout -k 10s 600s "$PY" -m pytest -q tests/test_apex*.py) 2>&1 | tee "$E/backend.log"
    printf '%s\n' "$TARGET" > "$E/backend-evidence-source"
  fi
  echo "=== Isolated frontend dependencies ==="
  (cd "$STAGE/source/frontend"; env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 TMPDIR="$STAGE/tmp" npm_config_cache="$HOME/.npm" timeout -k 10s 600s npm ci --prefer-offline --no-audit --no-fund) 2>&1 | tee "$E/npm.log"
  echo "=== Signal-card regression ==="
  (cd "$STAGE/source/frontend"; env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 TMPDIR="$STAGE/tmp" timeout -k 10s 180s ./node_modules/.bin/vitest run src/components/kite/board/__tests__/ApexBoard.access.test.tsx src/components/kite/board/__tests__/ApexAdaptivePreview.test.tsx) 2>&1 | tee "$E/frontend.log"
  echo "=== TypeScript ==="
  (cd "$STAGE/source/frontend"; env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 TMPDIR="$STAGE/tmp" timeout -k 10s 180s ./node_modules/.bin/tsc --noEmit) 2>&1 | tee "$E/typescript.log"
  printf "%s\n" "$TARGET" > "$E/validated-sha"
  rm -rf -- "$STAGE"
  trap - EXIT
else
  echo "Reusing exact-candidate validation evidence: $TARGET"
fi
echo "CANDIDATE_VALIDATED=$TARGET"
[[ "$MODE" == --apply ]] || exit 0
echo "=== Guarded maintenance authorization ==="
[[ "$(git branch --show-current)" == main ]] || fail "production checkout is not main"
git diff --quiet HEAD -- && git diff --cached --quiet || fail "preserve local tracked changes"
backend_sha(){ curl -fsS --max-time 10 http://127.0.0.1:8000/api/v1/health/live | "$PY" -c 'import json,sys; d=json.load(sys.stdin); assert d["alive"] is True; print(d["backend_sha"])'; }
market_closed(){
  STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" "$PY" - <<'PY'
from datetime import datetime
from zoneinfo import ZoneInfo
from app.services.kite_engine.market_hours import session_phase
assert session_phase(datetime.now(ZoneInfo("Asia/Kolkata")),exchange="NFO")=="closed", "Only closed-session maintenance allowed"
PY
}
safety(){
  timeout 60s scripts/sterlingctl safe status | tee "$E/safety.log"
  grep -Eq '^SAFE MODE[[:space:]]+ON' "$E/safety.log" || fail "safe mode not proven"
  grep -Eq '^KILL SWITCH[[:space:]]+ENGAGED' "$E/safety.log" || fail "kill switch not proven"
  grep -Eq '^New trades[[:space:]]+BLOCKED' "$E/safety.log" || fail "new entries not proven blocked"
  timeout 60s scripts/sterlingctl restart-ready | tee "$E/restart-ready.log"
}
market_closed || fail "market session is not confirmed closed"
main="$(git rev-parse origin/main)"
running="$(backend_sha)"
if [[ "$main" == "$BASE" ]]; then
  [[ "$running" == "$BASE" && "$(git rev-parse HEAD)" == "$BASE" ]] || fail "running release differs from expected base"
  [[ "$(git rev-parse origin/dev)" == "$BASE" ]] || fail "dev has independent changes"
  command -v gh >/dev/null || fail "validated; authenticated GitHub CLI required for publication"
  gh auth status --hostname github.com >/dev/null 2>&1 || fail "validated; GitHub CLI authentication unavailable"
  # Reuse only a current, exact-release verified encrypted recovery receipt.
  STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" "$PY" - "$BASE" <<'PY' | tee "$E/recovery-gate.log"
import json,sys
from datetime import datetime,timezone
from app.core.runtime_env import load_sterling_env
from app.core.state_paths import state_root
from app.core.recovery_store import configured_recovery
from app.core.backup_manifest import MAX_BACKUP_AGE
load_sterling_env()
config=configured_recovery()
assert config is not None, "Encrypted recovery unavailable"
now=datetime.now(timezone.utc)
valid=[]
for p in (state_root()/ "data/manifests/recovery_receipts").glob("*.json"):
    if p.is_symlink(): continue
    try:
        r=json.loads(p.read_text())
        created=datetime.fromisoformat(r["created_at"])
        verified=datetime.fromisoformat(r["verified_at"])
        if (r.get("release_sha")==sys.argv[1] and r.get("restore_verified") is True
                and r.get("snapshot_id")==p.stem and r.get("repository")==str(config[0].resolve(strict=True))
                and created<=verified<=now and now-created<=MAX_BACKUP_AGE): valid.append(p.stem)
    except (ValueError,KeyError,TypeError,OSError): continue
assert valid, "No fresh exact-base verified recovery receipt; publication blocked"
print("RECOVERY_RECEIPT: PASS",valid[-1])
PY
  exec 9>"${XDG_RUNTIME_DIR:?}/sterling-routine-deploy.lock"
  flock -n 9 || fail "existing deployment owns the lock"
  safety
  market_closed
  git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
  [[ "$(git rev-parse origin/main)" == "$BASE" && "$(git rev-parse origin/dev)" == "$BASE" ]] || fail "canonical refs changed"
  gh pr view 949 --repo "$REPO" --json headRefOid,baseRefName,state,isDraft | "$PY" -c 'import json,sys; p=json.load(sys.stdin); assert p["headRefOid"]==sys.argv[1] and p["baseRefName"]=="main" and p["state"]=="OPEN" and p["isDraft"] is False' "$TARGET"
  # Save durable signal identities before publishing. No application DB mutation.
  "$PY" - "$ROOT" "$E" <<'PY'
import json,sqlite3,sys
from pathlib import Path
p=Path(sys.argv[1])/"data/apex-signals.sqlite3"
with sqlite3.connect(p.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=5) as db:
    db.execute("PRAGMA query_only=ON")
    rows=db.execute("SELECT scope,signal_id FROM apex_signals ORDER BY scope,signal_id").fetchall()
(Path(sys.argv[2])/"history-before.json").write_text(json.dumps(rows))
print("Recorded signal identities:",len(rows))
PY
  gh pr merge 949 --repo "$REPO" --merge --match-head-commit "$TARGET"
  git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
  main="$(git rev-parse origin/main)"
  [[ "$(git rev-parse "$main^{tree}")" == "$(git rev-parse "$TARGET^{tree}")" ]] || fail "published main tree is not the validated candidate"
  git push origin "$main:refs/heads/dev"
  printf "%s\n" "$main" > "$E/canonical-sha"
else
  # A previously merged exact tree can be resumed only with its local evidence.
  [[ -f "$E/canonical-sha" && "$(cat "$E/canonical-sha")" == "$main" ]] || fail "existing canonical release requires evidence reconciliation"
  [[ "$running" == "$BASE" || "$running" == "$main" ]] || fail "unexpected backend identity"
  [[ "$(git rev-parse origin/dev)" == "$main" ]] || fail "dev not synchronized"
  exec 9>"${XDG_RUNTIME_DIR:?}/sterling-routine-deploy.lock"
  flock -n 9 || fail "existing deployment owns the lock"
  safety
fi
echo "=== Install quote-only preview and recorder settings ==="
dropdir="$HOME/.config/systemd/user/sterling-backend.service.d"
mkdir -p "$dropdir"
[[ ! -L "$dropdir" ]] || fail "unexpected drop-in directory symlink"
drop="$dropdir/91-apex-usable-preview.conf"
[[ ! -L "$drop" ]] || fail "unexpected drop-in symlink"
tmp="$(mktemp "$dropdir/.apex-preview.XXXXXXXX")"
cat > "$tmp" <<'CONF'
[Service]
Environment=STERLING_APEX_RESEARCH_TAPE=1
Environment=STERLING_APEX_RESEARCH_TAPE_MAX_MIB=1024
Environment=STERLING_APEX_DURABLE_WRITER=1
Environment=STERLING_APEX_ADAPTIVE_PREVIEW=1
Environment=STERLING_APEX_PREVIEW_RISK_RUPEES=5000
Environment=STERLING_APEX_PREVIEW_COST_POINTS=0.15
CONF
if [[ -e "$drop" ]]; then
  cmp -s "$tmp" "$drop" || { rm -f -- "$tmp"; fail "preserving different existing preview configuration"; }
  rm -f -- "$tmp"
else
  mv -- "$tmp" "$drop"
fi
systemctl --user daemon-reload
flock -u 9
echo "=== Canonical maintenance deployment ==="
# The established deploy entrypoint independently repeats fresh restart checks.
if [[ "$(backend_sha)" != "$main" ]]; then
  bash scripts/deploy.sh | tee "$E/deploy.log"
fi
[[ "$(backend_sha)" == "$main" ]] || fail "backend identity not verified"
python3 scripts/sterling_release.py verify --sha "$main" | tee "$E/public-verify.log"
PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
"$PY" - "$PID" "$ROOT" "$E" <<'PY' | tee "$E/post-deploy.log"
import json,sqlite3,sys
from pathlib import Path
pid,root,evidence=sys.argv[1:]
env=dict(x.split(b"=",1) for x in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0") if b"=" in x)
for key,value in {"STERLING_APEX_RESEARCH_TAPE":"1","STERLING_APEX_RESEARCH_TAPE_MAX_MIB":"1024","STERLING_APEX_DURABLE_WRITER":"1","STERLING_APEX_ADAPTIVE_PREVIEW":"1","STERLING_APEX_PREVIEW_RISK_RUPEES":"5000","STERLING_APEX_PREVIEW_COST_POINTS":"0.15"}.items():
    assert env.get(key.encode())==value.encode(), "Runtime configuration not verified: "+key
path=Path(root)/"data/apex-signals.sqlite3"
with sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=5) as db:
    db.execute("PRAGMA query_only=ON")
    rows=set(db.execute("SELECT scope,signal_id FROM apex_signals").fetchall())
before=set(map(tuple,json.loads((Path(evidence)/"history-before.json").read_text())))
assert before.issubset(rows), "Prior recorded signal identities not preserved"
print("RUNTIME_CONFIGURATION: PASS")
print("HISTORICAL_IDENTITIES: PASS",len(before))
PY
safety
echo "APEX_RELEASE_VERIFIED=$main"
echo "ADAPTIVE_PREVIEW=QUOTE_ONLY_EXPERIMENTAL"
echo "LIVE_TRADING_REMAINS_BLOCKED"
echo "AUTHENTICATED_BROWSER_AND_FORWARD_MARKET_CHECKS_PENDING"
echo "EVIDENCE=$E"
