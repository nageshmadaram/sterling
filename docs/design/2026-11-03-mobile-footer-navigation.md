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


## Fluid shortcut spacing and two-slot Live P&L (3 Nov follow-up)

- The mobile shortcut strip is an independent flex region. Home, Signals,
  Watchlist, the persistent Status arrow and any additional visible shortcuts
  share the available horizontal width automatically when they fit.
- At **more than five navigation shortcuts**, the shortcut region scrolls
  horizontally using touch momentum. It can also overflow on very narrow
  screens to preserve at least 48 CSS px per control instead of compressing
  touch targets. The Status arrow remains in the shortcut region.
- A separate **Live P&L** checkbox in the same Footer → Bottom bar settings
  controls a right-pinned broker readout, off by default for both new and
  migrated preferences. This is not a reorderable navigation icon.
- When enabled, the P&L dock occupies a fixed **two icon slots**:
  `2 × 76px = 152 CSS px`, including its internal left separation. The
  remaining width is used by the shortcut strip. When that strip scrolls,
  the P&L readout remains pinned to the far right.
- The compact readout reuses `KiteFooterPnl`'s broker position data and
  available live quote adjustments, not a second accounting implementation.
  It displays gross position P&L before charges and opens Positions on tap.
  An unverified/empty position response displays an em dash, **not ₹0**.
  The desktop footer P&L remains unchanged.
- Reset removes the optional P&L and restores default Home, Signals,
  Watchlist. Other workspace/desktop navigation options are unaffected.

### Verification

```bash
cd frontend
npx vitest run src/components/kite/__tests__/KiteFooterPnl.test.tsx \
  src/components/kite/__tests__/MobileBottomBarPreferences.test.ts \
  src/components/kite/__tests__/KiteLayout.workspace.test.tsx
npm run build
npx playwright test -c playwright.guidelines.config.ts mobile-footer-nav.spec.ts
```

The browser acceptance checks actual equal-width shortcut allocation (without
P&L), a 152px pinned P&L, at least 48px usable shortcut widths with P&L
enabled, and a fixed P&L position after shortcut scrolling. Tests and
Cloudflare publication are not certified until executed and verified against
the selected release SHA. No broker execution or risk controls are changed.
