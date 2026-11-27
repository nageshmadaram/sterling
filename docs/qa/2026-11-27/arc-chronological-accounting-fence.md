# Chronological accounting and projection fences

Continuation of consolidated PR #874 from 0317b6715bfa040016103a8fd4db85a5fe4e6b9d.

## Implemented candidate corrections

- The symbol-keyed signed ledger now evaluates product compatibility in its canonical timestamp/receipt/id ordering, including the candidate increment. The earlier arrival-time balance check could reject a harmless duplicate of a closed product and accept a late cross-product increment that historically overlapped another product. Exact order identity is checked even on repeated/older cumulative evidence, but those observations are not treated as new exposure.
- Product evidence is propagated only within the same exact order identity. A known product cannot be assumed equal to an unknown active legacy product; contradictory or unresolved overlapping histories quarantine the increment. Reduce-only candidates are checked at the historical execution boundary as well as against the current holding.
- SuperTrend monitor forwards the product actually reported by the broker exit receipt. Snapback exit accounting supplies the owned product and requires reduction-only signed inventory. This does not alter broker order permissions or replace actual broker position ownership proof.
- EMA virtual campaign projection refuses stale/quarantined signed fills or failed fee attachment, requires exact quantity and finite explicit modeled charges, and rejects conflicting cumulative value/fee watermarks. SELL is reduce-only. Manual Price Rules projection also refuses failed or stale signed fills and uses reduce-only SELL accounting. This is shared accounting consistency, not a new strategy or a change to the original EMA paper-only scope.
- Added four inventory integration regression cases and two EMA virtual failure-injection cases. These application tests are authored but unrun.

## Executed verification

Exact final product_fence.py module copied into Python and independently verified by length 4826 and FNV-1a 40d4f111. Compiled and executed against minimal real SQLite fixture tables (not the full app schema or application integration): 85/85 assertions passed, covering all ordered product combinations, closed-product duplicates, late chronological overlap, same-order conflict, legacy missing product, account/owner/venue scope and long/short historical reduction limits. The preceding 61-check iteration is not counted separately.

Full application build, regression, and runtime verification were not executed. Cloud shell was retried and returned an empty machine-credit wallet error. Prior GitHub runs provided failed conclusions but no job steps/usable logs. The pinned detached-worktree harness from the previous pass remains available for host QA; its execution and installed dependency compatibility are not yet verified.

## Remaining boundaries

This correction does not migrate the legacy inventory primary key to a fully product-keyed canonical ledger, prove unknown historical product ownership, establish a complete broker account or free-capital reconciliation, reconcile real contract notes, or establish real strategy economic performance. Current live admission, protection and reduction authorization have not been relaxed. No source merge, production deployment, actual broker writes, or formal acceptance claimed. Do not treat isolated helper checks as a full release gate.
