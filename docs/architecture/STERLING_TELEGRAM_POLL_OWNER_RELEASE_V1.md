# Sterling Telegram — fenced bot polling and compatible release preflight (Phase 5)

Date: 2026-11-13. Status: **source-only draft; not merged or deployed**. Stacked on draft PR #639, with prior dependencies #638, #637 and #636.

## Product identity and architecture

- Sterling administrator identity is a platform manager, **not the owner of a Kite account**. Admin bot = `@myalgo147bot`, restricted to admin status/approvals/help. Do not assume this administrator is the Sterling user owning Kite AA0595.
- A regular Sterling user (including the owner's separate Sterling user account, the VWR597 customer account, and Sravya's user account) has a different tenant identity and separately verified Telegram ID. The distinct Sterling-user bot sees only administrator-approved, implemented read-only features.
- Kite login management requires an independent administrator-issued Kite-login grant; Telegram enrollment or admin status never gives trading authority. Live broker routing remains subject to SAFE_MODE, HALT and independent release approvals.

## Previously resolved cross-tenant alert migration contract

The user verifies a private `/start` nonce, receives explicit administrator feature grants, and confirms the *new bot* with `/confirmalerts`. An administrator may cut over that single user only after live and simulation lifecycle queues are readable and empty. A durable SQLite legacy-send ledger prevents old recipients being contacted after cutover. Legacy recipient records remain retained as evidence, never as an automatic fallback. No old customer broker state is sent to the administrator bot.

## New Phase 5: one fenced polling owner per bot token

- `telegram_poll_owners`: primary key is SHA-256 of the Telegram token, not the token itself. The owner is an unpredictable process instance ID plus incrementing fencing epoch, with a 90-second lease expiry. `BEGIN IMMEDIATE` ensures only one process can acquire a claim on **the same canonical SQLite file**.
- `run_owned` in `telegram_poll_ownership` claims ownership before launching either existing admin or Sterling-user long-poll loop, renews every five seconds, moves rival workers into `standby_other_owner`, and cancels the active poll task on token rotation, storage failure or lease expiry. It does not shut down trading or otherwise authorize broker activity.
- Each worker checks the durable fence before contacting `getUpdates`, after its response, and before dispatching each update. Both pollers additionally reject a token that changed during a long poll.
- User bot performs a non-destructive `getWebhookInfo` preflight and **refuses getUpdates while a provider webhook is configured or cannot be verified**. It never deletes a webhook automatically. The admin bot already surfaces a webhook/poll conflict through its diagnostics.
- `telegram_poll_offsets`: per-token-fingerprint cursor is persisted with the current fenced owner; stale owners cannot advance it. This prevents normal restarts from replaying prior commands.
- **First use of a new token** (including BotFather rotation) intentionally skips the pre-existing provider update queue via `getUpdates` with offset `-1`, and commits the resulting high-water mark before dispatching any new user command. Thus an old `/confirmalerts` or `/start` cannot be reinterpreted as fresh confirmation after token rotation. The user may need to press Start/Confirm again after reconnecting. The bot does not send recovery codes, setup keys, account secrets or Kite TOTP codes.

### State transition diagram

```text
No token -> WAITING_CONFIGURATION
                  |
  token configured, same DB lease transaction
                  |
         +--------+--------+
         |                 |
       owner            contender
         |                 |
 getWebhookInfo OK    STANDBY_OTHER_OWNER
         |
 durable offset (or skip stale backlog for new token)
         |
   getUpdates -> fence check -> process -> durable cursor
         |
      renew lease
         |
 change/expiry/storage failure => cancel worker -> refuse stale dispatch
```

This is a **database-level ownership contract**, not proof of exactly-once delivery under network partitions. An in-flight provider HTTP request may complete after a process crash; fence checks prevent stale application processing after recovery, but cannot cancel the Telegram server's already accepted request. Shared SQLite over an unreliable network filesystem, unsynchronized host clocks, old binaries ignoring the lease, and Telegram webhooks are **independent production risks**. Verify clock sync, canonical DB path, worker inventory, and provider control mode before activation. Do not infer distributed safety solely from a passing local test.

## New Phase 5: legacy management endpoint hardening

