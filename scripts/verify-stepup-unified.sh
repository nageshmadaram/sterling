#!/usr/bin/env bash
# Source and dependency verification only. No market fixtures or broker requests.
set -Eeuo pipefail
export STERLING_LIVE_EXECUTION=0 PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
: "${STERLING_PYTHON:?Set to the installed backend Python interpreter}"
test -x "$STERLING_PYTHON"
test -z "$(git --no-optional-locks status --porcelain --untracked-files=no)"
export PYTHONPATH="$ROOT/backend:$ROOT"
export STERLING_ROOT="$ROOT"
# Hosted CI uses hosted temporary storage; managed local checks use the card.
if [[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted && ! -e "$HOME/.config/sterling/storage-card.json" ]]; then
  export TMPDIR="${RUNNER_TEMP:?Hosted runner temporary directory required}"
else
  source "$ROOT/scripts/sterling_sd_workspace.sh"
  sterling_card_workspace
  sterling_card_path "$ROOT"
  sterling_card_path "$(dirname -- "$STERLING_PYTHON")"
fi
OUT="$(mktemp -d "$TMPDIR/unified-verify-XXXXXX")"
trap 'rm -rf -- "$OUT"' EXIT
export STERLING_STATE_ROOT="$OUT"
export STERLING_DB_PATH="$OUT/research.sqlite3"
"$STERLING_PYTHON" - <<'PY'
import ast
import importlib
from pathlib import Path
paths=sorted(Path("backend/app/services").glob("stepup_unified*.py"))
paths+=list(map(Path,("backend/app/services/stepup_dynamic_scan.py",
    "backend/app/services/stepup_dynamic_minute_history.py","backend/app/services/stepup_minute_history_cache.py",
    "backend/scripts/recover_stepup_dynamic_history.py",
    "backend/app/services/stepup_dynamic_book.py","backend/app/services/stepup_market_breadth.py",
    "backend/app/services/stepup_next.py","backend/app/services/stepup_next_dynamic_ticker.py",
    "backend/app/services/stepup_next_qualification.py","backend/app/services/stepup_next_observed_history.py",
    "backend/app/services/strategy_universe.py","backend/app/services/strategy_universe_config.py",
    "backend/app/api/v1/endpoints/stepup.py","backend/scripts/run_stepup_unified_research.py",
    "backend/scripts/run_stepup_unified_daily.py","backend/scripts/publish_stepup_unified_summary.py",
    "backend/scripts/compare_stepup_unified_sessions.py","backend/scripts/stepup_unified_batch.py",
    "backend/scripts/observe_stepup_unified_adopted.py","backend/app/services/stepup_unified_manual_signals.py")))
for p in paths:
    ast.parse(p.read_text(encoding="utf-8"),filename=str(p))
    compile(p.read_text(encoding="utf-8"),str(p),"exec")
    mod=".".join(p.relative_to("backend").with_suffix("").parts)
    importlib.import_module(mod)
for p in map(Path,("backend/main.py","backend/app/services/exchanges/kite/ticker_manager.py")):
    compile(p.read_text(encoding="utf-8"),str(p),"exec")
print("UNIFIED_SOURCE_IMPORTS=PASS",len(paths))
print("UNIFIED_WORKER_LIFECYCLE_SYNTAX=PASS")
from app.api.v1.endpoints.stepup import router
routes={r.path:set(r.methods or ()) for r in router.routes}
assert routes["/stepup/unified-history"]=={"GET"}
assert routes["/stepup/dynamic-scan"]=={"GET"}
assert routes["/stepup/next-observed-history"]=={"GET"}
assert routes["/stepup/next-runtime-status"]=={"GET"}
assert routes["/stepup/next-observed-history-range"]=={"GET"}
assert routes["/stepup/next-legacy-records"]=={"GET"}
assert routes["/stepup/dynamic-minute-history"]=={"GET"}
assert routes["/stepup/dynamic-minute-history/recover"]=={"POST"}
print("UNIFIED_READ_ONLY_ROUTES=PASS")
PY
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_original_integration.py -v
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_daily_snapshot_deadline.py -v
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_challenger_invariants.py -v
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_unified_batch.py -v
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_unified_adopted.py -v
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_unified_manual_signals.py -v
"$STERLING_PYTHON" -m unittest discover -s backend/tests/unit -p test_stepup_unified_signal_history.py -v
"$STERLING_PYTHON" -m pytest -q -p no:cacheprovider backend/tests/unit/test_stepup_dynamic_minute_history.py backend/tests/unit/test_stepup_signals.py
(cd frontend && npm run build)
echo "UNIFIED_BUILD=PASS"
echo "SOURCE_REVISION=$(git rev-parse HEAD)"
echo "REAL_MARKET_TESTS=NOT_RUN"
echo "LIVE_EXECUTION=FALSE"
