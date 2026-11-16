# Approved Telegram experience and Kite orange release

Source PR: #687 (`ac4abec252d86764b6f147a1243b75cd9254cedc`).

KITE To-do: `138ac4765d08`.

The user approved this manual frontend release and waived independent review for it. GitHub protections and all operational safety controls remain required. This documentation-only follow-up preserves the complete user-facing release explanation in first-parent history; it introduces no additional application behavior.

Todo ID: 138ac4765d08

User summary: Restore familiar login controls, simplify Telegram and use Kite orange across Sterling.
User detail: Restore inline paste, authenticator/recovery buttons, mobile app opening and remembered sign-in surfaces; use exact Kite orange #FF5722.
User detail: Guide users through private connection, administrator review and approved features; show invitation expiry and replacement cooldown.
User detail: Open Telegram administration on the review queue, summarize permission edits and separate routine reviews from bot setup.
User detail: Replace darker brand-orange fills and accents across Sterling; pair orange controls with readable text while preserving blue, warning and trading-status colors.
Why it matters: Users regain familiar sign-in controls and can see their next Telegram step; administrators can focus on verified requests without changing trading permissions.

The public login document introduced in #671 replaced the previous presentation with a hardcoded dark blue page. This restores the familiar controls while keeping password plus MFA mandatory and private application files protected. The login action accent is exactly Kite orange #FF5722, verified from the official Kite login button without signing in. It no longer inherits a preset’s purple action color. An explicitly saved custom accent remains a user preference. Build-time presentation data comes from the existing appearance catalogue, without loading private application JavaScript before authentication.

The user subsequently expanded color scope across the application: shared brand/orange/deep/fill tokens, legacy brand fallbacks and paired text were aligned to #FF5722 in both light and dark. Blue controls retain their own foregrounds; semantic warning/trading ink, data and permissions remain independent. Explicit custom accents remain user preferences.

Telegram flow changes are scoped to the administrator hub and signed-in user's enrollment card. A valid private invitation becomes the primary action. Expired links disappear; duplicate invitation requests are disabled during the replacement cooldown. Verification, revocation or a changed bot removes the old invitation. Permission grants remain server-confirmed and explicit. Setup details are collapsed after a bot is configured. No automatic grants, alert migration, broker actions or risk changes.

Related: #679, #671. The separately authorized read-only grant for the existing verified Sterling user was saved through the designated administrator session; existing alerts/security-assistance selections and legacy alert routing were preserved. That operational change is separate from this source change.

Verification: 1. On the candidate build, open /login while signed out. Confirm remembered colors, the password visibility control, and, after signing in yourself, authenticator/recovery buttons plus the inline paste icon. Mobile app opening remains device dependent.
2. As a Sterling user, open Notifications → Telegram workspace. Connect once, reuse the private invitation, and confirm replacement is disabled during cooldown. Expired links must disappear; verification must show administrator review rather than another enrollment form.
3. As administrator, open Administration → Telegram. Confirm User access opens on Needs review. Selecting the standard read-only preset must only edit choices; saving remains explicit and concurrent changes must block stale edits.
4. Check Telegram views at mobile width and in light/dark themes. Existing alert routing, SHADOW/SAFE_MODE and trading permissions must stay unchanged.

Validation: Local checks and limitations are listed below.
- 282 tests passed across 27 style, palette, appearance, login, Telegram and broker-login presentation suites. Coverage includes explicit orange/dark-text contrast, preserved blue pairs, stale permission revisions, invitation cooldown/expiry and server-confirmed verification/revocation.
- 11 Node tests passed for public login presentation, private bundle boundary, verified navigation/MFA/refresh, WebSocket authorization and authenticated release proof.
- Production TypeScript/build passed; existing large-chunk and native-config import advisories remain.
- Isolated CUA visual review: user and admin flows, light/dark presentation, 390px mobile layout; no horizontal overflow; inline paste target 44px. Synthetic data only, no real credentials or Telegram sends.
- Public login presentation is emitted from the current appearance catalogue; consistency test passed. CUA computed colors confirm #FF5722 with dark text for login and shared controls in both light and dark modes.
- Remote CI was not used as a passing signal; the user previously requested manual validation.

Delivery status: PR #687 source merged at ac4abec252d86764b6f147a1243b75cd9254cedc; this follow-up records user-facing release metadata only. User explicitly approved manual release and waived independent review for this release. Implemented and locally validated. Frontend publication is pending the final immutable release artifact. Current live release remains dbf6b8f289091b10c3a66a890d9e537f70825cea. Committed backend/main.py and backend/app match the deployed release exactly. Normal frontend-only compatibility and publication checks remain required. GitHub protections, SHADOW/SAFE_MODE and backend continuity remain in force. No backend restart is requested. No backend restart or live trading change is requested. The previously observed provider WebSocket 403 remains a separate unresolved operational issue.
