# Cumulative server-side PCR universe sweep

## Operator configuration
The existing scoped STERLING_PCR_UNIVERSE_SCAN_GRANTS entry may explicitly
include `"allow_full_sweep":true`. Existing page-mode grants remain compatible.
Use `"include_all_listed_stocks":true` only when the approved research scope
includes listed NFO equity-option families outside the default stock registry.
All existing account, market calendar, contract identity and economics
requirements remain in effect. No default strategy thresholds are invented.

## Behavior
The new UI button submits `scan_all:true` to the existing universe-scan endpoint.
A fresh instrument catalog is frozen into a unique list of all eligible
underlying/venue/expiry continuation plans, not just a 32-plan page. The
server evaluates three observations per scope in sequence, respecting the
existing acquisition interval and owner/account authorization. Maximum 1,024
scopes and six hours, with regular session and access-token expiry checks.
A failure stops the job; already evaluated scopes remain visible and unfinished
scopes are incomplete. No automatic retry or restart. Refresh reconnects to
the process-local job. Results expire five minutes after job termination.

## Capacity and limitations
Three observations require two 35-second pauses per scope plus one pause
between scopes and actual provider latency. An idealized 200-scope sweep
requires about 5 hours 50 minutes before network and computation overhead.
A six-hour budget does not guarantee completion; session, token and provider
limits may stop it sooner. Earlier candidates become stale after 30 seconds.
This is not simultaneous market-wide scanning, continuous rolling coverage,
or an execution service. Scope discovery does not imply a candidate.
No durable quote storage is authorized by this transient grant.
A process restart loses transient coverage; persistent metadata and restart
reconciliation require a separate design and validation.

## Validation
Backend fixtures cover enrollment of more than 32 scopes, denial without grant,
deterministic all-page collection, and preservation of completed rows on failure.
Frontend fixtures cover cumulative display, request shape and invalid coverage.
These new tests have not yet been executed against the integrated repository.
No deployment or trading authorization change.
