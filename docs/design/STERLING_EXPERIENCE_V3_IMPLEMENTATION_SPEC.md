# Sterling Experience V3 — Product Design & Implementation Specification

Status: **implementation foundation in draft PR #720; full-screen migration incomplete**.
Reference: https://hedgewall.in, used only for editorial composition and navigation principles. All branding, artwork, typography hierarchy, information architecture, wording, permission logic and interaction designs must be original to Sterling.
Last source review: 18 Nov 2026. Repository: nageshmadaram/sterling.

## 1. Design principles and non-negotiable constraints

1. Build one composable Sterling design system across the account gateway, KITE, Echo, Space, Tools, Administration, GitHub and profile.
2. Show trading and KITE-specific presentation **only** when the authoritative session policy grants KITE and the workspace is not hidden. This includes home cards, menu labels, workspace dialogs, search results, deep-link denial screens, notifications, demo art and promotional messages. Do not infer authorization from localStorage, the visible URL, theme, account tier or the presence of Kite credentials.
3. Authentication is intentionally entitlement-neutral. A pre-login request cannot be trusted to reveal whether a user has KITE access.
4. Keep backend feature guards, all broker/order risk and recovery gates, SHADOW/SAFE_MODE/HALT, independent-approval restrictions, and credential encryption untouched. No cosmetic UI change authorizes broker execution.
5. Do not rework player internals (Echo/Space fullscreen/video/audio/remote input) using blanket global overrides. Maintain component-owned stacking, exit/back behaviors and media playback on navigation.
6. Preserve existing theme preferences, legacy Light/Dark/Grey, Stellar and Control presets. Future LightV2 should compose the same tokens and use the existing Stellar-like drawer if that feature is accepted.
7. No false production verification: source commit, PR check, merge, deployment, public publication and independent approval are separate facts.

## 2. Visual foundation

| Layer | Specification | Implementation acceptance |
| --- | --- | --- |
| Brand | Sterling graphite, warm ivory and restrained orange; accessible token variants | Never alter financial gain/loss red-green semantics or Kite-owned brand identity |
| Display font | Iowan Old Style / Palatino / Georgia fallback stack, editorial page titles and public marketing | Serif only on expressive headings; user-selectable appearance remains respected |
| UI font | System sans/Segoe UI/Inter if locally available; no mandatory remote font | 16px minimum mobile form inputs, consistent line heights |
| Technical font | Existing system monospace, tabular numeric glyphs for quote tables | No ligature-induced ambiguity in prices, strikes or OTP digits |
| Type hierarchy | Intro 48-96px desktop, 35-52px mobile; page H1 28-40px; H2 20-26px; copy 14-16px; metadata 11-12px | Responsive clamp, avoid oversized heading lines or horizontal overflow |
| Layout | 4px rhythm; page gutters 20px mobile to 48px desktop; 12-24px card radii | All panes use min-width:0; no horizontal body scroll at 320, 360, 390, 430px |
| Motion | 140-220ms for hover, entry and drawer effects; no parallax required | Respect prefers-reduced-motion, no animation blocking login or media |
| Focus | Visible >=2px rings, at least 44x44px hit targets, strong contrast | Keyboard, TalkBack, VoiceOver and switch-control acceptance |
| Elevation | Fine borders, inset surfaces and one controlled soft shadow | Overlays must not look like nested competing modals |
| Backgrounds | Light: warm off-white; dark: near-black graphite with subtle gradients | Charts, graphs and data grids retain independent high-contrast palettes |

Use named reusable tokens in one file, not ad-hoc inline palette values throughout the app:
background/surface/elevated, foreground/secondary/muted, border/hover/focus, Sterling brand/action, success/warning/error, spacing, radius, shadow, type and motion.

## 3. Entry / authentication

Desktop: split editorial story (max 54% width) + secure form (max 550px). Header contains logo and two informational links. Original geometric illustration is optional, decorative and silent. Mobile: top logo, one short original heading, then the full-width form; illustration removed above 760px to avoid scrolling into the keyboard. No broker/trading artwork before verification.

Required states: unauthenticated, checking stored session, network error/retry, password entry, invalid credentials, MFA enrollment/QR, authenticator challenge, recovery code, recovery-code handoff, expired challenge, sign-out and locked account. Recover invalid MFA to password entry without stale credentials. Form actions must remain unobstructed with mobile software keyboards and 200% zoom.

## 4. Post-login identity and navigation

