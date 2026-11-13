# Developer audit (trimmed): strategy and risk test results

The scope was cut down mid-task. This card covers only the fixture-only backend and frontend tests for the **Supertrend (kite_engine), Gamma Unwind (gamma_move), EMA trend (ema_trend) and Snapback** strategies, plus their risk and Simulation paths, and the coverage gaps on those money/risk paths.
The repo-wide architecture, TrueCourse, security, config drift, hygiene and performance work was **not** done (cancelled by the coordinator). The `backend-services.md` card was not written.

- Commit tested: `b9798e50e` (the worktree HEAD, which is the same commit as the main checkout).
- Date: 2026-11-13, during market hours. Every run used the worktree only. `STERLING_DB_PATH` and `STERLING_STATE_ROOT` pointed at fresh folders under the scratchpad, and the `KITE_*`/`TELEGRAM_*` variables were unset. The conftest also sets `STERLING_UNDER_TEST=1`. No network, no broker, no prod DB.

## 1. Commands

The runner script was `scratchpad/dv/run_batch.sh NAME paths…`. Per batch it does this:

```
cd backend
unset KITE_* TELEGRAM_*
export STERLING_DB_PATH=<scratch>/NAME/tmp/test.db STERLING_STATE_ROOT=<scratch>/NAME/state
timeout 1200 /home/nageshmadaram/.local/share/sterling/runtimes/py312-20261019-5dd83443/bin/python -m pytest \
  -q -p no:cacheprovider --maxfail=30 -rfE --durations=5 <paths>
```

`pytest-timeout` and `xdist` are not installed in the runtime, so a shell `timeout` bounds each batch instead.

| Batch | Paths |
|---|---|
| supertrend | `tests/engines/sterling_kite_engine` · `tests/api/test_kite_engine_today_priority.py` · `tests/services/test_kite_engine_{account_routing,risk_persistence}.py` · `tests/test_{correlation,dd_circuit_breaker,live_safety,risk_engine}.py` · `tests/unit/test_supertrend_{core_freeze_audit,parity_freeze,preview_rows_restart}.py` · `tests/services/test_daily_loss_{per_account,watch}.py` · `tests/unit/test_execution_{service,unknown_settlement,control,authority_hardening,product_identity}.py` · `tests/unit/test_canonical_execution_convergence.py` · `tests/services/test_execution_safety_20261101.py` · `tests/services/test_runner_protection_product.py` |
| risklimits | `tests/services/test_risk_limits.py` · `tests/services/test_opening_volume_execution.py` |
| gamma | `tests/engines/gamma_move` · `tests/api/test_gamma_move_api.py` · `tests/services/test_gamma_*.py` · `tests/unit/test_gamma_*.py` · `tests/e2e_live/test_gamma_reconcile_e2e.py` · `tests/unit/simulation/test_sim_gamma_halts.py` |
| ema | `tests/engines/ema_trend` · `tests/api/test_ema_trend_{api,family_operations}.py` · `tests/services/test_ema_trend_*.py` |
| sim | `tests/unit/simulation` · `tests/api/test_simulation{,_replay_api,_replay_clock,_replay_contract}.py` · `tests/e2e_live/test_sim_e2e.py` · `tests/unit/test_simulation_identity.py` · `tests/unit/test_mode_execution.py` |
| snapback | `tests/engines/snapback` · `tests/unit/test_snapback_*.py` · `tests/services/test_snapback_*.py` · `tests/integration/test_snapback_*.py` · `tests/api/test_simulation_snapback.py` |

The `tests/e2e_live/*` suites use an in-memory fake Kite (`fake_kite.py`, an httpx `MockTransport`). Their conftest also asserts that no network access was attempted. They are offline.

Frontend commands, run from `frontend/`:

```
npx tsc --noEmit -p .                                   # whole project
npx vitest run board/__tests__/ EmaTrend GammaMove Snapback snapback SterlingKiteEngine SuperTrend \
  DailyLossLimitPanel SharedRiskSettings simulationView TradingModeControls.simulation components/sim/ \
  useEmaTrend useExecuteSnapbackSignal useSim indicators.supertrend EmaTrendReadiness
```

`npm test` was deliberately not used, because its `pretest` hook runs `media:styles`, which writes files.

## 2. Results (all Verified)

