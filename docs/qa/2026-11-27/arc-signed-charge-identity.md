# Signed charge identity fence

Continuation of consolidated PR #874 from 137172518f433408134bbe743e97d10e0b51155a.

## Implemented
- Both lifecycle and recovery quote paths preserve observed order type/variety rather than overwriting known metadata. Explicit invalid metadata is refused; legacy receipts with absent fields retain the previous estimator defaults, not a contract-note certification.
- Broker quote echoes for type and variety are verified alongside account-bound order identity, quantity, price and product.
- The signed fee writer rechecks exchange, side and known raw/journal product identity across all increments under the transaction before attaching charges. Unknown historical product is not imputed.
- Recovery explicitly requires a boolean false paper flag.
- Seven application regression cases authored for observed metadata, five identity contradictions and malformed metadata.

## Executed verification
52/52 isolated checks passed on Python-compiled exact remote broker_charge_evidence.py (length 4525, FNV-1a 0c53f3ea), exact resolve_product dependency fragment (length 1529, FNV-1a c2d0755e), and exact quantities.py (length 641, FNV-1a 21836c35). Used minimal in-memory SQLite journal fixtures, not full application schema. Covered quote identity and numeric rejection, explicit zero, metadata defaults/invalidity, matching/mismatched raw and journal products, owner and account isolation, duplicate canonical order linkage.

Application regressions, full transaction integration, frontend build and browser tests remain unexecuted. At candidate 137172518f433408134bbe743e97d10e0b51155a seven workflow runs reported failure; backend job 140366967951 returned empty step list and BlobNotFound/404 logs. Cloud execution shell was retried and explicitly refused due to empty machine-credit wallet.

## Remaining acceptance
Full product-keyed canonical ledger migration, historical fee recovery from authentic dated statements, actual broker positions and free capital reconciliation, economic baseline/OOS and integrated release verification remain open. This pass does not establish production readiness. Existing isolated host verification harness is available at docs/qa/2026-11-27/verify_arc_candidate.sh. No merge, deployment or live permission change.
