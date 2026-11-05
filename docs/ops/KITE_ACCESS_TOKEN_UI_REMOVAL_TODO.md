# To-do: remove Kite Access Token UI from broker overlay

**Date:** 2026-11-05  
**Repository:** `nageshmadaram/sterling`  
**PR:** [#521](https://github.com/nageshmadaram/sterling/pull/521)

## Entry to record in Sterling > Kite > To-do

- **Title:** Remove Access Token section from Kite status overlay
- **Topic:** Kite
- **Status:** In progress until the frontend is demonstrably published and verified.
- **Details:** Remove Access Token text, authorization error, temporary reveal warning, MFA setup, Show/Hide and Copy controls from the Zerodha Kite status overlay. Preserve normal login, logout, token storage, session refresh, order-risk gates and kill switch. UI removal is scoped to PR #521; legacy backend token-reveal endpoints remain present. Verify source tests, frontend build, merge SHA and actual Cloudflare/mobile release identity. Mark Done only after publication and smoke verification.

## Source checks

- [x] Remove the panel import/render and standalone component.
- [x] Remove obsolete panel tests; retain regression assertion that the heading is absent.
- [x] Preserve broker session, account handling, login and logout paths.
- [x] No backend source or broker credential changed.
- [ ] Execute the focused `KiteSessionGuardCard.test.tsx` test and the frontend build on a trusted checkout.
- [ ] Merge PR #521 after reviewing checks and current HEAD.
- [ ] Confirm the published frontend SHA matches the merge and the panel is absent on desktop and mobile (local + Cloudflare).
- [ ] Write the entry to the **live per-user To-do database** and move it to Done only after the preceding publication checks pass.

**Data boundary:** The app's To-do items live in the authenticated server database; changing Markdown or publishing static assets does not create a live To-do item. From the Sterling host, use the existing `scripts/sterling_todo.py` CLI under the backend runtime, or add/edit it through the authenticated To-do pane. Check for an existing item before adding to avoid duplication; do not seed all users' personal to-do lists from the frontend.
