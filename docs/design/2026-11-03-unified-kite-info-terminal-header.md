# Unified KITE information, Terminal controls and header parity

Date: 3 November 2026. Scope: presentation/frontend only.

## Layout decisions

- The permanent *Today · n/4 API responses · unavailable · history ready* bar is no
  longer rendered above the workspace. The underlying today-first read barrier
  remains unchanged and is still shared across all four strategy fetches.
- The oversized per-strategy "Default Swing ..." disclosure row is replaced by
  an **Information** control in the Signals toolbar. All eight strategy guides
  and the detailed mode comparison use a single shared KITE modal.
- The PCR Desk's large historical/current status paragraph is replaced by a
  small **Historical / Unavailable / Checking** badge as appropriate. This badge
  and the PCR info icon open the same KITE modal, not another overlapping popup.
  Historical timestamps and source distinctions remain present in the data
  tables. A stale snapshot must never look like a live PCR observation.
- The modal has **Today & history / Strategies / PCR freshness** tabs. It is
  keyboard-dismissable, supports mobile back behavior, and never triggers an
  order or changes a configuration value. When a data source is missing, its
  state reads *unavailable*, *not loaded*, or *unknown*, never falsely current.
- The Signals Information icon shows a small warning dot when any current-day
  strategy fetch failed. Other controls are unchanged.

## Terminal

- The System/App/Backend/Network/All source and severity selectors now use
  the same visual control family as SuperTrend EXIT: bordered chip, chevron,
  portalled listbox, explicit selected choice, outside-click and mobile-back
  dismissal.
- System, All levels, Capture, Export, Clear and Older stay on **one row**.
  Narrow panes horizontally scroll rather than wrap into a second row.
- Filtering, diagnostic capture, export redaction, and client-only Clear
  semantics remain unchanged. Backend logs still require administrator access.

## Header parity

- KITE's internal header changed from **44px** to the **56px** shared
  Echo/Space header height, with a 16px desktop inset and matching 26px logo,
  14px wordmark and 12px wordmark spacing. Mobile 12px gutters remain intact.
- No change to KITE account, workspace switching, TV/Radio navigation, theme,
  permissions or trading controls.

## Acceptance and operational constraints

Focused tests include Terminal filter selection/capture, PCR stale-source
badges, shared modal contents, mobile KITE workspace mocks and 56px header
regression. Check both light/dark, widths 390/768/901/1440 and real mobile
navigation before marking visual parity certified.

Commands:
```bash
cd frontend
npx vitest run src/components/kite/__tests__/EngineTerminal.footer.test.tsx \
 src/components/kite/__tests__/WorkspaceInformationWindow.test.tsx \
 src/components/kite/__tests__/KiteLayout.workspace.test.tsx \
 src/components/kite/__tests__/KiteLayout.footerPnl.test.tsx \
 src/components/kite/PcrDataStatus.test.tsx \
 src/pages/__tests__/SimpleTerminal.tv.test.tsx
npm run build
```

Passing CI is not inferred from a GitHub merge. The machine hosting the trading
backend must not be restarted as part of a UI-only release without independent
broker-flat and kill-switch gates. Cloudflare publication must be checked
against the exact served frontend SHA, independent of `main`.