- Resolve /api/v1/auth/me first. Join feature flags with visibility status; use the same data source for header, drawer, chooser, command palette, footer, secondary actions and direct-route guard. The server must independently enforce access.
- **KITE assigned:** provide Trading (Overview, Positions, Orders, Holdings), Research (Options Intelligence, PCR, Astrology, Backtest, Markets), System (Data, Pull requests, To-do, Releases, Settings, Help), and separately granted Echo/Space.
- **No KITE assigned:** omit Trading and Research modules, trading search suggestions, trading status strips and all financial graphics. Echo and Space are displayed only when their own grants permit them.
- Administrators retain the ability to manage feature grants within Administration; this is not permission to view or operate a personal broker account.
- Header: one logo/current workspace control, compact breadcrumb or active title, contextual search, avatar/profile menu. Hide zero-value buttons.
- Desktop: optional collapsible left rail with clear headings and persistent workspace selection. Mobile: terminal-like header trigger opens an accessible sheet/drawer; only one active navigation layer. Show current workspace with a distinct selected state.
- Drawer: grouped headings, section expansion/collapse, persistent subsection choice where appropriate, no multi-screen action explosion. Escape, backdrop and Android Back dismiss the correct layer. Nested overlays must return focus.
- Keyboard: Ctrl/Cmd+K command palette only from authorized destinations; no unauthorized search result/empty-category leakage.
- Preferences: selection of overview versus choose-workspace modal, light/dark and future LightV2, density, appearance and reduced motion.

## 5. Page-by-page migration matrix

| Surface | Required redesign | Special acceptance |
| --- | --- | --- |
| Public login and MFA | Editorial two-column, restrained card, typed hierarchy, recovery clarity | No financial content pre-auth; QR never exposed to telemetry |
| Workspace chooser | Media-first cards or trading + media cards, current selection highlighted | Hidden/denied KITE never shown |
| Home / hub | Welcome, recent workspaces and meaningful next action; content-aware empty state | No fabrications of live data |
| Trading overview | Account data summary, market view and action hierarchy, not a wall of controls | Real data timestamps; explicit SHADOW status |
| Positions / Orders / Holdings | Responsive cards and tables, stable numeric hierarchy, independent drill-down sheets | Prevent accidental order controls; retain emergency safety gates |
| Signals / Research / Options Intelligence / PCR | Persistent context for instrument, times, confidence and provenance | Strong data freshness, source and non-live labels |
| Markets / Data / Backtest / Astrology | Workspace-level tabs, ergonomic filters and results | Preserve traces, assumptions and replay provenance |
| KITE connect/settings | Step-by-step credential access, broker status, configuration | Authorization and TOTP unchanged |
| To-do / Pull requests / Release notes | Compact board, PR selector, stages, evidence state, scrollable details | No 100vw overflow, freeze or accidental state mutation |
| Echo Radio | Artwork, library, now-playing, queue, station/source navigation | Stable audio on drawer open/close and profile changes |
| Space TV | Guide, channels, search, remote-friendly cards, cinema mode | Fullscreen on iPhone Safari, safe areas and exit/back tested |
| Account / Profile | Identity hero, security, sessions, appearance and preferences grouped by task | Explicit revocation and accessible modal close |
| Administration | Scannable user access, role/workspace grants, history and operational controls | No unauthorized financial/credential disclosure |
| GitHub workspace / Tools | PR staging, branch/commit verification and release evidence | Distinguish verified, stale and unverified states |
| About / Help / Footer | Functional information hierarchy, only actual support actions | No invented legal/privacy policies or unsupported links |

## 6. Overlay system contract

Shared z-index layers (documented, not arbitrary): base content, sticky header, popover, drawer, modal, critical confirmation, accessible notification. Portal a dialog to the top-level DOM only when needed. For all overlays: restore focus, prevent background interaction, scroll only the overlay body, respect safe-area insets, cap height to viewport, avoid nested fixed elements with transform/overflow clipping.

Mobile menu: bottom sheet or side drawer by task; never let it enlarge or zoom the document. Use visualViewport or CSS dynamic viewport units where appropriate, and do not override pinch zoom. For anchored desktop menus, use collision-aware position and close on outside interaction/route change.

## 7. Footer architecture

Public: About, Help/access and copyright; legal links only once real approved content exists.
Authenticated hub/overview: Explore (only granted workspaces), Your account (profile, security, switch workspace), Information (About, Help), version/release indicator if verified.
Full-screen KITE / Echo / Space: no tall scrolling footer; use a compact overflow/about entry so the player and trading canvas retain full usable height.

Never add dead links or send users to the wrong service; all footer links require functional destinations, correct history/back and direct-refresh routing.

## 8. Test matrix and promotion gate

Minimum viewports: 320x568, 360x800, 390x844, 430x932, 768x1024, 1024x768, 1440x900. Android Chrome, iPhone Safari, desktop Chromium, keyboard, high-contrast/reduced-motion, 200% zoom. Test open drawer while content scrolls; phone keyboard; back/forward; nested dialog; logged-out deep links; reconnect; permissions revocation mid-session.

