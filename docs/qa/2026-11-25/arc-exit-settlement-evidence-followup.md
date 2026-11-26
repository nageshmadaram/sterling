# Arc exit settlement evidence validation — CV-61

2026-11-25. Audit only. Candidate #833 pinned 861c05c1fcdf63112bfc9facca635c5bb11a5e6e. Extends canonical execution and reconciliation families ARC-RCA-012/017/018/030/041/050; no new independent canonical record. Proposed conditional P0 pending integrated reachability.

## Executed evidence
Actual Python 3.13.5 command: python /mnt/data/arc-exit-evidence-audit/probe.py. Source from canonical_fill_reconciliation.py blob 47eb8490db8d28a32f1c310f60391823fd60d83b. Three exact LF-joined excerpts verified before execution by length/FNV-1a: L65–136 2276/f576c8f1 (normalization and broker snapshot), L420–433 286/73f4da53 (resolution class body; original frozen dataclass decorator restored), L434–564 4180/0371af4d (complete resolver). Async synthetic client supplies order history and trades. Live-like and instant-paper classification stubbed, timeout zero, cancel_unfilled false. No real broker, application import, signed ledger, inventory mutation, or actual cancel. Harness SHA256 2c3a9f3479a58f15598372847fabd316885c99d924b3a6fc6442c81fe40e9c51; stdout SHA256 ba819ef3994e565cac49501aa71e04b7276daa91afe0a62e4d4cb45c9a7690be. No previous comparison rerun in this batch.

15 checks of settled/unsettled flag under proposed strict evidence contract. Expected exit quantity 10, reference price 100.

| Fixture | Expected settled | Observed settled / filled / avg | Result |
|---|---|---|---|
| COMPLETE 10 at 100 | yes | yes /10/100 | PASS |
| CANCELLED 4 at 100 | yes | yes /4/100 | PASS |
| CANCELLED explicit 0 at 0 | yes | yes /0/0 | PASS |
| COMPLETE 4 at 100 | no | no /4/100 | PASS |
| OPEN 4 at 100, deadline | no | no /4/100 | PASS |
| COMPLETE missing quantity, 100 | no | yes /10/100 | FAIL |
| COMPLETE 0 at 100 | no | yes /10/100 | FAIL |
| COMPLETE 0 at 0 | no | yes /0/0 | FAIL |
| COMPLETE 11 at 100 | no | yes /11/100 | FAIL |
| OPEN 11 at 100 | no | yes /11/100 | FAIL |
| COMPLETE 10.9 at 100 | no | yes /10/100 | FAIL |
| COMPLETE 10 at 0 | no | yes /10/0 | FAIL |
| CANCELLED missing quantity, 0 price | no | yes /0/0 | FAIL |
| COMPLETE 5 at 100, same trade ID repeated twice at qty5 | no | yes /10/100 | FAIL |
| COMPLETE 10 at 100, matching unique trade | yes | yes /10/100 | PASS |

6 pass,9 fail. Tests assert settlement flag; qty/price/status are observed diagnostics. Synthetic invalid data are not evidence that a real broker emits them. Adapter normalization and actual caller reachability remain unknown.

## Source and downstream context
[Snapshot L65–136](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/canonical_fill_reconciliation.py#L65-L136) coerces missing, negative, fractional and malformed quantity evidence and sums trade rows without execution-ID deduplication. [Exit resolver L434–564](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/canonical_fill_reconciliation.py#L434-L564) substitutes expected quantity for COMPLETE+zero quantity+positive price and recognizes terminal states as settled except positive underfill on COMPLETE; nonterminal filled>=expected also settles. Distinguish explicit missing from genuine zero; require integer quantity within exact authorized order bound, finite positive execution price for positive fills, unique attributable trade IDs, consistent cumulative quantity/value and terminal semantics; disagreement must preserve order identity and require reconciliation. Never infer a fill from reference price or terminal text in a live-like path. Preserve legitimate paper seam and valid partial cancellations. Actual cancellation branch shares these conditions but not executed in probe.

[Gamma L1718–1775](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py#L1718-L1775) checks still-exiting identity, halts when not settled, otherwise clamps sold quantity to held position, falls back to requested/entry price and clears fields/restores protection on zero. [Intraday L863–905](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/intraday_runner.py#L863-L905) and [Adaptive Edge L1350–1392](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/adaptive_edge_runner.py#L1350-L1392) similarly gate on settled and clamp quantity; protection restoration and price fallbacks depend on branch. This makes the helper's settlement contract material to these consumers, but does not prove actual wrong inventory, P&L, protection or live order. Adaptive Edge live authorization is not asserted. Other canonical guards remain in place. The original plan was signed ledger verification; this pass instead isolated the shared exit evidence boundary because the raw journal.record_fill helper has no verified production caller in the inspected search. Signed fill-ledger write path remains pending.

## Reconciliation
Prior 396 reported distinct targeted comparisons (237 pass/159 fail or mismatch); add 15 (6 pass/9 fail) -> 411 (243 pass/168 fail or mismatch). 61 supplemental CV subcases, 61 canonical records unchanged; 0 verified closures, 0/10 readiness gates, 0/6 complete packages. Need exact integrated tests, actual broker adapter evidence, terminal/cancel/late fill and signed inventory projection under restart, separately authorized isolated environment. Earlier CI/DNS/cloud wallet blockers not retested. No source fixes, production, broker, risk control or deployment changes.
