# Sterling Control validation

Source is published in [PR #670](https://github.com/nageshmadaram/sterling/pull/670), branch `feat/sterling-control`, reconciled with main `86ebbaa56` (#669). The user explicitly authorized merge, publication and deployment. Source publication does not establish deployment. The durable unavailable-tracker record is `pending:sterling-control` in `docs/ai/pending-tracking-updates.md`.

| Check | Actual result | Scope |
|---|---|---|
| Production build and TypeScript | Passed | Current main contracts, mandatory MFA, Meridian and Control compilation; media generation. Existing chunk/plugin warnings remain. |
| Backend authentication/configuration/release selection | 48 passed | Mandatory TOTP, configuration authority and release-control semantics; offline guard, no real account mutation. |
| Complete frontend unit run | 3,610 passed across 414 files | Normal isolated fork workers; includes owner preference migration, auth, all retained feature suites, SDL, modal, trading/reconciliation and release-state assertions. No test disabled. |
| Earlier frontend regression rerun | 308 of 309 passed; remaining complete 8-case theme-menu suite subsequently passed | Superseded by the complete green frontend run above. |
| Complete Control browser matrix | 42 passed | Exact committed-source build `24432d362`; Light/Dark, 390/1440px, all primary destinations, MFA enrollment/recovery, expired OTP, nested Back/focus, direct grants, opt-in research, uncertain data, drafts and canonical aliases. |
| Map/player clearance | 9 passed | Radio phone plus TV phone/tablet/desktop/landscape in Light/Dark. Fixed scene sizing to measure its actual top edge rather than assume a header height. |
| Broad media and final corrective checks | 115 unique cases verified across the broad run and corrective selection | Broad 114-case run: 110 passed, 4 failed. All four corrected cases and the new search-focus regression passed in the final 8-case selection; three continuity/player-close cases were repeated. The initial map run was interrupted to fix its sizing issue and is not counted as passing. |
| Final affected media units | 22 passed across 4 files | Comfort, discovery, geography and generated exports after the final media corrections. |
| Audit parser selection | 10 passed | JSX inventory, TypeScript assertions and guideline rule regressions. |
| Web guidelines | Incremental pass against current main | 620 scanned files; zero critical findings, shell invariant failures or new regressions. Historical heuristic findings remain. |
| Source inventory | Regenerated | 571 production TypeScript artifacts, 1,035 button sites, 29 forms, 437 inputs and 30 static dialog sites. These are source counts, not workflow coverage. |
| SDL generation/literal budget | Passed in targeted foundations suite | Generated CSS equals token authority. Existing main budgets retained; no cap increased. |
| Generated exports | Deterministic | Consecutive media export runs produce identical standalone TV/Radio checksums. |
| Whitespace and core source contracts | Passed against current main | No backend or critical API/build/preference transport contract changes in this PR. Inherited main whitespace is outside this change. |
| Source publication | Published through PR #670 | GitHub PR #670 is the authoritative merge-state record; its final body records the deployment gate outcome separately. |
| GitHub CI | Workflows report failure before job steps | No steps/logs available for the inspected regression job. Remote CI is not claimed to pass; branch protections remain unchanged. |
| Deployment access | Blocked by environment | No running Sterling backend/web services or authenticated service host; public build metadata returned HTTP 403. The existing compatibility gate must authorize any deployment. |

The complete green unit run uses two isolated fork workers and a 15-second default timeout for this constrained cloud environment; assertions and explicit per-test limits are unchanged. An earlier VM-worker run passed 3,609 cases but timed out on the 50,000-station catalog test; that case passed with its original limit in normal forks, and the complete fork run then passed all 3,610. Earlier run output is retained locally, including failures and interrupted runs. Browser assertions wait for the startup-ready signal before interacting with the authenticated app; the static startup placeholder is not treated as an active form.

## Preserved and newly verified behavior

Current main mandatory MFA contracts are retained. Recovery copy refusal now gives a manual-copy path; successful enrollment retains one-time codes until explicit continuation, and failed completion retains the codes. OTP auto-submit remains single-attempt, recovery verification remains explicit, and the server owns authentication.

Nested portalled dialogs use a shared ordered layer, topmost Escape/Back, inert lower content, scroll lock and opener restoration. Narrow workspaces reflow using their actual container width. Research opt-in is checked in links and direct routes. Portable layout is validated inside the existing owner-scoped appearance package, with non-destructive legacy migration and cross-owner isolation; transient views, account data and drafts are excluded.

Map search now updates and restores focus to its persistent visible toolbar, rather than a hidden empty-state prompt. The new browser regression was observed failing against the old built asset, then passed after the fix. Offline-notice swipe capture belongs to the explicit dismiss control; the banner background remains pass-through so player Close stays reachable.

Trading state, permissions, broker handoffs and order/reconciliation owners are preserved. Media tests use actual private documents in opaque sandboxes with synthetic local fixtures, not external broadcasts. No live order, grant, routing mode, kill switch or backend operational setting is changed.

## Rendered evidence and review

Screenshots under `screenshots/` show synthetic review data. `source-inventory.csv` records current production source paths and hashes. `browser-validation.txt` retains the complete 42-case output. `media-validation.txt` records the broad media run and its final focused revalidation. Full local logs and traces remain under `work/` and ignored `frontend/test-results/`.

Start the isolated preview with `npm --prefix frontend run preview:control` and open `http://localhost:5186/hub`. It binds loopback, labels synthetic data and blocks business mutations with HTTP 423. Preference changes are in-memory only; no live proxy exists.

## Acceptance and delivery limits

The implementation closes the identified presentation, MFA/recovery, modal, reflow, capability and preference-migration gaps. Tests certify their named cases; they do not certify every possible account/data combination or physical device. The requested native adaptation plan is provided in README; responsive CSS does not create a native binary. Actual authenticator, broker, Telegram/GitHub provider and external media acceptance requires the real authenticated environment. Live tracker reconciliation and verification of the running release log remain pending until that environment is attached.

Production deployment has not been verified. The existing frontend-only deployment script requires an active compatible backend and web service on the Sterling service host. It must not be bypassed, and an older compatible media fallback does not constitute deployment of Control.

The complete Control host suite ran against `24432d362`; host application source is unchanged by the subsequent media-only corrections. The final committed media changes at `51986de91` passed a fresh production build, 22 affected unit cases and the final 8-case browser selection. The final merged artifact is rebuilt and its build/release identity checked separately; that artifact check does not imply the live service was deployed.
