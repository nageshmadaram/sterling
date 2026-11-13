# Sterling Telegram user-bot alert cutover — Phase 3

Status: **SOURCE-ONLY DRAFT — not merged, published, activated or production-approved.**
Date: 2026-11-12. Stacked on draft PR #637 (separate bots) and #636 (Kite login permission).

## Scope and immutable boundaries

The administrator has **no implicit Kite broker ownership**. AA0595 belongs to a regular Sterling user; VWR597 and Sravya belong to their separate Sterling users. No code in this phase touches broker accounts, positions, GTTs, authenticator secrets, tokens or routing authority. No Telegram bot is provisioned, and no customer enrollment is fabricated.

This phase introduces an explicit **per-Sterling-user delivery cutover**, not an automatic system-wide migration. Before cutover, existing legacy destination records remain unchanged and the pre-existing transport continues delivering to its prior approved destinations. After cutover, all source paths listed below select only the verified, separately configured Sterling-user bot for that exact user. Neither a revoked permission nor an expired bot session nor a token mismatch silently reactivates the previous admin-bot destination.

## Two-party cutover protocol

1. A user links their numeric private Telegram ID via the 15-minute, one-time `/start` verification and receives a specific administrator `alerts` grant (PR #637). Telegram chat ID alone is never sufficient.
2. The user opens the **new** user bot's **Confirm private alert delivery** action (or `/confirmalerts`). Sterling sends a safe acknowledgement in that exact private chat. Only after Telegram confirms that send is the recipient's confirmation stored, including the current bot token's SHA-256 fingerprint. No broker access is queried.
3. In Telegram Control → User access, the administrator sees `Confirmed` and selects **Activate user-bot alerts**. This requires the current binding-policy revision and alert-route revision. The backend rechecks the designated administrator, active user, approved unexpired `alerts` grant, verified chat, matching current user-bot fingerprint, fresh confirmation (24h), and readable outbox.
4. Atomic SQLite `BEGIN IMMEDIATE` then checks both the live and simulation-tenant lifecycle outboxes for **zero pending** deliveries. A process-memory spool or unreadable outbox denies cutover. This is **not** an operation to cancel, truncate or expire backlogged alerts; pending records must first finish their existing delivery path.
5. One audited route row advances from `legacy` to `user_bot` with an activation timestamp, actor ID and revision. The legacy targets **remain unchanged in storage** for investigation, but the upgraded dispatchers stop selecting them. Pre-cutover signal timestamps are not replayed into the new Telegram chat.
6. All subsequent broker lifecycle messages use the same per-event, per-destination durable acknowledgement and retry bookkeeping that already exists in Sterling's lifecycle outbox; failure leaves the event pending. Outbound user-bot sends independently recheck the current alert grant, exact verified recipient, active route and bot fingerprint.

## Every audited send path

- `telegram_kite._push_user` (scheduled strategy signals and lifecycle outbox) and `telegram_kite._deliver_broker_login_confirmation` (prompt login event) both use the same tenant route.
- `notifications.channels.TelegramChannel` (universal notification adapter) selects the approved route; mirrored lifecycle notifications remain delegated to their durable outbox, so the router does not send a duplicate.
- `snapback_alert_telegram.TelegramAlertSink` (direct operational warnings) selects the approved route rather than the legacy target. This best-effort path retains its existing operational-delivery contract; it must not be mistaken for a durable lifecycle acknowledgement.
- `exchanges.kite.accounts._alert_conversion_blocked` no longer sends a customer's failed conversion details to the admin bot. It writes to the owner's durable tenant-scoped lifecycle outbox and mirrors to the notification centre.
- The admin bot's interactive command surface remains platform-only (PR #637); no account ownership inference, Kite login or trading command is allowed.

## Recovery and negative-path behavior

| Event | Behavior |
|---|---|
| User-bot Telegram API failure | Retry lifecycle outbox later; **no automatic admin-bot fallback** |
| User revokes bot, grant expires, or user account becomes inactive | No Telegram delivery to either bot; durable lifecycle alerts remain pending and visible in the Sterling notification centre |
| Telegram bot token rotated | Route becomes unreadable for sends until the **same verified Telegram user** confirms the new bot fingerprint; route stays `user_bot`, legacy disabled |
| Admin token copied into user-bot configuration | Reject as a valid user-bot route, even if a stale DB fingerprint appears to match |
| Existing pending live/simulation lifecycle alerts at cutover | Block cutover; do not drop or redirect messages |
| Old browser approval tab / stale route version | Reject atomic update; reload required |
| Old signal generated before cutover | Not sent again to the new bot |
| Corrupt or unavailable routing DB | Fail closed; no assumption of legacy or flat broker state |

## Release-critical rollback hazard

**Do not roll back an already-migrated production database to any earlier backend binary that ignores `telegram_user_alert_routes`.** Such a binary would resume historic admin-bot customer delivery, defeating the isolation guarantee. A compatible rollback MUST preserve the route table's fail-closed behavior. If no compatible binary exists, stop Telegram dispatch, preserve all lifecycle outbox data and in-app/push reporting, and complete a separately reviewed recovery. Turning a feature off is not permission to send sensitive messages to the legacy chat.

The current PR is stacked atop two draft PRs and must not be deployed until independent security review, real `/start` and `/confirmalerts` checks, Telegram single-worker ownership/proof, durable rollback compatibility, and shared-backend restart/restore evidence are established. SAFE_MODE/HALT and live broker restrictions remain in force.

## Source verification

- Offline migration tests: 19 pass, including old/new channel non-contact, identity mismatch, permission revocation, outage retries, rollback refusal, stale revision, simulation backlog, old signal cutoff, token rotation and direct-sink coverage.
- Multi-adapter regression suite: 226 passed before the last rotation/misconfiguration additions; rerun final suite on pinned commit.
- Frontend: TypeScript pass, 25 focused UI tests pass, production build pass (non-blocking bundle-size warnings).
- No live Kite positions, broker APIs, Telegram chats, credentials, device UI or production services used or modified in this source development.
