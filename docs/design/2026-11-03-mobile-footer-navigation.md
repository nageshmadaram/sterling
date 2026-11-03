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

Opening the footer reveals **only the compact, single-row**
session/notification/replay/status controls. It must never insert the full
shortcut editor between the app content and the Home/Signals/Watchlist row.

A dedicated **Bottom bar settings** gear button sits directly beside the
KITE session chip in that row. Clicking it opens a separate, accessible
Wind Down-style overlay with a resizable handle (40–95dvh), independently
scrolling body, Escape/mobile-Back dismissal and focus restoration. The
settings offer checkboxes, up/down ordering and Reset. The overlay must
close without changing the Status toggle's expanded state, and the Footer
must remain compact throughout selection and reordering.

Only the bottom bar's shortcuts are affected; the desktop activity rail and
workspace arrangement are not changed. At least one shortcut is always
retained. Preferences use the existing user experience options store and
are normalized on hydration to tolerate older or malformed settings.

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


## 3 Nov follow-up: split Status from preferences

Regression checks must confirm: Status click creates no settings dialog;
the expanded footer is one row and under 88px on a 393px simulated phone;
the gear sits immediately after KITE; the settings sheet scrolls; choosing
Terminal, ordering shortcuts and Reset still work; and closing the sheet
leaves the footer open until Status is clicked again. Switching Home ↔
Signals must not change footer height or reveal a preferences section.


## Live P&L in Bottom bar settings

The earlier Live P&L feature was unmerged in PR #453, so it did not appear
in the released settings. This change brings it into the *current* modal
opened from the gear directly beside KITE.

- **Live P&L** appears as a checkbox at the top of **Choose and order bottom
  bar icons**, above the re-orderable navigation shortcuts.
- It is **off by default**, including for legacy persisted preferences.
- On selection, a separate, pinned **two-icon-wide / 152 CSS px** readout
  appears at the far right of the mobile navigation row (not below Home).
- Shortcuts use all remaining horizontal space, with their own horizontal
  scrolling and usable minimum touch widths. Scrolling never moves P&L.
- The readout is driven by the existing broker positions plus live quote
  adjustments (`KiteFooterPnl`), labels the value **gross P&L before
  charges**, and opens Positions on tap.
- Incomplete/missing broker position values are shown as `—` rather than
  a fabricated ₹0, and Reset hides the readout.
- The desktop footer retains its existing behavior and accounting code.
  No broker order or risk control changes.

Verification requires focused unit tests (store migration, settings UI,
quote-based values and unknown states), Playwright mobile geometry tests,
and `npm run build`. Neither successful publication nor test execution
can be inferred solely from GitHub merge.
