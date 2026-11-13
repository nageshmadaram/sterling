# Pending Sterling To-do updates

## Signals board header overlap — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: stop the SuperTrend board's parent row from drawing its timestamp over the
  status chip (Ready, Trend turned) in a narrow Signals dock.
- Scope: `SignalBoard.tsx` header style, one regression test, the Meridian redesign
  plan notes. No backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:signals-header-overlap-20261113",
  "status": "pending",
  "title": "Clip the Signals board header fields so they cannot cover the status chip",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Keep the Ready and Trend turned chips readable in a narrow Signals dock.",
  "scope": "frontend/src/components/kite/board/SignalBoard.tsx (one style), a grouping regression test and docs/design/meridian-redesign-plan.md. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Reproduce the overlap with synthetic engine data in the default three-pane layout.",
    "Add overflow hidden to the parent row's fields group; Tip renders through a portal so tooltips are not clipped.",
    "Add a regression test and re-run the board, component, theme-contrast and Stellar suites.",
    "Reconcile the live KITE To-do item when tracker access returns."
  ],
  "verification": [
    "Open KITE with the SuperTrend engine on and a grouped setup that has a Ready chip.",
    "Look at the setup header in the right Signals dock at its default width.",
    "Expect the chip fully readable and a long timestamp cut off at its right edge."
  ],
  "validation": [
    "Reproduced with synthetic engine data and confirmed fixed in a screenshot at 1440 px.",
    "Unit 2,691 passed in the targeted run (components, styles, appearance); tsc passed; ui:meridian 5 of 5.",
    "Theme-contrast e2e for Meridian, Magic and Stellar 60 of 60; Stellar architecture, navigation, account and dashboard e2e 43 of 43.",
    "Not reviewed: the Gamma Unwind, Snapback and EMA Trend boards (the fixture has no data for their endpoints). Not verified: real broker data and the live product."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Signals boards review and EMA operations panel — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: review the Gamma Unwind, Snapback and EMA Trend boards with data and fix what is wrong.
- Scope: EMA Trend paper-operations panel markup and a new stylesheet, Snapback board warning
  text colour, tests, and the Meridian redesign plan. No backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:signals-boards-20261113",
  "status": "pending",
  "title": "Review the remaining Signals boards and fix the EMA operations panel and Snapback notices",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Make the EMA Trend paper-operations panel look finished in every theme and make Snapback safety notices readable.",
  "scope": "EmaTrendOperations.tsx (class names and one wrapper, same text and roles), emaTrendOperations.css, SnapbackBoard.tsx (warning text colour), tests and docs/design/meridian-redesign-plan.md. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Render Gamma Unwind, EMA Trend and Snapback with synthetic data built from their own types and tests.",
    "Give the EMA operations panel a heading, tone-coloured warnings and styled buttons using tokens every theme defines.",
    "Use the warn ink for Snapback warning text instead of the 2:1 pale amber.",
    "Add tests, re-run the component, theme-contrast and Stellar suites, and reconcile the live KITE To-do item when tracker access returns."
  ],
  "verification": [
    "Open KITE, then the Signals dock, then the EMA Trend tab with at least one open EMA paper campaign.",
    "Expect a small-caps PAPER EXPOSURE heading, an amber supervision warning when supervision is not running, and bordered buttons; the Close all button asks for confirmation in red.",
    "Open the Snapback tab and expect BUY BY HAND ONLY and strategy gate notices in a dark gold in Light and a light gold in Dark, readable in both."
  ],
  "validation": [
    "Rendered all four Signals boards with synthetic data. Gamma Unwind needed no change.",
    "EMA panel and Snapback notice audited in Meridian, Meridian Dark, Light, Dark, Magic Dark and Stellar Dark: no findings from these changes (a first version failed 1.6:1 on Dark and was fixed).",
    "Unit 2,704 passed in the components, styles and appearance suites; tsc passed; ui:meridian 5 of 5; theme-contrast e2e 60 of 60; Stellar architecture, navigation, account and dashboard e2e 43 of 43; SDL literal counts at or below main.",
    "Not verified: real broker data, the live product, and plain amber text in other files (OrderWindow, GammaMoveBoard, StatCard) in states the fixtures do not reach."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Warning text colour in GammaMoveBoard — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: make Gamma Unwind warning text readable by using the theme's warn ink instead of pale amber.
- Scope: `GammaMoveBoard.tsx` (nine text colours), a shared `warnInk.ts` also used by Snapback, one test and the plan notes. No backend, trading, execution or broker change. OrderWindow was reviewed and needs no change.

```sterling-work-record
{
  "id": "pending:gamma-warn-ink-20261113",
  "status": "pending",
  "title": "Use the warn ink for Gamma Unwind warning text",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Make the Gamma Unwind scan issue, loss streak, risk notes and banners readable on every theme.",
  "scope": "GammaMoveBoard.tsx text colours, board/warnInk.ts shared by Snapback, GammaMoveBoard.test.tsx and docs/design/meridian-redesign-plan.md. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Check each amber use in OrderWindow and GammaMoveBoard for what sits behind it.",
    "Replace the nine plain-text uses in GammaMoveBoard with the shared warn ink; leave fills, tints and accents alone.",
    "Add a regression test, audit contrast before and after with synthetic data, and re-run the suites.",
    "Reconcile the live KITE To-do item when tracker access returns."
  ],
  "verification": [
    "Open KITE, the Signals dock and the Gamma Unwind tab while the scan reports an issue or the loss streak is above zero.",
    "Expect the notice in dark gold on Light and light gold on Dark, readable on both."
  ],
  "validation": [
    "OrderWindow: all five amber uses are a fill, tints with warn-ink text already, or a checkbox accent, so no change.",
    "Audited Gamma with a scan issue, a loss streak and a coverage note: before, the scan notice was 2.03:1; after, no amber-related findings in Meridian or Meridian Dark.",
    "Unit 2,725 passed in the components, styles and appearance suites; tsc passed; ui:meridian 5 of 5; theme-contrast e2e 60 of 60; SDL literal counts equal to main.",
    "Not verified: real broker data and the remaining plain-amber text in StatCard, EntryDecision, supertrendAdapter, BoardDetailPane, OIView, EngineTerminal, SignalImpactCalculator, SterlingKiteEnginePane and EngineToolbar."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Remaining amber text on the Signals boards — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: use the readable warn ink wherever plain amber was used as text, and nowhere else.
- Scope: ten frontend components, a small `inkOf()` helper in `board/warnInk.ts`, tests and the plan notes. No backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:amber-text-remaining-20261113",
  "status": "pending",
  "title": "Use the warn ink for the remaining amber warning text",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Make every remaining amber warning label, chip and banner readable, without touching fills, dots, borders or tints.",
  "scope": "EngineTerminal, OIView, SignalImpactCalculator, SterlingKiteEnginePane, BoardDetailPane, EntryDecision, SignalBoard, StatCard, supertrendAdapter, warnInk.ts, two tests and docs/design/meridian-redesign-plan.md. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Read each remaining amber use in context and decide: fill, dot or border stays; text on the page or on its own tint changes.",
    "Add inkOf() that swaps only the plain amber and apply it to text colours only.",
    "Audit contrast before and after with synthetic data, add tests, and re-run the suites.",
    "Reconcile the live KITE To-do item when tracker access returns."
  ],
  "verification": [
    "Open KITE, the Signals dock and the SuperTrend tab with a replay feed and a row that automatic entry blocked.",
    "Expect the MARKET REPLAY banner and the ALGO BLOCKED chip in dark gold on Light and light gold on Dark, readable on both, with their amber tint and border unchanged."
  ],
  "validation": [
    "Before: the MARKET REPLAY banner and the ALGO BLOCKED chip measured 2.03:1 with synthetic data. After: no amber-related findings in Meridian or Meridian Dark.",
    "Unit 2,730 passed in the components, styles and appearance suites; tsc passed; ui:meridian 5 of 5; theme-contrast e2e 60 of 60; Stellar suites 43 of 43; SDL literal counts equal to main.",
    "Found, not fixed: the ALGO BLOCKED chip is clipped to AL in a default-width dock (a layout limit of PR #656's feature). Not verified: real broker data, and states not reachable with the fixtures (OI sample chip, terminal WARN lines, risk-reward colour)."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Session-policy query logged "No queryFn" in a loop — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: stop the Engine Terminal's passive read of the shared session-policy query from flooding the console and holding up page startup.
- Scope: `EngineTerminal.tsx` (one `queryFn`, one import) and one regression test. No backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:session-policy-queryfn-20261113",
  "status": "pending",
  "title": "Give the Engine Terminal's session-policy subscription a queryFn",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Stop the repeating console error and the stalled startup caused by a query subscription with no queryFn.",
  "scope": "frontend/src/components/kite/EngineTerminal.tsx and a new EngineTerminal.sessionPolicy.test.tsx. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Find why the interface-guidelines e2e never reached startup ready: a 6.8 MB console log of one repeated error.",
    "Give the passive subscription the same queryFn as the key's owner while keeping enabled false, so it still never starts a request.",
    "Add a regression test that fails without the fix, scan the code base for other query subscriptions with no queryFn, and re-run the suites.",
    "Reconcile the live KITE To-do item when tracker access returns."
  ],
  "verification": [
    "Open KITE in a browser with the developer console open and leave it for a minute.",
    "Expect no repeating No queryFn was passed errors for sterling-session-policy, and the page to finish loading as before."
  ],
  "validation": [
    "Before: a probe page produced a 6.8 MB console log of one repeated error and never set data-startup to ready. After: 14 KB, no such error, startup ready.",
    "Interface-guidelines e2e (all four specs): 237 passed, 3 failed. The 3 are unrelated geometry assertions (mobile footer P&L dock right edge 4 px off; legacy mobile login font exactly 16 px) and were left alone; the earlier 16 failures in the Meridian-filtered run are resolved.",
    "Regression test fails without the fix (two No queryFn errors) and passes with it; no other useQuery without a queryFn found in src.",
    "Unit 3,450 passed across the full suite (391 files); tsc passed; ui:meridian 5 of 5; theme-contrast e2e 60 of 60.",
    "Not verified: real broker data, and whether production shows the same loop (it was reproduced on the dev server)."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Three e2e geometry checks — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: make the last three failing interface-guidelines e2e checks assert what the app actually, deliberately does.
- Scope: two Playwright specs only (`mobile-footer-nav.spec.ts`, `web-interface-guidelines.spec.ts`). No application code, backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:e2e-geometry-checks-20261113",
  "status": "pending",
  "title": "Correct two stale geometry assertions in the interface-guidelines e2e specs",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Bring the interface-guidelines e2e suite to green without weakening what it protects.",
  "scope": "frontend/e2e/mobile-footer-nav.spec.ts (one assertion) and frontend/e2e/web-interface-guidelines.spec.ts (one assertion). No application code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Measure the mobile footer: the bar has 4 px padding on both sides and the Live P&L dock is exactly 152 px wide at the bar's content edge.",
    "Compare the dock with the bar's content-box right edge instead of its outer edge.",
    "Confirm the sign-in field is 16 px by design in product.css (the switch defaults to off), and pin 16 instead of asserting under 16.",
    "Run the whole interface-guidelines suite and reconcile the live KITE To-do item when tracker access returns."
  ],
  "verification": [
    "Run npx playwright test -c playwright.guidelines.config.ts from the frontend folder.",
    "Expect all 240 tests to pass."
  ],
  "validation": [
    "Footer geometry probe on a 393 px viewport: bar 0 to 393 with 4 px padding each side, dock 237 to 389 and 152 px wide, so the dock sits exactly at the content edge.",
    "Login field: base rule 14 px in workspace.css, product.css sets 16 px with a 48 px height, Enhanced interface defaults to off; the guidelines rule max(16px, 1em) cannot make it larger.",
    "Interface-guidelines e2e, all four specs: 240 passed, 0 failed (previously 237 passed and 3 failed).",
    "Judgement call, disclosed: both are changes to test expectations, not to the app. If the intent is a dock flush to the screen edge, or a legacy login field under 16 px, the app should change instead."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```
