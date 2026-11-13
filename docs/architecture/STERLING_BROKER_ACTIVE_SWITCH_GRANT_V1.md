# Sterling broker execution account switching — authorization hardening

Date: 2026-11-13. Status: **source-only dependent draft**. Based on broker Accounts Studio draft PR #641, itself stacked on open Telegram/security drafts #636–#640.

## Product distinctions

The product now has two completely different account choices:

| Selection | Effect | Required authorization |
|---|---|---|
| Preferred sign-in | Chooses the first assigned Kite profile in the user's login picker | Active Sterling user + explicit admin-issued Kite login grant + owner-scoped preference CAS |
| Active execution account | Changes the account used by Kite orders, quotes, positions and ticker recovery | Active Sterling user + explicit admin-issued Kite login grant + existing broker flatness / pending intent safety checks |

The platform administrator manages Kite profiles on behalf of regular Sterling users but **does not inherit a personal broker account** or the ability to authenticate as a user. AA0595 and VWR597 are two different normal Sterling-user accounts; one owner's grant does not authorize the other owner.

## Security finding

Before this patch `POST /api/v1/kite/accounts/{account_id}/activate` checked account ownership and detachability but **did not** call `require_kite_login`. Consequently a user whose administrator revoked Kite-login-management access could still select an existing Kite account as the execution account. The new preference endpoint already checked that same grant. This was inconsistent with the administrator-controlled user permissions model and potentially altered downstream order-routing selection without an explicit broker-login-management capability.

## Fix

1. Require the designated administrator-issued `Kite` feature and `user_kite_login_grants` capability **before** entering the active-account lock.
2. Revalidate the capability **inside** the lock, so revocation during lock acquisition refuses the operation.
3. Retain the existing `kite_accounts.get(user.user_id,...)` owner check, the `_require_account_detachable` broker exposure/pending intent verification, `accounts.set_active` transaction and tenant-specific ticker shutdown. No new privileged bypass, broker order route, token disclosure or emergency exit mechanism is created.
4. A regular user's AccountCard disables `Set as active` until the read-only access check confirms permission. A denied grant explicitly asks for administrator approval; an outage is labeled as unverifiable, displays a retry button, and keeps the button disabled. The browser state is convenience only; the backend independently enforces the grant.
5. Preserve the distinct preferred-login selection and avoid any implicit execution-account switching in that operation.

## Evidence, failures and release gates

- Isolated red-team prepatch tests proved the defect: unauthorized owner switch and platform-admin attempt did not produce `403` (two failures); authorized owner path already passed.
- Focused patched tests pass and prove revoked/missing access blocks switching without ticker side effects, an approved regular Sterling user can reselect their owned account, and admin identity does not inherit a Kite login.
- Existing broker safety tests were moved to a **synthetic regular user with explicit Kite-login access**, not mock authorization bypass. Pending Kite order, active SIP and idempotent live-order refusal remain enforced.
- **177 combined backend tests passed** on this follow-up branch. **93 React frontend tests**, TypeScript compilation and production frontend build passed.
- The broad legacy `test_kite_router.py` module includes outdated admin-as-broker login fixtures; a representative logout test fails with `403` on unchanged parent PR #641, independent of this change. Other cases in that legacy module require a separate harness modernization. Do not claim the full repository test suite passes on this basis.
- Hosted GitHub Actions **not running** on stacked PR #641 because current `.github/workflows/ci.yml` and `work-record.yml` only match PRs targeting `main`, while this series targets non-main draft bases. That is an outstanding CI-coverage issue, not a passing check.
- **No real Kite browser, TOTP, positions, account token, broker order, production database, Telegram chat or server restart used or modified.** No live-execution approval. SAFE_MODE/HALT and independent broker recovery guards remain in force.

## Remaining release controls

Independent security review must verify that the separate Kite-login grant is the correct product authority for active execution-account selection, that broker recovery remains possible under admin revocation, and that no legacy endpoint allows unauthorized account selection. Update hosted exact-commit CI and legacy test fixtures, verify frontend/backend compatibility and actual backup/restore, then perform owner-approved live-device Kite login acceptance. No merge or deploy until those prerequisites pass.
