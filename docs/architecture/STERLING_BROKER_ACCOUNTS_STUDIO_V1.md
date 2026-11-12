# Sterling Broker Accounts Studio — product, UX and authorization contract

Date: 2026-11-13. **DRAFT / source-only / not merged or deployed.** Current verified provider surface: Zerodha Kite. Other broker integrations require independent provider adapter and authorization contracts before any login or order controls are enabled.

## Problem definition

The old Kite administration page made account assignment, sign-in status and saved credentials difficult to distinguish. Users sometimes did not see the TOTP input; the assisted-login field was rendered only for backend `awaiting_totp`. Rejected credentials, verification-form changes and missing administrator permissions had different outcomes with insufficiently clear recovery actions. The user reported a 1.4/10 experience; that score is subjective, not a baseline produced by instrumented UX testing. Acceptance needs live device usability tests, not a self-declared 10/10.

## Correct identity model

```
Sterling platform administrator (role=admin)
  | manages broker inventory / user access grants / preferences
  | DOES NOT implicitly own a Kite session or broker account
  v
Sterling user (role=user)
  |-- Kite broker profile A: created by user or provisioned by administrator
  |-- Kite broker profile B: created by user or provisioned by administrator
  |-- ... no product-enforced number-of-profiles cap
  +-- preferred sign-in profile: exactly 0 or 1, owner-scoped, revisioned
  +-- active execution profile: separate safety-governed state
```

AA0595 belongs to the requester's **regular Sterling user identity**. VWR597 belongs to another **regular Sterling user identity**. Both are Sterling users, not different account classes. An administrator is a separate platform identity and is **not required to have a Kite account**.

**Exclusivity:** Each broker profile is assigned to exactly one Sterling user at any instant. Multiple Sterling users may each have multiple independent broker profiles. Assigning one authenticated broker login concurrently to multiple Sterling users, or copying someone else's broker credentials to a new identity, is **not implemented** and must not be inferred from administrator access. Any future broker-sanctioned delegation needs an independently reviewed broker consent/authorization mechanism, not raw password or TOTP sharing.

## Administrator journey — Broker Accounts Studio

1. **Discover:** A responsive connection library shows each assigned user, Kite identity, stored-session state, preferred sign-in marker and active execution selection separately. Search by name, broker ID or owner; filter by Sterling user and sign-in state; view aggregate connection counts.
2. **Create:** Select one active regular Sterling user (admin excluded), label the broker profile, store API key/secret in the existing encrypted domain store. Optionally select **Make preferred after saving**. This is a two-operation process: the broker profile is created first; the preferred-login CAS request follows. If the latter fails, UI reports partial success; it never says the whole operation succeeded.
3. **Assign:** Existing owner-to-owner reassignment remains guarded by the broker-flat / pending-intent check and both tenant execution locks. Its saved session **and old saved password** are cleared. Historical fills, journals and exposure ownership are not rewritten. New owner must authenticate independently using an administrator-issued Kite-login management grant.
4. **Set default sign-in:** A separate administrator action changes the target user's login-picker preference using exact account ID, current owner ID, account revision/timestamp and preference revision. It does **not** call the trading account activation endpoint or change `is_active`.
5. **Edit/delete:** Existing credential replacement, broker-flat checks, confirmation dialog, and audit remain. Secret values are never round-tripped in the UI; only redacted hints and stored/not-stored states are displayed.
6. **Permission:** Broker workspace visibility, broker-login management grant, preference, and trading authority are distinct. A user without administrator-granted login management cannot authenticate or modify their preferred broker login.

## Sterling user journey — Connect / Verify / Connected

```
Choose one of my assigned profiles
  |-- account already marked preferred? preselect it
  |-- choose a different profile? user may set it preferred only with admin grant
  v
OPEN KITE (official login available as primary recovery)
  v
VERIFY IDENTITY
  |-- backend confirms recognized 6-digit verification challenge -> show TOTP/App Code
  |-- broker still opening -> show progress and explicit wait reason
  |-- verification method changed/unrecognized -> visible failure and official Kite fallback
  |-- no admin grant -> show access-blocker, disable start and auto-start
  v
CONNECTED
  |-- only after backend's durable signed callback and completed session confirmation
  +-- never infer connected from a stored token alone
```

