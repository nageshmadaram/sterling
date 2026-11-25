# Arc engineering continuation — 26 November 2026 IST

Draft PR: https://github.com/nageshmadaram/sterling/pull/861
Recovered head: `7bee1ef5b60ac57606e51ea3e7009a1e6dc84ceb`.
Main: `b535eca9bbcfc840f6f421404b0b447d9b925552`.
No production deployment, live broker operation or release certification.

## Recovery and reconciliation

Read the canonical master issue register, closure register and consolidation evidence before editing. No superseding PR was found. Branch `integration/arc-candidates-20261125` at `28bf3d449c0afdfa04a7892a3289c648e283337f` diverges (6 integration-only, 148 selected-candidate-only commits by ancestry). The candidate branch at `145f1833cea9920457643605516a120706308305` was also recovered. Ancestry alone does not establish lost functionality. Compared source/function inventories and exercised retained sibling tests; do not blanket-close all fourteen historical divergent paths.

GitHub check annotation for job 139478849192 explicitly says account payments failed or spending limit must increase. Jobs have no execution steps. This explains unavailable CI, not a test pass. Local fresh locked environment installation failed for disk space; recovered existing CPython 3.12.13 runtime instead (all 73 locked package versions match, normalizing extras names). Initial diagnostics also used CPython 3.14.4 with different package versions. Keep these results distinct.

## Implemented repairs

- Preserve `expected_raw` through the expiry runtime configuration wrapper. Real configuration writes now reach the conditional writer; a stale update still returns 409. New regression covers success, conflict and readback.
- A terminal protective trigger can release its local ownership only after confirmed cancellation or strict proof that it is triggered and every reported child has completed at the exact quantity already attributed in `exit_fills`. Reject missing/contradictory identity, partial or unknown children, unreadable history, changed position/account/session and lost ownership. This fixes the reproduced stop-out/re-entry refusal without treating broker absence or flat inventory as cancellation.
- Virtual Gamma uses its owner-bound real market-data source for fresh quote reads. Virtual orders remain virtual. Wrong-owner source refuses; live-shaped and virtual reconciliation fixtures exercise both paths.
- Gamma settings show the server's effective fixed strike count and use trader-readable warning text. EMA instrument search tests freeze the date and explicitly test before/on/after expiry.
- Reconcile stale fixtures with durable submission callbacks, strict margin/MTM shapes, registry revisions, historical lot assumptions, and shared protection delegation. Do not restore permissive production behavior to satisfy an obsolete fixture.

## Verification checkpoint before source commit

These are development results with synthetic broker fixtures and disposable databases, not economic evidence or independent acceptance. Overlapping suites must not be summed.

| Check | Executed result |
|---|---|
| Initial focused replay/settlement/reservation modules, Python 3.14 | 232 passed |
| Initial 59 changed backend modules, Python 3.14 and locked Python 3.12 | Each 1954 passed, 12 failed; reproduced same stale integration cases |
| Scoped corrected backend run, locked Python 3.12, before final trigger/Gamma edits | 2018 passed |
| Configuration wrapper/arming suite | 38 passed |
| EMA/Gamma API suite | 67 passed |
| Terminal ownership/Gamma including wrong-owner refusal, locked Python 3.12 | 62 passed |
| Lifecycle, SuperTrend stop-out, Gamma and simulation suite, locked Python 3.12 | 72 passed |
| Four changed frontend test modules | 46 passed |
| Frontend production build/typecheck | Passed |
| Full frontend diagnostic at recovered source | 4061 passed, 34 failed across 15 files; two Gamma failures subsequently repaired, full rerun pending |
| Full backend diagnostic | In progress; started before the final repairs, cannot certify the resulting source |

Unchanged-from-main frontend test files still have diagnostic failures in profile/auth/navigation/media/CSP/style-budget areas. This comparison is not a baseline execution and does not prove their cause. Full regression remains a release blocker.

## Acceptance and next evidence

No independent reviewer receipts or current authentic economic datasets were supplied or established. Reconciled formal acceptance remains **0/61**, economic acceptance **0/4**. Candidate mapping is not acceptance. Update exact source SHA, run logs, hashes and remaining failures after verification completes. No gate waivers, production migrations or trading activation.


## Completed source-89c8670e diagnostic and next integration batch

All **868** discovered backend test files were assigned exactly once to four isolated processes, using the matching locked Python 3.12 runtime. Results: **14,900 passed / 107 failed / 30 skipped**. This is a file-partitioned execution, not a green CI result or a single-process full-suite pass. Complete compressed logs, file assignment, installed-version comparison, CI annotations and raw-log hashes are retained in `arc-verification-89c8670e/`.

The exact-source frontend rerun completed **4,064 passed / 32 failed** in 445 files. All 32 failed nodeids reproduced on frozen main `b535eca9` (32 failed / 141 passed in the 14 failing modules); no candidate-only failures in that set. See `arc-frontend-baseline-comparison.json`. Do not silently waive this red baseline gate. Data-lake suite: **298 passed**. Secret scan completed without findings.

The backend failures were grouped by their actual traceback. A shared Snapback broker fixture omitted explicit MTM fields, which now correctly refuses admission. Older persistence tests mocked legacy config getters instead of the revisioned store or manually inserted cache rows without a baseline revision. Other fixtures omitted fresh margins, exact cumulative quantities, attributed child identity or an explicitly known MTM flag. Complete the fixture evidence at its real boundary; never relax production admission, restore inferred fills, or silently treat missing evidence as zero. Derivative fixtures now use explicitly synthetic future contracts; Gamma's frozen-time test supplies complete metadata and a consistent quote clock. One Telegram assertion was stale against current product naming and was reproduced on main.

Failed trailing-stop alerts now retain the previous stop alongside the desired, unconfirmed stop. The uncertainty fence and failure severity remain in place.

The selected failing-nodeid rerun progressed **62 passed / 45 failed**, then **99 passed / 8 failed**, then **105 passed / 2 failed**, finally **107 passed**. The final two failures exposed test isolation: a corruption fixture left a durable bad registry available to later tests, and quote-time defaults depended on import order. The corruption tests now have isolated cache cleanup and quote evidence is explicit. These reruns overlap: they are not additional unique test totals. Full affected-module and resulting-source verification remains pending for this batch.
