# Account-bound derivative and capital evidence; dated fee settlement

Continuation of consolidated PR #874, prior candidate 229c40506a91122e746c9a8895870746b14815ff; no change to production main or live authorizations.

## Implemented
- Exclusive recorded inventory now exposes exact exchange/product and represents missing retained fills as unknown rather than flat.
- Registered real accounts are discoverable with the existing authenticated owner-scoped evidence account list even before execution history exists.
- Explicit live broker reconciliation endpoint validates a current account token, registered owner, client generation and broker profile. Reads strict net positions twice and compares local inventory/commitments twice with a bounded observation window. Exact exchange/symbol/product keys, duplicate/invalid row rejection and no pooling. Broker-reported equity net, live balance and debits retain missing, zero and negative evidence. Free capital, ownership and contract-note reconciliation are explicitly unestablished. Not a transactional cross-system snapshot. Excludes cash holdings, GTTs and open orders from comparison.
- Dashboard exposes this as an explicit action for live view only; historical replay and simulation cannot initiate this read. Account scope is revalidated before rendering. No automatic token refresh or trading actions.
- Fee recovery verifies broker order identity, quantity, average price and product even for journal-known Gamma orders. Historical order lookup requires a date. Both signed settlement callers fence the current ledger day within the write transaction; Gamma checks journal creation day, prior watermark days and current IST day under its writer lock. Prior day charges are not invented from today's calculator. Historical missing-charge remediation still requires dated evidence.

## Verification
Executed source fragment checks in Python, using exact remote source verified by length and FNV-1a checksum:
- strategy_broker_reconciliation.py from DERIVATIVE_VENUES through before async def inspect: length 4419, FNV 723a51fb. 33/33 checks passed (strict payloads, duplicate product keys, nonfinite quantities and margins, no pooled venue/product comparisons, no ownership certification, unknown local inventory). No broker connection.
- broker_charge_evidence.py order_day_matches: length 809, FNV 5064d620. 12/12 checks passed (missing historical timestamp, naive IST, timezone conversion, cross-day, malformed).
- Total 45/45 isolated checks. Async broker inspection, database day fence, UI and integrated tests not executed. Authored 13 broker comparison test instances and 5 fee test instances, plus adjusted an existing Gamma partial-fill fixture to reflect updated broker quantity. No authentic broker account response obtained in this run.

## Outstanding formal acceptance
The new comparison improves product-aware diagnostics but does not migrate the shared signed inventory primary key or prove strategy ownership. Canonical migration needs audited all-writer cutover, product-identifiable fill history and actual broker positions. Authentic contract-note/statement ingestion, historical fee repair, capital reconciliation including reservation overlap, cash holdings, orders and GTTs, full application validation, real execution parity and economic baseline/OOS remain open. Do not claim full completion or production readiness. Integrated runtime shell was unavailable in preceding pass; no integrated tests or deployment performed in this continuation.
