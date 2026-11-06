Todo ID: <12-character saved KITE To-do ID, or pending:task-slug when the tracker is unavailable>
User summary: <plain-English outcome, maximum 280 characters>
User detail: <concrete change, maximum 280 characters; repeat up to four times>
Why it matters: <user benefit, maximum 280 characters>
Verification: 1. <screen and prerequisites> 2. <action> 3. <expected visible result; explain if no UI change>
Validation: <checks actually run and results; separate unverified user steps>
Delivery status: <local/PR/merged/deployed, environment, limitations and follow-ups>

Preserve all fields above in the final squash/merge commit body so the release
UI receives the author-written explanation. Keep KITE To-do updated throughout.
Add detailed background, changes, and numbered verification steps below as needed.

If the live tracker is unavailable, add these fields and save a matching
`sterling-work-record` JSON block in the file below **in this PR**. Include its
title, branch, goal, scope, blocker, plan, verification, validation, status
`pending`, and reconciliation steps. A pending reference is not a live To-do ID.
See AGENTS.md for the schema and reconciliation requirements.

Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md

Delete these two fallback fields when using a real saved KITE To-do ID.