| Suite | Result | Time |
|---|---|---|
| Backend: supertrend + risk + execution | **1285 passed**, 0 failed | 126 s |
| Backend: risk_limits + opening-volume execution | **32 passed**, 2 skipped | 2 s |
| Backend: gamma_move | **324 passed**, 0 failed | 34 s |
| Backend: ema_trend | **426 passed**, 0 failed | 20 s |
| Backend: simulation (sim tenant, virtual exchange, replay) | **705 passed, 2 FAILED**, 5 skipped | 170 s |
| Backend: snapback | **3287 passed, 1 FAILED**, 1 skipped | 268 s |
| **Backend total** | **6059 passed, 3 failed, 8 skipped** | |
| Frontend `tsc --noEmit -p .` | exit 0, no errors | |
| Frontend vitest (strategy/risk/sim subset) | **84 files, 844 tests passed**, 0 `act()` warnings | 35 s |

**Not completed:**
- The full backend suite (`pytest tests/`). It was stopped at under 1% after about 4 minutes, as the scope change required.
- The full frontend vitest run (stopped).
- Playwright. No run was in scope after the scope change.

**Flakiness:** all 3 failures reproduce deterministically.
- They fail when re-run alone (`test_tenancy_alerts.py`: 2/2; `test_snapback_fault_injection.py`: 1/1).
- The sim failure also reproduces without my `STERLING_DB_PATH` override, so my environment did not cause it.
- No other flaky tests were seen.

### Failures

**F1. `tests/unit/simulation/test_tenancy_alerts.py`**
- Failing tests: `::test_sim_alerts_are_delivered_to_the_owners_targets_and_signals_are_not_repeated` and `::test_sim_alerts_use_the_legacy_bot_only_through_the_owner`.
- What happens: `telegram_kite._push_user` (`app/services/notifications/telegram_kite.py:3706-3713`) catches an `OperationalError` from `telegram_user_alert_route.effective_targets` → `telegram_user_policy.alert_route_status`. That function reads `telegram_user_alert_routes` / `telegram_alert_legacy_leases` (`app/services/auth/telegram_user_policy.py:292-300`). It then returns early, so no sim alert is drained to the owner.
- Why: those tables are created only by `telegram_user_policy.migrate`, which `account_policy.migrate` calls (`app/services/auth/account_policy.py:116`). The test's fixtures never call it.
- When it broke: the alert-route code arrived in `e7abdf3bd` / `764a14ab0` (2026-11-12). The test fixtures were not updated.
- Effect: the "sim alerts go to the owner's chat" behavior is currently **unverified**.
- Production is fail-closed: if the route is unreadable, the alert is withheld and a WARNING is logged.

