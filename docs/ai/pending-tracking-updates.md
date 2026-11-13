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