The backend now supports the observed-source *pre-field chooser* state: after Kite explicitly accepts the saved password, the assisted-login browser can expose a known "Problem with Mobile App Code?" chooser even before a six-digit field exists. The one-time chooser action is bound to the genuine `https://kite.zerodha.com` origin and does not type, infer or submit a code. After the method is revealed, the browser waits for the field to become visible; the selector runs only once and will not toggle a second time after a successful reveal. The existing fallback still fails closed if no valid method appears. A synthetic Playwright regression tests both already-visible and initially-hidden challenge variants and validates the owner-scoped signed callback, plus untrusted-origin and repeat-click prevention checks. This is not evidence that a current live Kite page has exactly that UI state.

The backend's `awaiting_totp` state is intentionally required before Sterling accepts a code. Showing a fake TOTP input when Kite has not presented a recognized challenge would be deceptive and could submit a credential to the wrong challenge. Source inspection identifies this state coupling; it **does not establish the exact live failure cause** for an affected device/session. Production browser/console evidence is required to confirm whether the failure was selector drift, a broker challenge change, networking, a timeout, authorization or stale frontend deployment.

### UX and accessibility

- 3-step progress visible during assisted login; status text distinguishes waiting, code entry and signed completion. Activity detail remains available separately.
- Clear server-denied access state and an official Kite login recovery action; manual continuation is not hidden inside advanced settings.
- Forms label all inputs, display per-operation pending/denied states, preserve keyboard focus outlines and use minimum 40–44px action targets. Mobile layout stacks controls. No inline secrets or codes are logged, shown in browser previews or transferred to Telegram.
- Session-stored badge is described as **unverified**, not as evidence of a currently connected broker.
- Default sign-in and execution selection use distinct wording and badges so the user cannot confuse preference changes with trades or account switches.

## Backend implementation and invariants

**Table:** `kite_default_login(user_id PRIMARY KEY,account_id,revision,actor_id,updated_at_ms)`, created during the existing Kite account schema initialization. A preference is returned as an account ID only while the exact referenced account belongs to that Sterling user and is a live Kite profile. After a reassignment, the old owner's preference automatically resolves to `null`, preserving its revision for correct concurrent updates.

**Endpoints:**

| Endpoint | Caller | Effect |
|---|---|---|
| `GET /api/v1/kite/accounts` | Sterling user | Adds `preferred_login_id` and `preferred_login_revision`; existing `active_id` remains unchanged |
| `PUT /api/v1/kite/login-preference` | User with Kite feature + explicit login grant | CAS update for one of their own profiles only |
| `GET /api/v1/admin/brokers` | Administrator | Lists registered profiles plus per-user login preferences |
| `POST /api/v1/admin/brokers/{id}/preferred-login` | Administrator | CAS update bound to account owner and observed `updated_at_ms` |
| Existing broker CRUD and `/assignment` | Administrator | Preserved existing ownership, financial safety and audit checks; target admin identity refused |

**Atomic correctness:** User preference changes acquire `account_lock` and `BEGIN IMMEDIATE` on SQLite; inside the transaction the service checks actor administrator privilege or a currently active owner with both Kite feature and unexpired login grant. It verifies account owner from the database, exact preference revision and writes an audit event with the preference change. `kite_accounts.is_active`, Kite access tokens, pending intents, positions and GTTs are untouched by preference changes.

**Reassignment hardening:** `accounts.reassign` validates that the new owner is an active regular Sterling user, clears access/refresh tokens, removes both old and potentially stale target automatic-password records, and writes an audited `saved_login_cleared` flag. No username/password/TOTP data are migrated between Sterling users, even if the administrator initiated the move.

