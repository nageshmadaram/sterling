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
