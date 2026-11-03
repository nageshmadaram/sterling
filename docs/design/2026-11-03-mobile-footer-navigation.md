# Mobile footer and configurable bottom navigation — 3 Nov 2026

## User-visible contract

On KITE mobile (viewport at or below 900 CSS px), the bottom bar initially
contains **Home, Signals, Watchlist**, followed by a compact **Status** arrow.
**Terminal and Replay are hidden by default** in the shortcut bar, but their
existing functionality remains available through the application.

The Status arrow remains visible when the footer is collapsed, with an
accessible reason and a status dot:
- **Red:** confirmed disconnected broker, active safe mode/kill switch,
  recovery requiring attention, critical alert, or unacknowledged order error
- **Amber:** missing/uncertain status, unacknowledged warning, disabled or
  unverified entries, stale exposure, or incomplete alert verification
- **Green:** every examined source reports healthy status; **not permission to trade**

Opening the footer reveals existing session/notification/replay/status controls
and a **Bottom bar** settings section. The settings offer checkboxes, up/down
ordering and Reset. Only the bottom bar's shortcuts are affected; the desktop
activity rail and workspace arrangement are not changed. At least one shortcut
is always retained. Preferences use the existing user experience options store
and are normalized on hydration to tolerate older or malformed settings.

The arrow follows Terminal when Terminal is selected; otherwise it follows the
last visible shortcut. The arrow itself cannot be hidden. Selecting more than
five shortcuts enables horizontal scrolling, with minimum per-item widths on
mobile. The footer is initially collapsed in mobile mode and remains normally
visible on desktop.

## Release and verification

The obsolete frontend build marker is removed from the KITE footer, not from
the Release Center. No trading engine, backend safety control, broker action,
order persistence, or execution code changes.

Static source review covers the status gates, state persistence, and responsive
layout. New focused tests cover store migration, defaults, toggle/reset,
reordering, and status severity; the mobile Playwright scenario checks scroll
geometry and mobile UI behavior. **These tests are not counted as passed
unless executed** by the CI runner or independently against the selected SHA.

Verify: `cd frontend && npx vitest run src/components/kite/__tests__/MobileFooterToggle.health.test.ts src/components/kite/__tests__/MobileBottomBarPreferences.test.ts src/components/kite/__tests__/KiteFooterStatus.test.tsx src/components/kite/__tests__/KiteLayout.workspace.test.tsx`;
`npm run build`; and
`npx playwright test -c playwright.guidelines.config.ts mobile-footer-nav.spec.ts`.

Frontend publication still requires a verified served SHA on localhost and
Cloudflare; merging alone cannot confirm that publication.