## Test evidence (isolated source, not production)

- Final combined source acceptance: 171 backend tests passed across preference/CAS/permission, Kite accounts, workspace assignment, assisted login and account policy. 10 focused preference tests verified unrestricted profile count, admin exclusion, cross-user denial and no execution-account change.
- 90 React UI tests passed on the final source across Broker Accounts Studio, Administration user isolation, assisted Kite login, ConnectPane permissions/recovery, and simulation contexts.
- TypeScript compilation passed; frontend production build passed. The focused assisted-login backend suite also passed 46 synthetic tests, including chooser-first and origin/replay restrictions. Final immutable-head tests, real-device acceptance and hosted CI remain required before release approval.

## Release blockers and explicitly excluded scope

- This branch is based on the **draft Telegram release chain** and should remain a separate review PR. It is not proof that all its parent PRs are approved.
- No live Kite API, TOTP, passwords or broker credentials were used in QA. Real Kite verification, iPhone Safari, Android, multi-account switches and assistive-technology accessibility have **not been accepted**.
- User-visible connected status must be confirmed against fresh Kite evidence, not simply a saved token window. Existing broker flatness, SAFE_MODE/HALT, independent broker risk review and CI release gates stay in force.
- Other broker integrations are not automatically enabled by these generic UX patterns; each requires provider-specific authentication consent, field validation, callbacks, token lifetime, reconciliation and operations safety reviews.
- A full broker credential vault with simultaneous multi-user access and automated sharing is outside scope. No public route should expose another user's saved credentials or TOTP seed.

## Follow-up: Cancellation outcome and unavailable login grant (2026-11-13)

The previously implemented active-login Cancel button prematurely claimed "cancelled" on an HTTP DELETE response, even when Kite had completed its callback concurrently. The new flow reads the owner-scoped immutable attempt ID again after DELETE and differentiates:

- `cancelled`: clear the six-digit code and confirm cancellation;
- `done`: report that Kite completed first and refresh account/broker status;
- another terminal phase: report the observed final phase without falsely asserting cancellation;
- still active, failed read-back, or unknown state: **no success claim**; explicitly request connection review before another attempt.

The existing "Cancel existing login" recovery flow already followed these rules. These additional checks align both actions without changing the backend broker cancellation API.

An embedded Kite login's permission check now treats `allowed !== true` as denied while loading, unavailable, or explicitly rejected. A failed query displays **permission could not be verified** with a retry action. It does not auto-start an assisted login or test saved broker credentials on uncertain authorization. Server-side grant checks remain authoritative; the UI is additional fail-closed feedback.

**Synthetic acceptance:** 171 backend tests, 94 React UI tests (including 4 additional cancel/permission cases), TypeScript and production frontend build passed. No live Kite session, account, TOTP, position, order, Telegram notification, production host, or Cloudflare deployment was accessed.


## Guarded handoff to official Kite login (2026-11-13)

A further audit identified the possibility of opening an official Kite login while the same Sterling user's assisted login is still running. The previous recovery link launched official login directly, creating competing verification attempts with potentially ambiguous callback/session outcomes.

The updated manual fallback calls the same owner-scoped cancellation procedure as the active-login Cancel action before starting a second sign-in. Manual fallback opens only if the exact attempt is read back in `cancelled` state. If the attempt already completed, Sterling reports that the connection finished and refreshes broker status. If the cancellation result remains unknown, it **does not** open another login, claim cancellation, or issue a fresh broker API call. A terminal failed attempt can use the official Kite recovery path directly. All callbacks and permission checks remain scoped to the current Sterling user.

Final isolated source acceptance after this patch: **171 backend** and **96 frontend tests** passed; TypeScript and production frontend bundle passed. Tests cover verified cancellation → manual navigation, raced completion → no manual navigation, unknown outcome → no second login, and the separate explicit Cancel button. Real Kite interaction, broker browser approval and mobile-device acceptance remain open.
