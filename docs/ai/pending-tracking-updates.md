

## Chip clipping, sign-in theming and brand-orange contrast — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: close the remaining gaps found during the Meridian review.
- Scope: `SignalBoard.tsx` (instrument cell container), `LoginGate.tsx` (apply the saved theme before sign-in), Meridian token and stylesheet changes, tests and docs. No backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:chip-signin-brand-20261113",
  "status": "pending",
  "title": "Fix the ALGO BLOCKED chip clipping, theme the sign-in screens, and cover the brand orange in Higher contrast",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Close the gaps found while reviewing Meridian: a clipped status chip, sign-in screens ignoring the saved theme, and one remaining contrast finding.",
  "scope": "frontend/src/components/kite/board/SignalBoard.tsx, frontend/src/components/auth/LoginGate.tsx, frontend/src/styles/meridian.css, frontend/src/styles/meridianTheme.ts, their tests, DESIGN.md and the plan. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Chip: bound the instrument cell content to the cell and let its pills wrap, instead of shrinking the contract name.",
    "Sign-in: apply the saved appearance from LoginGate for every phase except ready, so WorkspaceRouter still owns the theme once the app is shown.",
    "Higher contrast: include the Kite brand orange used as text; keep a single literal for the deep orange so the literal ratchet stays at its budget.",
    "Verify with synthetic data and rendered screenshots, add tests that fail without each fix, and re-run the suites."
  ],
  "verification": [
    "Open KITE with the SuperTrend engine on and a row that automatic entry blocked, in a default-width Signals dock; expect the full contract name and the ALGO BLOCKED chip, the chip on a second line if it does not fit.",
    "Choose a non-default theme, sign out, and open the sign-in page; expect that theme, not the default Light or Dark.",
    "Turn on Meridian Higher contrast and open PCR; expect the selected tab in a deeper orange, readable."
  ],
  "validation": [
    "Chip: measured with a blocked row in a 186 px instrument cell; before, the chip showed as AL; after, the name is unclipped and the 78 px chip is inside the cell. A first version that shrank the name hid the strike and was replaced by the wrapping version.",
    "Sign-in: data-appearance was unset on the sign-in page for every preset before; after, all eight themes apply at 390 and 1440 px with no contrast findings and no horizontal overflow. Four tests added; three fail without the fix.",
    "Higher contrast: all five KITE tabs audit with zero findings in Meridian and Meridian Dark; PCR went from one finding to none.",
    "Unit 3,456 passed (392 files); tsc passed; ui:meridian 5 of 5; SDL literal counts equal to the budget. E2E results recorded in the pull request.",
    "Not verified: real broker data, real devices, and the production host."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```
