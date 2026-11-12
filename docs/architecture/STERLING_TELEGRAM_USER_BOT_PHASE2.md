# Sterling Telegram platform — Phase 2 implementation / review contract

Date: 2026-11-12. **SOURCE-ONLY, NOT DEPLOYED OR PRODUCTION AUTHORIZED.**

## Identity and control separation

| Concern | Administrator | Sterling user | Telegram API |
|---|---|---|---|
| Admin control bot | Own verified private Telegram chat; platform status and enrollment count | No access | Historic token preserved; no Kite login, P&L, trading, positions, scan or panic command dispatch |
| Sterling user bot | Configure distinct BotFather token, verify environment-owned token, review identity proof, approve/revoke individually | Submit numeric Telegram ID from signed-in Sterling account and open expiring `/start` deep link | Independent worker, separate token/getUpdates queue; private sender ID must match submitted ID |
| Permissions | Approve explicit `alerts`, `account_health`, `mfa_help` only; optional expiry and CAS revision | See only granted read-only menu items | Every callback and outbound request rechecks persistent grant and exact Telegram sender |
| Kite authentication | Dedicated, audited Kite-login permission independent of workspace access (PR #636) | Can manage own Kite logins only if separately granted | No broker login, token reveal or trade routing in this new bot |
| MFA recovery | Admin MFA-reset operation remains separately secured; can send approved security guidance | Use pre-existing one-time recovery codes or complete normal Sterling enrollment after approved reset | Never receives or generates a TOTP seed, QR, recovery code or a substitute Zerodha authenticator code |

## New actual flows

1. An administrator connects a **different** BotFather user-bot token under Telegram Control. The backend checks Telegram `getMe` and rejects the known admin-bot token and bot ID, encrypts the new token, persists a fingerprint-to-username binding and audits the configuration change. A server-environment token can be verified via the same admin UI without exposing it.
2. The authenticated Sterling user enters their **positive numeric Telegram user ID** in Settings → Telegram. The server atomically creates a private 15-minute `/start` nonce, stores only its SHA-256 digest, rate-limits repeat requests, and returns a link *only to that authenticated user*. A duplicate Telegram ID across accounts is refused. No chat is messaged as a side effect of unverified submission.
3. The person opens that link in the **distinct user bot** and presses Start. Telegram's private sender ID and chat ID must match the pending numeric ID. The nonce is consumed atomically, once. Verification only moves the account to `verified` — no features become accessible until the admin approves.
4. The designated admin sees verified requests, grants only the implemented features, optionally sets expiration, and can revoke without deleting customer identity or credentials. The binding policy has a monotonic revision; stale grant/revoke screens are rejected (reload). Old bot identity cannot silently transfer a verified binding to a new bot identity.
5. The bot responds to `/menu`, `/help`, and tightly allowlisted callbacks only for the exact approved Telegram sender. A grant is reread before each command. It displays a stored owner-scoped count of linked Kite accounts (NOT live holdings, P&L, positions or broker health), alerts eligibility information, and recovery **guidance** only. No provider-mutating commands or secrets are exposed.
6. The admin MFA invitation endpoint requires an approved, verified user-bot identity **and** `mfa_help` grant. It is rate-limited, audited, and delivers a secret-free Sterling setup instruction only. It refuses already-active MFA enrollment without a separately authorized reset.

## UI/UX contract

- Telegram Control includes two separate bot profiles (admin/user), explicit setup and connection/worker states, verified username, administrator-only token entry, guided user enrollment and review, per-capability toggles, optional grant expiry, revoke, and secret-free MFA invitation.
- User Settings has a 3-step process: **Submit ID → Verify private bot → Await admin approval**. Exact Telegram IDs are masked in the user API after submission. A bot without verification/configuration cannot accept an enrollment. Responsive keyboard-sized controls use semantic focus states, status text, and error descriptions.
- No bot chat is trusted as Sterling sign-in. The user's Sterling login/MFA remain independent from the Telegram enrollment.

## Current limitations and release blockers

- **User-bot alert delivery migration is not completed.** Existing customers may have legacy alert targets on the admin bot. These must be migrated with per-recipient delivery/acknowledgment proofs and a rollback plan. Do not silently stop a protective notification or make duplicate alerts without acceptance evidence. The `alerts` grant currently describes eligibility; its menu explicitly does not claim live delivery. The admin bot retains existing alert transport but its **interactive** commands are restricted to platform-only reads.
- The new user-bot is **read-only**: no Kite login action, no broker status query, no position/portfolio details, no trading or order controls. Additional features must be separately implemented and security-reviewed, and every feature requires a dedicated server-side grant.
- Long polling is process-local with Telegram conflict backoff; multiple production workers need a proven single-owner lease and replay/dedupe contract. Telegram provider failure is neither a broker halt nor authorization to retry orders.
- MFA invitations are notifications pointing to Sterling's authenticated login, not a passwordless login mechanism or a newly minted one-time recovery token.
- No production Telegram bot tokens or chat IDs were provisioned in this PR; no production deployment, UI publication, backend restart or release approval was performed.
- Before release: independent security review, full hosted CI, real-device mobile and Telegram /start confirmation, broker-safe shared backend maintenance gate, rollback restore, outgoing legacy alert migration, rate-limit/replay tests and production observation are mandatory. Historic customer bot data/messages must be handled as incident evidence, not deleted.

## Verified source evidence

- Backend focused tests: 211 pass (baseline plus changed account, Telegram controller and MFA paths); additional 5 explicit policy/security tests were added after the first run and must be rerun.
- Frontend: TypeScript `tsc --noEmit` pass, focused 22 tests pass, production build pass (non-blocking bundle-size warnings).
- Every test ran against isolated disposable environments; **none is a production deployment acceptance check**.
