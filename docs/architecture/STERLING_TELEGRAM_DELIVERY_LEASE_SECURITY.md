# Sterling Telegram recipient cutover — durable delivery lease security review

Date: 2026-11-12. Branch: `security/telegram-cutover-delivery-lease-20261112`. Status: **DRAFT — SOURCE ONLY; NOT DEPLOYED.** This change must be stacked on draft PR #638 (and its draft dependencies #637 and #636).

## Threat model: cutover-time data disclosure

Before the fix, a worker could select a customer's historic Telegram target, pause for a rate limit or network scheduling, then contact that old recipient **after** the administrator's migration transaction had switched the owner to the new Sterling-user bot. A correct `effective_targets()` check at selection time does not prevent this *time-of-check/time-of-use (TOCTOU) race*. It can affect lifecycle, broker-login, signal, universal-notification and Snapback paths. The existing per-user durable outbox makes destructive backlog cleanup unacceptable.

## New invariant

For every old-bot outbound request from the upgraded backend:

```
Worker A: read old target ---- reserve lease [SQLite BEGIN IMMEDIATE] ---- send ---- release
Admin:           read admin grant, fresh private proof, no backlog ---- [SQLite BEGIN IMMEDIATE]
                         require COUNT(in-flight legacy leases) == 0 ---- activate
```

The lease and cutover use the **same canonical SQLite database** and per-user key; a release transition cannot be committed while any recognized legacy send is still active. If cutover wins first, a later lease reservation refuses to send to that old recipient, even when the worker selected it minutes before the transition. The lease is released only after the network operation settles (including failure). Cancellation shields SQLite cleanup; failed cleanup retains a blocking row. An unauthenticated/unknown/nonexistent DB state refuses old-bot sending, rather than assuming the old target is safe.

The reservation ID is a random opaque UUID and has no external HTTP mutation endpoint. No bearer token, Telegram bot token, customer Kite account ID or recipient detail is stored in this ledger. A database schema migration adds `telegram_alert_legacy_leases(user_id,lease_id,created_ms)` with an index on user ID. An administrator can read `in_flight_legacy` in Telegram Control, but cannot silently force-clear or time-expire a lease.

## Owner isolation, including simulated tenants

Every recipient selection and lease reservation resolves a simulation identity to its **actual Sterling owner**. Simulation events cannot use an unapproved, separate Telegram endpoint or sidestep the owner's migration state. The operator/admin role is not mapped to any customer's Kite account.

## Send paths covered by the barrier

- `telegram_kite`: lifecycle outbox sends, prompt broker-login confirmations, new strategy signals and default controller fallback.
- `notifications.channels.TelegramChannel`: old primary bot and per-user legacy destinations, including preselected custom adapter targets.
- `snapback_alert_telegram.TelegramAlertSink`: direct operational notifications that must not bypass cutover state.
- The verified user bot path is unchanged: each user-bot send still rereads current grant, account ownership, recipient and fingerprint before contacting Telegram. User-bot sends never acquire legacy leases.

## Conservative failure handling

| Failure / interleaving | Behavior |
|---|---|
| Legacy send reserves first | Administrator activation is blocked while lease exists |
| Activation commits first | Subsequent legacy send reservation returns denied; no old-bot network call |
| SQLite unavailable | Old-bot send fails closed; lifecycle alerts remain in durable retry state, if accessible |
| Telegram HTTP request fails | Lease is released after the send completes or fails; lifecycle outbox retains failed delivery |
| Worker crashes mid-send | Durable lease remains; no automatic timeout or stale-lease deletion |
| Admin attempts activation during abandoned lease | 409 with actionable blocker; `in_flight_legacy` remains visible in admin UI |
| Customer simulation notification | Routes/reservations use the real Sterling owner's policy and lease |
| Already migrated owner loses grant or rotates token | Legacy route remains disabled; preserve undelivered lifecycle alerts; require verified user-bot recovery |

## Manual recovery rule — NOT automated

An orphaned lease after a crash is **not proof that Telegram did or did not receive a message**. Sterling deliberately provides no button or scheduled job to delete these leases. Recovery requires an independent operator to: (1) freeze migration, (2) preserve the durable DB and notification evidence, (3) positively identify and stop every worker capable of sending with the old bot, including processes on other hosts, (4) confirm that no old-bot HTTP request can still complete, and (5) review an explicitly scoped, audited repair against one lease ID. Until that proof is available, **keep the route blocked**; do not bypass by modifying or recreating the DB.

**Most important deployment dependency:** an older pre-lease backend will ignore this table and may still send from the old bot after the cutover. The release gate must establish a **single compatible worker fleet** on the same canonical DB and forbid old-binary rollback after any customer activation. Local passing tests are not this proof.

## Verification and gaps

- 285 relevant backend Telegram, lifecycle, routing, notification and recovery tests passed; 127 account-policy, admin-granted Kite and auth tests passed in a separate run; they are not independent full-production evidence.
- 26 React UI tests, TypeScript and frontend build passed (non-blocking bundle size warnings).
- Dedicated real-SQLite tests cover lease vs activation ordering, crashes without auto-expiry, exception cleanup, cross-user isolation, simulated owner aliasing, stale-target interleavings and read-only UI blockers.
- **Unverified:** real Telegram getUpdates/sendMessage traffic, Telegram rate and network outage behavior, live scheduler leadership, historic customer alert recipient inventory, immutable runtime SHA/backup/restore/rollback proof, broker maintenance gate, and independent security approval. All PRs remain drafts and SAFE_MODE/HALT/live-entry restrictions remain active.
