# Exclusive recorded-inventory reconciliation — 27 November 2026

PR #872, continuation of canonical execution attribution. New read-only owner/view/account scoped endpoint GET /lanes/inventory-reconciliation. No broker or production operation, no changes to admission or sizing.

## Executed isolated Python checks

Source fragments copied verbatim from GitHub candidate (FNV-1a length independently matched before execution):
- strategy_execution_attribution.py, def _group through before def build_report: length 1024, FNV-1a 0296f401, SHA256 f5b6eaeb6b74c83f440ad72c32e44261ea303b322431d65e016039731a89ba1d.
- strategy_inventory_reconciliation.py, TOLERANCE through before def _capital_evidence_status: length 7770, FNV-1a 32a60c66, SHA256 627a1e06b1017560844a17052b31ddbff7c99f12eccb61e955f4b7bdfa5c50a8.
- strategy_inventory_reconciliation.py, def _capital_evidence_status through before def build_inventory_report: length 902, FNV-1a 9ef140e7, SHA256 a081e4f28bf7e66ffbb47b3ba85cc18154c4b4434b0cbd81bd4daaedc3a604d9.

Observed output: holding tests passed 38 / 38, failures []; capital tests 11 / 11. Holding tests: 4 valid/fee-missing cases (long, short, partial exit, missing fee source), 34 contradictory cases including mixed strategy/product/venue, missing or ambiguous order linkage, terminal-state/quantity/value mismatch, missing timestamp, cross-order ties, invalid ledger amounts, stale projection, missing observed order, offsetting realized increments and reversal. Capital checks cover zero commitment, missing, future, bool timestamp, inadequate margin, NaN/infinite margin, aged, exact 60-second boundary and recent evidence. The helper's age threshold was the repository constant 60000 ms. No full application imports or actual SQLite report execution in this probe.

New pytest file has 9 database integration instances and 6 parameterized reservation classifier instances; authored but not executed. Cloud shell refused due to empty machine-credit wallet.

## Conservative semantics

Entire retained symbol history must have one explicit strategy and product, venue, exact terminal reconciled order link, consistent order increments and realized deltas, no historical conflict, and matching inventory projection. Disjoint periods of different ownership remain unallocated; no historical checkpoints inferred. All amounts are diagnostic ledger-subset quantities or recorded costs, not broker or strategy-wide economic truth. Recorded fee source can be modeled or broker-estimated; contract note reconciliation always false. Shared and separate realized-P&L events remain outside strategy P&L. Owner-scoped reservation sums reuse existing CAPITAL_HOLD_FILTER and classify captured evidence freshness, not current broker buying power. No free-capital figure is inferred. Account-wide external inventory, current account-bound broker margin, product-aware ownership and real fee reconciliation remain pending. API and query plan, authorization, scalability and full regression tests remain pending.
