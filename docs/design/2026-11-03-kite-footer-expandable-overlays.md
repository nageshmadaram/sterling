# KITE footer information and resizable overlays — 2026-11-03

## Scope
A focused presentation-only update to the KITE workspace. No backend,
broker routing, login implementation, risk controls or financial computation
changes.

## Interaction contract

- Remove the newly added PCR **Historical / Checking / Unavailable** header
  button. Remove the duplicate PCR header information icon as well. The footer
  **i** icon opens the shared **Data and strategy information** window;
  **PCR freshness** contains the same provenance, market-closed and stale
  explanation as before.
- The PCR pane continues to publish its source and session status. When PCR
  is not mounted, opening **PCR freshness** performs one read-only PCR
  request on demand, then reports historical/current-session/unknown status
  without presenting an unverified value as live. Historical timestamps in
  PCR data rows are unchanged.
- **Data/strategy information**, **Notifications**, and **Zerodha Kite Status**
  use matching Wind Down-style modal sheets. The grip supports direct pointer
  dragging, double-click expansion and keyboard Up/Down/Home/End, initially
  72dvh and adjustable from 40 to 95dvh. On mobile the sheet is bottom
  anchored with rounded upper corners; on desktop it is centered.
- Header and close remain accessible while content scrolls independently
  on the vertical axis; the mode comparison table scrolls horizontally within
  its own boundary.
- Choosing Strategies displays a responsive grid of eight non-overlapping
  choices. Selected strategy mode conditions and explanatory text render in
  normal document flow, including in narrow/mobile KITE experience modes.
  No inline 260px height limit is inherited in the modal.
- Notifications retain critical markers, delivered/undelivered status,
  acknowledgment controls and Channels navigation; merely opening/closing
  or resizing never acknowledges an alert.
- Kite Status retains active token visibility controls, login, verification,
  refresh, account switching and logout semantics. Resizing does not
  initiate broker authentication or any trading action.

## Regression tests

```bash
cd frontend
npx vitest run \
  src/components/kite/PcrDataStatus.test.tsx \
  src/components/kite/__tests__/WorkspaceInformationWindow.test.tsx \
  src/components/kite/__tests__/KiteExpandableSheet.test.tsx \
  src/components/kite/__tests__/NotificationCentre.test.tsx \
  src/components/kite/__tests__/KiteSessionGuardCard.test.tsx
npm run build
npx playwright test -c playwright.guidelines.config.ts kite-footer-sheets.spec.ts
```

The mobile browser check asserts: footer **i** access, 72→95dvh expansion,
non-overlapping strategy choices, a scrollable mode table, and matching
Notification/Kite status modal layouts. CI runs and real-device visuals are
not claimed passed until executed successfully.

## Publication boundary

This source branch does not change the running laptop-hosted backend.
After review, merge can update `origin/main`, but localhost/Cloudflare/mobile
publication must be independently verified using the served release SHA.
The publisher previously reported a failed frontend build, so an available
Cloudflare URL is not proof that this commit is served.
