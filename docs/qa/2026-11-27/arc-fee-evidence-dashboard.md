# Arc fee integrity and evidence dashboard — 27 November 2026

Base: 78a69c666b057692245c19c5777ab0ea779667cf, consolidated PR #873. This is a follow-up branch. Existing trading authorizations, quantities and strategy thresholds unchanged.

## Changes
- Shared broker-calculation quote validator rejects conflicting order, venue, contract, side, product, quantity, price or invalid charge totals; absent charge is not zero. Account generation is rechecked after asynchronous reads.
- Fee recovery uses latest cumulative order evidence, verifies exact broker order lookup and refuses duplicate IDs and overlapping signed/separate accounting paths when detected. Signed-ledger fee writes fence both quantity and cumulative value within the existing transaction.
- Lifecycle records explicitly broker-calculated charges rather than claiming contract-note fees. Existing source labels are retained and classified conservatively.
- Read-only evidence-account discovery and signed-ledger fee classes. Contract-note status remains NOT_ESTABLISHED. No source label is evidence of actual contract-note or cash-debit reconciliation.
- Research dashboard under Control research and other themes' UnifiedBacktestPane. Account/date scope, separate live/simulation and historical replay views, explicit loading, no report on mismatched identity, lineage, submission outcomes, fee coverage, inventory uncertainty and reservation commitments. Trace and holding previews limited to first 100 and labeled. Execution and inventory reports are separate snapshots.

## Verification
Executed isolated Python source probes, using exact source text matched by lengths and FNV-1a:
- app/core/quantities.py length 641 checksum 21836c35.
- app/services/broker_charge_evidence.py length 1753 checksum 0dac21d6.
- Observed stdout: Quote checks 39 / 39 ; failures []; Binding checks 3 / 3. Tests include valid/zero, missing/malformed response, all five identity echoes, exact quantities, contradictory prices, invalid totals, changed account generation. These are not integration or production tests.
- Authored 12 fee safety regression instances, 2 attribution database cases, and 4 dashboard tests. Full tests, typecheck/build and browser verification not run.

## Limits / release gates
No actual broker contract notes supplied or verified, no contract-note ingestion, no authority to reinterpret quotes as final charges. Gamma separate additive fee events still require cross-process watermark transaction hardening; legacy historical fees and product ownership are incomplete. Recovery gate remains current-session scoped. Actual production margin, broker cash ledger, full strategy-owned product inventory and strategy economic acceptance remain unestablished. Verify frontend build, runtime routing, scope, performance of historical queries, and actual broker API evidence before deployment. No deployment or live enablement performed.
