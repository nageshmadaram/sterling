# Arc consolidated candidate — 25 November 2026

Status: **NOT RELEASE CERTIFIED**. No live or production change.

Main base: `b535eca9bbcfc840f6f421404b0b447d9b925552`. Selected accumulated stack: `b0ac8268c693bb52c49cfebb42606aec15495c72` (#860), 149 commits ahead of main, 103 changed paths. The stack includes the #834 baseline and #837–#860 continuation. Siblings #835 and #836 remain open and are not superseded by assertion.

## Sibling reconciliation

Exact blob comparison: both siblings have 22 changed paths byte-identical to the selected stack. Their 12 distinct additional paths are preserved in this candidate; three test files were adapted to current provider, candle, or UI contracts. Historical sibling documents are historical evidence, not current test results.

- #835: `backend/tests/api/test_kite_history_boundaries.py` (adapted)
- #835: `backend/tests/engines/test_adaptive_edge_backtest_parameters.py` (original blob retained)
- #835: `backend/tests/engines/test_unified_backtest_request_validation.py` (original blob retained)
- #835: `backend/tests/engines/test_unified_candle_evidence.py` (adapted)
- #835: `backend/tests/engines/test_unified_signal_causality.py` (original blob retained)
- #835: `backend/tests/services/test_reservation_projection_capital.py` (original blob retained)
- #835: `docs/qa/2026-11-25/arc-implementation-tracker.md` (original blob retained)
- #835: `frontend/src/components/backtest/__tests__/UnifiedBacktestPane.test.tsx` (adapted)
- #836: `backend/tests/services/test_acknowledged_exit_evidence.py` (original blob retained)
- #836: `backend/tests/unit/test_arc_projection_capital.py` (original blob retained)
- #836: `backend/tests/unit/test_shared_risk.py` (original blob retained)
- #836: `docs/qa/2026-11-25/arc-integration-evidence.md` (original blob retained)

Shared divergent paths requiring semantic review (not silently replaced):
- `backend/app/api/v1/endpoints/backtest.py`: #835, #836
- `backend/app/engines/backtest/unified_engine.py`: #835, #836
- `backend/app/schemas/backtest.py`: #835, #836 — selected-stack source patched; remaining semantic comparison required
- `backend/app/services/canonical_fill_reconciliation.py`: #835, #836
- `backend/app/services/kite_engine/order_journal.py`: #835, #836
- `backend/app/services/kite_engine/service.py`: #835, #836
- `backend/app/services/shared_risk.py`: #835, #836
- `backend/tests/api/test_unified_backtest_api.py`: #835, #836
- `backend/tests/engines/test_unified_backtest.py`: #835, #836
- `backend/tests/services/test_exit_settlement_evidence.py`: #835
- `docs/ai/pending-tracking-updates.md`: #835, #836
- `frontend/src/components/backtest/UnifiedBacktestPane.tsx`: #835, #836 — selected-stack source patched; remaining semantic comparison required
- `frontend/src/types/backtest.ts`: #835, #836
- `backend/tests/unit/test_backtest_sim_alignment_20261101.py`: #836

## Corrections in consolidation

- Restore Adaptive Edge request-boundary parameter validation and version-alias normalization without reverting historical lot provenance or later response schema.
- Restore client-side numeric admission validation and input labels for single-instrument replay.
- Match Monte Carlo method labels to actual response provenance and simulation count, rather than claiming funding-aware blocks for legacy payloads.
- Adapt owner-bound history test fixtures; align missing/duplicate timestamp assertions with current engine; absent volume remains absent rather than fabricating an observed column.

## Verification / release gates

Readback and exact Git comparison are repository integrity evidence, not tests. No integrated test execution is claimed. The existing CI and Regression Gate target main, so this candidate is opened directly against main as a draft. Existing cloud workspace was hibernated; it was not activated. No new charge or live broker action authorized.

On an isolated disposable checkout, run existing CI commands (backend compile and pytest, frontend generated media styles, typecheck, Vitest, build, and regression gate). Capture actual collection counts, failures, environment, SHA, and log artifacts. Do not run against production DB or credentials. Resolve every divergent path and update the canonical issue register before claiming completeness. Do not merge, deploy, or enable trading without applicable release gates.

Actual strategy profitability, cost settlement and cross-store crash recovery remain uncertified.
