# Bounded durable stock stream repeat

The repeat job reuses the existing durable capture/evaluate/publish path. Add an
explicit optional `"repeat":{"cycles":8,"interval_seconds":35}` object to a
reviewed STERLING_PCR_DURABLE_STREAM_GRANTS entry. Values are examples of
acquisition cadence only, not strategy or risk defaults. Existing single-cycle
grants remain valid. Repeat accepts 2–32 cycles, 35–60 seconds between captures,
and a one-hour upper time budget. A cycle requires enough remaining grant time
and a regular NFO session. Existing account, MFA, scope, storage, and write
guards remain mandatory. No automatic retry, restart, or new subscription.

The job is process-local, with a cooperative stop after an in-flight capture.
Each completed cycle independently publishes durable research evidence. If a
process fails, reconcile stored captures; never infer missing outcomes. This
is not a continuous market-wide scanner, execution service, or empirical
qualification. The UI exposes start, refresh, and cooperative stop. Source
tests added; integrated validation and production operation remain pending.

## Isolated verification

Exact committed Python blobs `a560eee0944ec319eb4ad55bb44ba06d3893ab64` and
`5a4bf0d5dd86244061c54e85bb7b69c2c37f960f` verified by git hash-object and
executed with mocked provider/store dependencies: 2 passed. This verifies
repeat orchestration, not the actual storage transaction or broker adapter.
UI regression fixtures added; not executed. No production deployment.