- Legacy target add/update/delete/test actions in both administrator and user-facing Kite Telegram APIs refuse modifications after the per-user bot route is activated. They remain read-only for historic evidence.
- Mutating legacy target operations and their test sends reserve the **same durable legacy-send lease** used by all migrated alert adapters, preventing a cutover race between target editing and provider transmission.
- Linking/resuming an old chat no longer calls `telegram_lifecycle.expire_backlog()`. Undelivered broker/protection messages remain available for supervised delivery/audit; do not silently delete evidence to avoid a burst.
- Admin global control-bot settings are independent of customer target records; token rotation of either bot does not reassign a Kite account to admin.

## Read-only release/rollback compatibility command

From the inspected Sterling source tree, after backing up and independently identifying the **canonical** runtime database:

```bash
python3 scripts/check_telegram_release_preflight.py \
  --db /absolute/canonical/path/to/sterling_paper.db \
  --candidate EXACT_REVIEWED_40_CHARACTER_GIT_SHA
```

The checker opens SQLite read-only and checks: (1) source ancestry and critical fenced-route/offset code at the exact candidate Git SHA; (2) expected Telegram route, old-recipient in-flight, polling-owner and cursor schemas; (3) active user-bot cutover counts; (4) outstanding old-send leases; and (5) poll-owner rows not yet released. It never reads or reveals bot tokens, never deletes/expirs a lease, never changes the database, never opens Kite, never restarts a service, and never claims production approval. `static_preflight_passed` means only that these **limited** static checks passed. The release requires independent live review.

**Rollback invariant:** once any customer has been cut over, never start an older backend that ignores `telegram_user_alert_routes`, `telegram_alert_legacy_leases` or polling ownership. Such a binary could resume delivery to the old admin recipient. If a compatible rollback candidate is unavailable, stop Telegram dispatch (not broker recovery), preserve the exact backup and all pending lifecycle events, and perform a reviewed repair. The CLI intentionally blocks when an orphaned old-send or polling-owner record remains. No automatic `DELETE`, TTL bypass or dashboard button is provided.

## Release acceptance checklist (not yet satisfied)

1. Independently review all four stacked PRs plus this Phase 5 PR and pin every exact SHA. Resolve hosted CI evidence on that specific immutable head. Previous hosted CI did not run on the draft cutover head.
2. Inventory all actual backend hosts and Telegram pollers (admin, user bot, alert workers, webhooks). Prove the old binaries and webhook owners cannot consume the same bot or send old customer destinations. A file lock on one host or one SQLite path does not prove this across separate systems.
3. Confirm a real separate user-bot BotFather token through Telegram `getMe`, verify ID is not the admin bot, verify the user entered their own numeric Telegram ID, and confirm `/start` private sender proof.
4. Validate the administrator-specific feature approval, grant expiration/revocation, privacy-safe MFA invitations, user-bot `/confirmalerts`, and actual receipt/acknowledgment on supported devices. No trading, order or Kite authenticator bypass is implied.
5. Verify all old customer destinations are mapped to their correct Sterling user (AA0595 belongs to its user, VWR597 belongs to its customer, Sravya to their user), with zero cross-account log disclosure. Audit historic messages separately without deleting evidence.
6. Verify broker-flat/managed recovery evidence, safe-mode and HALT, backup + actual restore, exact frontend/backend compatibility, in-flight durable lifecycle outboxes and release rollback plan. **Unknown broker exposure remains a blocker**; do not equate single-user AA0595 readability with complete fleet validation.
7. Activate each user-bot cutover individually only after the lifecycle queue and legacy in-flight sends are clear. Monitor new delivery and stale leases, then independently confirm production health and rollback compatibility before enabling further accounts.

## Source-level evidence

- 304 Telegram, notification, lifecycle, migration, polling-fence and rollback-preflight tests passed in isolated development.
- 127 independent account-policy / Kite-login / access tests passed.
- 26 focused React UI tests, TypeScript and frontend production build passed.
- A broader unrelated presentation-manager test reports an existing baseline message mismatch on both the parent and this branch; that result is not a Telegram regression, but it remains an independently open test failure.

**No Telegram token provisioned, no live customer chat sent, no real broker API called, no production database opened, no source merged, no backend restarted and no Cloudflare publication performed.**