Automated: TypeScript build, Vitest accessibility/permission tests, Playwright login and workspace journeys, axe (serious/critical zero), scrollHeight/scrollWidth checks, responsive screenshot comparisons. Backend 401/403 on all forbidden protected routes; public visuals cannot act as authorization.

Release: verify exact commit and changelog, mobile and media regressions, Cloudflare routes, service health, rollback, backups and required independent approvals before any merge or deployment. Keep trade execution safety gates active.

## 9. Implementation sequencing

- **Foundation in draft PR #720:** new login/public frame, footer, About/Help pages, shared CSS, initial entitlement filters, test updates. Review and build not complete.
- **Next:** consolidate design tokens and remove conflicting high-specificity global CSS; migrate public and profile overlays; validate Android/iPhone.
- **Then:** KITE data-heavy modules, trading-safe form controls and analytic table readability. Do not mix this with broker execution changes.
- **Then:** Echo/Space layout and player overlays with mobile Safari fullscreen acceptance.
- **Then:** administration, GitHub PR/release tools, all deep settings, final WCAG and responsive audit.

This specification is an acceptance contract, not evidence that every surface has already shipped.


## 10. Phase 3 implementation and verification ledger — 18 November 2026

**PR:** #720; code-review source SHA `34cab8d1d75a6b1c86d8cdbf2e5aadfd8e5504f8`.

| Workstream | Source status | Execution/acceptance status |
| --- | --- | --- |
| Public login and MFA | Responsive editorial frame, typography, focus and information routes implemented | Real frontend build, enrollment, credential errors and phone acceptance not run |
| KITE overview, research, positions and settings | Shared page title, card, form/focus and responsive layout styling; KITE-specific presentation now grant/visibility gated | Actual data-heavy pages, order lifecycle and mobile usability unverified; broker code untouched |
| Echo and Space | Original studio header styling and mobile/landscape sizing without modifying the protected media iframe | iPhone fullscreen, Android audio continuation, TV guide and swipe/back interactions unverified |
| Administration | Directory heading, section navigation, summary cards and responsive layout refinements | Real user/grant mutation and mobile panel acceptance unverified |
| GitHub and PR report | One scroll owner preserved; responsive evidence cards; validated PR deep-link selection synchronized with stage/Release Control | PR selection code/tests authored; live server report and responsive test not run |
| Permissions | Unassigned KITE route cannot select KITE-only appearance, document title, persisted workspace or protected modules; tests authored | Backend denial must still be tested against fresh real session evidence |
| Responsive + accessibility | Added mobile WebKit/Chromium fixture tests and 320–1440px public-route tests; reduced-motion styling | Playwright, axe, physical Safari and Android tests not run |

### Source-gate evidence

GitHub Actions on the code-review SHA showed 17 failing check conclusions, including Frontend Type Check, Frontend Tests (Vitest), Work record and mobile-checks. The four inspected jobs had **zero recorded steps**, each completing within seconds; no executed application-test result was available. Travis pull-request check remained queued. This does not prove that UI tests failed, but it also does **not** satisfy required checks. Local executable checkout remained inaccessible because the connected computer's credit wallet was exhausted.

### Minimum required verification commands

```bash
# Run in an isolated worktree: do NOT switch the live Sterling checkout.
set -Eeuo pipefail
cd "$HOME/Sterling"
free_kib=$(df -Pk "$HOME" | awk 'NR==2{print $4}')
if [ "${free_kib:-0}" -lt 8388608 ]; then
  echo 'BLOCKED: reserve at least 8 GiB before installing frontend dependencies'
  exit 2
fi
git fetch --no-tags origin \
  refs/heads/design/sterling-experience-v3-20261118:refs/remotes/origin/design/sterling-experience-v3-20261118
if [ -e "$HOME/Sterling-v3-review" ]; then
  echo 'BLOCKED: review worktree path already exists; inspect rather than overwrite'
  exit 2
fi
git worktree add --detach "$HOME/Sterling-v3-review" origin/design/sterling-experience-v3-20261118
cd "$HOME/Sterling-v3-review/frontend"
git rev-parse HEAD
npm ci
npm run build
npm test -- --run
npx playwright test e2e/sterling-v3-login-acceptance.spec.ts e2e/sterling-v3-mobile-acceptance.spec.ts e2e/mobile-overlays-pr-report.spec.ts --project=chromium --project=webkit
```

Use the installed Playwright browsers and exact tested commit in the evidence record; never infer pass from test source. The 8 GiB guard is a precautionary operating threshold, not a measured dependency requirement. This workflow leaves the published/live worktree and running services unchanged. Repeat with production-like routing and an independently authorized test environment, record device screenshots and video, validate no horizontal overflow, confirm all active overlays close and restore focus, and verify KITE API 401/403 behavior. Full native iPhone Safari and Android acceptance must supplement emulation. Preserve release protections, SHADOW/SAFE_MODE/HALT and independent security approval.
