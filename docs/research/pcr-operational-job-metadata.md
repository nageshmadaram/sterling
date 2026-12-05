# PCR operational job metadata and reconciliation

Opt in by adding `"retain_job_metadata":true` to the existing reviewed
universe-sweep or durable-stream grant. The default is unchanged; ordinary
page-mode and single-cycle jobs remain unchanged. The journal stores owner,
account, job kind/identity, a grant digest, timestamps, planned count,
checkpointed count and terminal status only. No quotes, strikes, signal cards,
credentials or decisions are stored in this journal.

A 120-second renewable writer lease prevents another metadata-tracked job for
the same owner while a lease is active. The existing acquisition and session
guards remain authoritative. Expired leases are marked interrupted on access;
a process restart alone is not evidence that another worker has stopped.
No auto-resume, no reconstructed signals and no unobserved progress inferred.
A crash between a saved stream capture and a metadata checkpoint can undercount
completed cycles: reconcile against separately stored durable capture evidence.
Transient sweep results do not survive restart. Journal records are removed
after seven days on reconciliation; at most 2,048 rows. Access is scoped to
the current valid, exact grant and active owned account; grant expiry or
replacement can make older metadata inaccessible through the UI.

Use Check saved scan progress or Check saved stream progress to retrieve
the operational record. Live job status and controls remain separate. This
journal is not cross-worker task migration and does not replace integrated
storage/authorization testing or a scheduler.

Backend and frontend regression fixtures are added. Integrated execution,
broker testing, deployment and live-entry activation remain outstanding.
