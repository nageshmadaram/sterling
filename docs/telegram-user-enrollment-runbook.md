# Sterling-user Telegram enrollment — administrator runbook

**Scope:** Shared, read-only Sterling-user bot. This is not the platform administrator control bot, an authentication factor, a broker login, or an order-execution surface. This guide does not authorize a production release.

## Who configures what

| Actor | Location | Responsibility |
| --- | --- | --- |
| Sterling designated administrator | Administration → Telegram → Bot connections | Create a distinct user bot with @BotFather, securely configure/verify its credential, inspect worker and bot identity |
| Sterling individual user | Notifications → Telegram workspace | Select **Connect with Telegram**, open the single-use private link, and press Start; no numeric ID entry required |
| Sterling administrator | Administration → Telegram → User access (or Users → selected user → Telegram) | Review only verified identities, approve scoped features, set expiry, revoke, and separately activate alert cutover |
| Telegram bot worker | Server backend | Receive private /start proof and allowlisted commands; no user secrets or broker controls |

## Administrator: provision the user bot

1. In Telegram, open [@BotFather](https://t.me/BotFather) and use `/newbot`. Create a different bot from the administrator control bot.
2. In Sterling, open **Administration → Telegram → Bot connections → Sterling User Bot**. Paste the new token in the administrator-only form and select **Verify and connect user bot**. The backend checks Telegram `getMe`, enforces separate bot identity, encrypts the token before saving, and binds a verified username to its fingerprint.
3. Alternatively, provision `STERLING_USER_TELEGRAM_BOT_TOKEN` only in the protected **backend environment**. Restart the appropriate backend service under an approved maintenance procedure, then select **Verify server-configured bot** in the admin UI. An environment-managed secret takes precedence over the database token, so normal UI token replacement is intentionally disabled.
4. Confirm the admin page reports the expected `@username`, configuration source, and worker state. The reported worker state comes from the responding backend process: it is a diagnostic signal, **not** independent proof of a healthy singleton long-poll consumer. Verify actual polling, lease owner, absence of a competing Telegram webhook, and a live private `/start` response before declaring readiness.
5. Never place tokens in frontend code, user profiles, URLs, messages, screenshots, logs, CI artifacts, or an issue/PR. Never reuse the administrator control bot token.

## User: verify and request access

1. Sign in to Sterling (not Simulation) and open **Notifications → Telegram workspace**.
2. If the screen says setup required, the administrator must finish the previous section. The user cannot configure a bot credential. The page refetches its state at 10-second intervals.
3. Select **Connect with Telegram** to obtain a 15-minute one-use link generated only for the authenticated Sterling account. Open the link on **your own Telegram account**, tap Start. The bot reads the genuine private sender ID; no manual ID is needed. Do not forward the link to anyone.
4. The UI changes to **Verified — awaiting administrator approval**. A standard read-only Kite/Signals dashboard request is queued automatically for newly verified one-tap and manual links. This **does not grant** any account data or trading permissions.
5. Already-approved users who previously had alert-only access can select **Request my dashboard access** in Sterling **or use /requestdashboard in the private user bot** without relinking. Repeated requests are idempotent; both user and administrator see pending status. Bot `/menu` also shows **Dashboard approval pending** while the request is open.
6. For users with a legacy process, the **Advanced** section retains manual numeric ID registration. After Start, the same dashboard request is queued automatically. Switching between invitation methods invalidates the older proof; only the replacement link can complete enrollment. A user cannot override an approved binding: the administrator must revoke it before relinking.

## Administrator: approve and separately enable delivery

1. Open **Administration → Telegram → User access → Access state: Dashboard requests**, or select the user's Telegram tab. Dashboard requests sort above ordinary users and are counted in the pending review metrics.
2. Confirm the binding status is `verified` or previously `approved`. The permission checkboxes are intentionally disabled for `unlinked` or `pending`; do not bypass identity proof. Select **Standard read-only dashboard access** to prefill `account_health`, `broker_read` and `signals_read`; review then explicitly approve/save. This preset never enables trading or activates alert delivery.
3. Grant only the required features: `alerts` (eligibility), `account_health` (owner's stored connection status), `mfa_help` (secret-free guidance), `broker_read` (live read-only funds, positions and orders), and `signals_read` (user-scoped timestamped signal snapshots). New sensitive views require **explicit** opt-in grants and do not inherit prior `alerts` permissions. Consider an expiry. Approval requires the revision reviewed when editing began and records an audit entry. If background polling detects another permission update, discard stale edits, review the new state, then save explicitly.
4. For live user-bot alert delivery, the user must select **Confirm alert delivery** inside the verified bot. The admin then checks a fresh two-way receipt, any in-flight legacy sends, and the current binding and route revisions before selecting **Activate user-bot alerts**.
5. Revocation must fail closed. Never silently revert a migrated user's alerts to the administrator bot, clear historical messages/leases, or route account-specific data across tenants.

## Troubleshooting and release checks

| Symptom | What it means | Minimum safe next action |
| --- | --- | --- |
| `Not submitted`, `Unlinked`, checkboxes disabled | No verified identity is available for approval | Check bot setup; user selects Connect with Telegram and completes private /start |
| `token_set: true` but `configured: false` | Credential exists but the token fingerprint has not been bound to a verified username, or configuration is incomplete | Admin selects Verify server-configured bot or reviews failed verification; never auto-approve |
| `configured: true`, worker not `polling` in the responding process | Worker readiness is not demonstrated by that API response | Inspect actual runtime worker, long-poll ownership, webhook conflict, and /start delivery |
| User shows `pending` | Invitation was created but private sender proof has not completed | Open same-account private link or request a fresh link after cooldown |
| User shows `verified` | Proof passed, no administrator grant yet | Admin reviews the queued dashboard request and approves required features |
| Existing user shows `Approved` but only `My alerts` | Earlier grant has no financial or signal permissions | Select Request my dashboard access; the admin sees the pending request in Dashboard requests filter |
| Approved but alert mode `legacy` | Grant alone does not change delivery routing | User confirms private delivery; admin verifies empty queue / zero in-flight sends before cutover |
| Bot token rotated | Token fingerprint changes; user-bot identity and prior alert delivery receipts must not be inferred from the new credential | Reverify the bot identity; if changing to a different bot, revoke/migrate existing bindings before switching, and require fresh private alert confirmation |
| Admin sees the system bot but not user bot setup | Wrong administration surface | Use Administration → Telegram → Bot connections, not the old legacy recipient editor |

## Acceptance evidence

- Exact main/branch commit SHA, backend API compatibility and frontend build.
- Authorized administrator can configure; regular users receive 403 on admin endpoints.
- Admin control bot and user bot are different Telegram bot identities.
- Real Telegram private `/start` establishes sender ID ownership; replay, duplicate IDs, cross-tenant requests, expiration, and rate limits fail closed.
- No approval or bot commands are available until verification; granted commands are filtered by user and current revision.
- One-tap link is bound to the verified current user-bot token fingerprint; expiration, replay, mismatched bot and duplicate Telegram IDs are denied.
- Bot `/menu`, `/kite`, `/funds`, `/positions`, `/orders`, `/signals`, `/alerts` are read-only and show only explicitly granted features. Kite connection is recorded status, not an authentication action. Funds, positions and orders require a successful **live** Kite read; unavailable sessions are never reported as flat or zero. Signals use bounded, stored per-user SuperTrend, Snapback, Gamma-Unwind and EMA Trend records; they may be incomplete and **are not live trading recommendations**. The bot never initializes a strategy runtime, triggers a scan, consumes a signal queue or initiates broker activity.
- New read-only grants are stored separately from legacy grants to preserve the existing immutable SQLite CHECK constraint and do not bypass revoked or expired permissions.
- A broker read rechecks the configured bot identity and current grant state after awaiting Kite and before sending data to Telegram. No bot token, MFA seed, broker token or credentials are returned.
- Single-owner poll/offset recovery and webhook conflict handling verified with the real runtime.
- Feature tests, production safety checks, real-device responsiveness, secret redaction, recovery/rollback, and independent approval recorded.
- No Telegram bot integration by itself authorizes broker activity. Preserve SHADOW/SAFE_MODE and live-execution restrictions.

## Continuation audit — 16 November 2026 (draft source only)

- Manual Start now queues the same read-only request as quick Start, with no grants. Switching invitation methods invalidates the older proof atomically.
- Administrator edits retain the reviewed revision through polling. Changed permissions require discarding stale choices before another explicit save.
- Private connection, broker and signal responses are suppressed if the configured bot changes before disclosure; grant/revision revalidation remains required.
- Telegram uses strict Kite position/order reads: absent sessions or malformed/absent payloads are unavailable, rather than a successful empty account. Raw positions require valid integer quantities and display `unrealised`, not total `pnl`, as unrealized P&L.
- One malformed Gamma instrument record no longer suppresses subsequent valid stored signals. The bounded reader still does not initialize strategies, migrate data, scan or execute orders.
- Real bot/device/Kite acceptance, schema backup/restore rehearsal and independent approval are still required. No live configuration, credentials, SHADOW/SAFE_MODE, broker state or release was changed by this audit.
