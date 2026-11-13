# Sterling bots, Kite ownership, and MFA: target product/technical design

Status as of 2026-11-12: **partial implementation**. Do not mistake merged source, test pass or a configured recipient for a running secure user bot.

## Identities and bots (independent)

| Scope | Admin console | Admin Telegram bot (@myalgo147bot) | Sterling user bot |
|---|---|---|---|
| Platform roles and grant administration | Manage | Read-only platform alerts and diagnostics | No |
| Kite account registration/assignment | Manage (audited) | No customer Kite session/position access | Show only assigned owner accounts |
| Kite login | Grant/revoke per user | Never assumes or drives admin's Kite account | Only with explicit, unexpired admin login grant AND user account ownership |
| Kite trading | No implicit authority | No broker orders | Separate strategy/entry/exit authorization; protective exits cannot depend on Telegram |
| Enroll Telegram | Approve and revoke verified binding | No customer enrollment | Bot /start requires user verification and active admin approval |
| MFA setup | Verified admin reset + send nonsecret invitation | No secret dissemination | Invite user to Sterling's authenticated MFA onboarding |

## Experience architecture

```
ADMIN CONSOLE
  Telegram → Bot credentials (Admin | Sterling Users)
    → Verify bot token via getMe → test safe delivery → check polling/webhook
  Users → [user] → Telegram enrollment
    → Requested → identity verified → Approved → bot access enabled
    → Suspend / revoke / resend invitation / status + audit timeline
  Users → [user] → Features
    → Signals / positions / account health / Kite-login / authentication recovery
    → independent expiring grants; defaults disabled

STERLING USER
  Settings → Telegram → Submit Telegram ID
    → Pending administrator approval
    → Open Sterling-user bot and press Start
    → Verify binding (signed, one-time, account-bound, short expiry)
    → Approved capabilities shown; unsupported features invisible and API-denied
  Help → Can't use authenticator?
    → Existing one-time recovery code OR administrator-verified reset
    → Nonsecret Telegram setup invitation
    → Password login → Sterling MFA challenge → QR + key displayed ONLY in Sterling
```

## Completed in current implementation branch

* Explicit administrator-only, audited, CAS-controlled, expiring `user_kite_login_grants` permission; distinct from Kite workspace feature and broker configuration editing. New login attempts, OAuth-style callback, assisted login and saved login credentials require the permission and account ownership.
* New read-only user authorization status endpoint, and admin UI for grants and expiry. Revocation does not log out a customer, cancel protection, or alter broker credentials, positions or GTTs.
* Admin MFA setup invitation API for **dedicated, reachable non-admin bot** only; refuses live MFA-enrolled users (must separately reset with admin TOTP), suppresses raw QR/key/recovery-code disclosure, checks configured HTTPS origin, logs audited send attempt and rate-limits to one per five minutes.
* Legacy administrator bot cannot list user-owned Kite accounts for assisted login; customer morning login reminders cannot forward to the administrator controller chat.

## Work remaining before user-bot production acceptance

* Implement a distinct global Sterling-user bot token / polling or webhook worker and its admin-managed lifecycle, without sharing the control-bot token or update queue.
* Persist user-submitted Telegram ID and approval as a separate identity-binding state machine; verify the chat sender via actual `/start` update and an expiring server-side nonce, not just a manually entered chat ID or a successful `sendMessage`.
* Expose a per-feature Telegram allowlist per user with audit trail, expiry, revocation and server-side enforcement for every command, callback and alert dispatch; no generic `admin` or `default` fallback.
* Move dedicated user alerts away from historic shared admin-bot `system_bot` destinations after an operator-approved migration; do not delete historical chats or disclose cross-tenant details.
* Replace admin bot's legacy Kite trading commands with platform-only status, approvals and incidents. No admin account is required to possess a Kite login.
* Complete MFA reset/notification delivery telemetry, accessibility, mobile user onboarding, webhook replay prevention, update deduplication, cross-worker locks, recovery tests and independent security review.
* Update web app feature rendering to use `/api/v1/kite/login-management/access` as a hint. All actual mutating routes **must** continue enforcing the server-side grant.

## Acceptance checklist

- Customer A never sees user B's account or messages, even if they share the same Telegram bot username.
- Telegram chat ownership must be verified, and a private chat ID alone never grants Sterling authorization.
- Admin cannot reveal a user's TOTP seed. A Telegram message never includes `otpauth://`, recovery codes, TOTP secret or broker access token.
- MFA recovery never bypasses password/MFA enrollment; Kite recovery uses Zerodha's supported verification process.
- Revocation immediately denies fresh login and bot actions, without interrupting protective broker execution/reconciliation.
- No shared-backend restart without tenant-independent restart safety evidence; SAFE_MODE/HALT stay active.
