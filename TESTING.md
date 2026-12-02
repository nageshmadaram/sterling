> **Development fast-track — owner-directed, 2026-12-02.** The project is in private development. [Current development release policy](docs/operations/DEVELOPMENT_FAST_TRACK.md) supersedes conflicting mandatory contributor process in this document. Tests, TDD, CI/CD, independent PR review, work-record hooks, and mandatory PRs are optional for development delivery; do not run them by default. Preserve test definitions and historical evidence for restoration before customer launch. Never claim unexecuted checks passed. This changes delivery procedure only; no live broker orders, authentication/tenant isolation, runtime risk controls, recovery safeguards, or customer release authorization are waived.

# Testing

## Running the suite

```bash
make verify    # backend pytest + frontend `tsc --noEmit`  (the regression gate)
make test      # backend pytest only
```

**Fast full run** (recommended locally) — the suite emits millions of
third-party `DeprecationWarning`s; capturing them is slow and memory-heavy.
Suppress them:

```bash
cd backend
PYTHONWARNINGS=ignore .venv/bin/pytest tests/ -q -p no:cacheprovider
```

The backend suite now contains more than 11,000 cases. A full local run can take
around 20 minutes; do not infer completion from an old test count or timing.
Warning suppression reduces logging overhead without changing assertions.

## Known suite characteristics

- **Order-dependent tests.** A handful of tests (e.g. parts of
  `test_exchanges_account.py`, `test_phase2_selector.py`) pass in isolation but
  fail in the full run due to shared module-level state. `tests/conftest.py`
  resets a lot of global state between tests, but not all. Treat the **failure
  set diff vs `main`** (not the absolute count) as the regression signal.
- **Skip reporting.** Use `-rs` to record actual skipped cases. Historical
  instructions referenced a removed Delta socket test; that selector no longer
  excludes a current test. Keep broker fixtures isolated and do not introduce
  blanket exclusions to make a run green.

## Test types in this codebase

| Type | Example | Guards |
|---|---|---|
| Unit | `test_order_router.py` | each safety reject path, DI |
| Contract | `test_broker_contract.py` | every order broker satisfies `TradingExchangeAdapter` |
| Registry | `test_broker_registry.py` | every `registry.json` adapter path imports |
| Golden smoke | `test_golden_smoke_delta.py` | Delta factory + paper router response shape (offline) |
| Event/agents | `test_event_bus.py`, `test_agents.py`, `test_orchestrator.py` | bus + facades + reference flow |
| Risk | `test_risk_engine.py` | fail-closed, first-breach-wins, shadow-compare |
| Observability | `test_observability.py` | JSON shape, correlation ids, metrics |

## Zero-regression workflow (for refactors)

1. Capture the baseline failure set at `main` (fast flags above).
2. Make additive changes.
3. Re-run and **diff failure sets**: any test that fails now but passed at
   baseline is a regression — fix or revert. New green tests are fine.
4. Confirm `import main` loads (whole-app import health) and the **golden smoke**
   passes.

## Continuous integration

Two workflows:

- **`.github/workflows/ci.yml`** (existing) — runs the full suite + frontend
  typecheck/build. Note: because the suite has pre-existing failures, the raw
  `pytest tests/` job is red even on `main`.
- **`.github/workflows/regression-gate.yml`** (the meaningful gate) — runs
  `backend/scripts/regression_gate.sh`, which executes the suite on the PR head
  and at the merge-base, and **fails only on a NEW failure** (a test that fails
  on the branch but passes at base). Pre-existing/flaky failures are ignored, so
  the gate is actionable. The script hard-fails (exit 2) if pytest doesn't
  actually run, so it can never silently no-op into a false pass.

Run it locally: `bash backend/scripts/regression_gate.sh main`.

## Frontend

`cd frontend && npx tsc --noEmit` (type-check) is part of `make verify`.

Frontend full verification: `cd frontend && npm test -- --run --maxWorkers=2`. The npm pretest hook generates the ignored media styles/fonts needed by the media integration tests; a fresh worktree needs `npm run media:styles` before invoking Vitest directly. Market-candle UI fixtures must use an explicit market-hour clock, not the wall clock of an overnight test run.