**F2. `tests/unit/test_snapback_fault_injection.py::test_an_alert_transport_outage_does_not_fail_the_evidence_cycle`**
- Result: `backup_ok=False`, with errors `'_Artifact' object has no attribute 'directory'` and `report_skipped_no_verified_snapshot`.
- Why: the scheduler now uses `artifact.directory` (`app/services/snapback_ops_scheduler.py:350`, changed in `794d4844b` / #565 on 2026-11-08). The test's `_Artifact` double has no `directory` attribute. This is a stale test double. The behavior it was written to check, "a Telegram outage doesn't block evidence packaging", is now **unverified**.
- This file is listed explicitly in the snapback release gate (`.github/workflows/snapback-release-gate.yml:66`).

**CI context (Verified, `gh run list --branch main`, read-only):** the latest main runs of `CI`, `snapback-release-gate`, `Regression Gate` and `Work record` all concluded **failure** (2026-11-12 22:34Z and 23:35Z). So merges are landing on a red gate. I did not check whether F1/F2 are the only CI causes.

## 3. Risk invariants: test presence (Verified by test name/search; the tests passed above)

| Invariant (CLAUDE.md §C) | Tests that reference it |
|---|---|
| Drawdown breaker `drawdown_multiplier` | `test_kite_engine_risk_persistence.py`, `sterling_kite_engine/test_directional_exec.py`, `unit/simulation/test_tenancy_mode.py` |
| Correlation `feed_correlation` + `bar_ts_ms` dedupe | `test_risk_limits.py`, `test_daily_loss_watch.py`, `test_directional_exec.py` |
| Daily loss incl. unrealized MTM (`refresh_open_mtm`), exits never blocked | `test_risk_limits.py::test_mtm_breach_blocks_entries_never_exits`, `test_daily_loss_watch.py` |
| `flatten_on_breach` | `test_risk_limits.py`, `test_daily_loss_watch.py`, `test_directional_exec.py` |
| `MAX_RISK_PCT` 2.0 cap | `test_risk_limits.py`, `unit/test_shared_risk.py`, `unit/test_safety_readouts_1nov.py` |
| `account_equity_inr` feeds the breaker | `test_kite_engine_risk_persistence.py`, `test_risk_session_rules_20261101.py`, `test_risk_limits.py` |
| `record_trade` on every close | only `test_risk_limits.py::test_positions_close_records_trade_once_via_injected_service` (see gap G2) |

## 4. Coverage gaps on money/risk paths

**Graph caveat (Verified).** I could not use the code-review-graph for this worktree: its graph is empty (0 nodes), so I used the main checkout's graph (same commit). In that graph, `query_graph tests_for` on `kite_engine/service.py::_cb` returns **0**. These files also have **0 functions with a direct `TESTED_BY` edge**:
- `kite_engine/service.py` (0/76)
- `monitor.py` (0/30)
- `protective_stop.py` (0/37)
- `state.py` (0/41)
- `execution_service.py` (0/17)
- `gamma_move_runner.py` (0/93)
- `snapback_live_executor.py` (0/28)

Yet 42, 21, 17, 35, 31, 6 and 6 test files respectively import those modules (rg). The graph does not resolve calls made through a module alias, an instance method or a closure, so it **understates** coverage. Tests-for queries on these files cannot be trusted. Treat the gaps below as import- or name-based (Inferred) unless stated otherwise.

| # | Gap | Evidence | V/I |
|---|---|---|---|
| G1 | Nothing asserts that the drawdown breaker is checked **first** in `_cb`. The tests check that it blocks entries, but no test checks the order relative to the other gates. The graph has no test edge into `_cb`. | `tests_for _cb` = 0; the name search finds only behavior tests | Inferred |
| G2 | **Calibration is skipped on closes with an unknown exit price.** `positions._record_calibration` → `record_position_close` returns False when `exit_price` is 0. The test `test_record_position_close_math` asserts exactly that (`not record_position_close(100.0, 0.0)`). Two real close paths pass no price: `monitor.py:1494` (`pos.close(... "reconciled closed at broker (holds none…)")`, no `exit_price`) and `service.py:2117-2121` (`exit_price=exit_px`, which may be 0). So the invariant "`CalibrationService.record_trade()` on **every** SuperTrend close" does not hold for broker-reconciled closes. No test covers those two paths with calibration. | `backend/app/services/kite_engine/positions.py:525-534,537-554` | Verified (function behavior, by test) / Inferred (call paths) |
| G3 | `ema_trend/live_observer.py` (`observe_live_ema_order`) has **no tests**. It is reached by **GET** `/ema-trend/live-order-observations/{intent_key}` (`app/api/v1/endpoints/ema_trend.py:289-295`), which calls `auth.ensure_session(..., force_validate=True)` and broker `get_order_history`. That is a broker-touching GET with no test. | `rg` finds 0 test references | Inferred |
| G4 | The EMA live order/protection modules are thinly covered: one test file each for `live_protection_outbox`, `live_exit_preflight`, `live_gtt_child_recovery` and `live_stop_draft`, and two for `live_lifecycle`. | rg import count | Inferred |
| G5 | Gamma Unwind runner has few dedicated tests for its size: `gamma_move_runner.py` (3416 lines) is imported by 6 test files. The gamma batch has 324 tests in total, compared with 3288 for snapback. | rg import count, batch counts | Inferred |
| G6 | Sim → owner alert routing and the snapback "alert outage doesn't block evidence" checks are **currently failing**, so both behaviors are unverified (F1, F2). | §2 | Verified |
| G7 | Frontend: `hooks/useDailyLossLimit.ts` (85 lines; it PUTs the daily-loss limit) has no direct test. `EmaTrendReplay.tsx` and `EmaTrendInstrumentPicker.tsx` have none either. The guarded AUTO-arm dialog (`components/sim/SimDialog.tsx`) is covered only indirectly through `StrategyModeSelector.test.tsx` (real-money copy, focus on Cancel, Escape). | `rg -l <name> --glob '*.test.*'` = 0 | Inferred |

## 5. Findings

| ID | Sev | Title | Evidence | V/I |
|---|---|---|---|---|
| DV-01 | P1 | Main CI and the snapback release gate are red. Two stale sim-alert tests and one stale snapback fault-injection test fail deterministically. | §2 F1/F2; `gh run list` shows failure on main | Verified |
| DV-02 | P2 | `record_trade` is skipped on broker-reconciled closes with an unknown exit price, which breaks the CLAUDE.md "every close" invariant. | `positions.py:525-534`; `monitor.py:1494`; `service.py:2117` | Inferred |
| DV-03 | P2 | The code-review-graph's `tests_for` returns 0 for core money paths (`_cb`, monitor, protective_stop, execution_service), so graph-based coverage review is blind there. The audit worktree's own graph is empty. | §4 caveat | Verified |
| DV-04 | P3 | The broker-touching GET `live-order-observations` has no tests, and the EMA live protection modules are thinly tested. | G3, G4 | Inferred |
| DV-05 | P3 | The frontend daily-loss-limit hook has no direct unit test. | G7 | Inferred |
