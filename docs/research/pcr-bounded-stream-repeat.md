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
