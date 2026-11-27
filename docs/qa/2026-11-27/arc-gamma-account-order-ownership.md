# Gamma account/order ownership fence

Continuation from ad4777908eed0bfb0d900d5c8a7e1d0dc125bccd.

The additive events table keys receipts by (uid,event_key), but the signed execution ledger identifies the broker order by account and order. A second owner could previously book the same additive gross receipt or calculate an independent fee chain. The gross writer now checks foreign-owner gross and fee events, and, when a canonical intent exists, requires a unique matching owner, gamma_move strategy, and SELL side. This runs under its existing BEGIN IMMEDIATE transaction. Gamma fee settlement checks the entire account/order fee prefix and foreign gross receipts, and legacy fallback requires exactly one owned gross receipt. Existing ambiguous historical rows are refused, not rewritten. Other accounts and order IDs remain isolated.

Source commits: e2fe235669c1a8f2f2989b51473e1c53d36bb46e and 14cec647a60303f4cfc82e45df8bad8587e7a8e4. Seven application test cases added in f0bab20c1bfdbfc89076675dd3273b6c4db42e75; not executed.

## Executed isolated verification

44/44 assertions passed using Python and real in-memory SQLite fixture tables. Four exact-source lengths and FNV-1a checksums independently matched the remote fragments:
- Gross writer guard (1929, a49e6bea), dedented into a test function.
- Gamma fee watermark and decimal helpers (1673, 0e3ebe73).
- Gross fallback receipt helper (609, ca2a7c97).
- Exact quantity dependency (641, 21836c35).

Exercised both owner directions, account and order scoping, gross/fee collision, unique canonical intent and strategy/side, fallback receipt uniqueness/scope/source/date, malformed keys, existing signed overlap. These are fragment checks, not a complete transaction or production schema integration run.

## Open acceptance boundaries

Full product-keyed ledger migration, historical reconciliation, broker capital and contract-note verification, genuine economic evidence, full application regression/build remain open. No new production release or broker permission change. The prior host worktree stopped before regression on the dotenv guard; use the corrected harness documented in arc-qa-dotenv-recovery.md. No new host test evidence received.
