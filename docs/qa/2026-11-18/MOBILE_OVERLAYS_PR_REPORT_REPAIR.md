# Mobile overlays and Pull Request Report — repair review

Date: 2026-11-18
Branch: `fix/mobile-overlays-pr-trace-20261118`
Scope: presentation, navigation and read-only release evidence. No broker order logic, order state, safety gates, GitHub merge authority, or deployment scripts changed.

## Observations and root causes

1. **Account dialog clipping.** The profile panel and its theme selection widgets inherit desktop sizes and multiple nested widths. On narrow phones, content can extend beyond the dialog even though the outer overlay fits the viewport. The body-level portal also needs an explicit scroll owner. Solution: constrain panel, tabs and nested appearance grids to the visual viewport; reset profile-panel scroll on tab changes.
2. **Workspace location not apparent.** `WorkspaceChooser` already emitted `is-current`, but no matching selected-state styling was present. Solution: carry the route to dialog and full chooser; apply a pale orange Home-style background, border and text label `Current workspace`. Never label a workspace as current merely because it was visited historically.
3. **PR view unscrollable / nested scroll traps.** The Stellar stage already scrolls, while `.sterling-release-center` also declares `height:100%; overflow-y:auto`. A tall GitHub page may be trapped in nested scrolling and clip later content. Solution: let the stage own vertical scrolling in Stellar; let the document own it in classic layout; preserve horizontal scrolling for wide diagrams and tables.
4. **Inconsistent PR context.** Report, diagram and release-control sections previously maintained independent selection states. Solution: one primary PR picker controls the diagram and release evidence. Standalone viewers retain a picker where they are mounted without a parent.
5. **Configuration above the release journey.** The full shared GitHub App setup took priority over the delivery visualization. Solution: place it after the stage trace. If the backend observer is unavailable, render seven neutral, explicitly unverified stage placeholders and expose authorized connection setup where permitted.

## UX contract

- On a mobile viewport, Settings remains horizontally contained. Its panel scrolls vertically and its Profile, Appearance, Security and Sessions tabs switch without preserving stale offsets. Nested Appearance choices fit in one column.
- Workspace selector shows the currently open granted destination in pale orange and with accessible current-state semantics. GitHub and Administration follow the same rule; available versus unauthorized workspace controls are unchanged.
- GitHub / Pull Request Report exposes one prominent PR dropdown (main, open PRs and recent merged PRs). A numeric manual lookup remains in advanced release evidence. The same target drives source, PR lifecycle, CI, merge, build, compatibility and publication stages.
- GitHub evidence is always read-only by default; missing or stale data is marked unknown. Merge permissions and independent reviews are not inferred from the UI. A PR merge does not prove deployment.
- SHADOW/SAFE_MODE and fail-closed broker protections are unaffected.

## Regression coverage added

- `frontend/e2e/mobile-overlays-pr-report.spec.ts`: viewport containment, account tab content and scroll reset, workspace selected-state, seven PR stages, shared selection, classic and Stellar scroll behavior.
- `frontend/src/components/kite/__tests__/PullRequestReportPane.test.tsx`: synchronized PR selection without duplicate dropdowns; direct PR-number inspection.

## Verification evidence and release gate

Source changes and test definitions are committed to the branch. **Tests have not been executed** in this session: the connected development machine is unavailable because the Box credit balance is empty, and the private GitHub repository cannot be cloned into the local runtime. Do not mark frontend build, TypeScript, Vitest, Playwright, iPhone Safari, Android or production smoke tests as passing.

Before merge:
1. `cd frontend && npm ci && npm run build`
2. `cd frontend && npx vitest run src/components/kite/__tests__/PullRequestReportPane.test.tsx src/components/kite/__tests__/DeliveryFlowView.test.tsx`
3. `cd frontend && npx playwright test e2e/mobile-overlays-pr-report.spec.ts` with browser binaries and test server configured
4. Manually inspect narrow portrait, short landscape, software keyboard, safe-area insets and 200% text scaling. Test every account tab and chooser in light and dark modes.
5. Inspect source+backend compatibility, independent approval requirements, approved merge workflow and exact-commit release checks.

Do not bypass required checks, merge draft work, or publish to `www.sterlinghq.me` without independent release evidence. Production state is **unchanged**.
