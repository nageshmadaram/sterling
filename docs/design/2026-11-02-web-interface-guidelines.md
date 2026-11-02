# Sterling Web Interface Guidelines: opt-in app integration

Date: 2026-11-02
Branch: `feat/web-interface-guidelines-20261102`
Review baseline: `a34defbd73bc` (the original four implementation commits)
Reference: https://github.com/vercel-labs/web-interface-guidelines

## Enable or disable

**Enhanced interface** is off by default. Enable it in **Config → Experience →
Themes & appearance**, or in the **account menu** in any workspace. Turning it
off restores the existing interface behavior immediately; a page reload is not
required. The control remains available in both modes. Switching modes does
not remount the trading workspace or discard its in-progress state.

The boolean `interfaceGuidelines` is stored in the existing
`sterling_appearance_v1` preference package. It follows the existing per-user
preference sync, export/import and restore-defaults paths. Old packages without
the property default to false. Non-boolean imported values are rejected.
Changing Light, Dark, Europe or another theme preserves the setting. It never
changes feature grants, broker configuration or execution authorization.

## What the enabled mode owns

- A skip link that targets the active main content, bypassing headers and
  ignoring retained hidden/inert media workspaces. KITE exposes a main landmark.
- Visible keyboard focus across the app and portal dialogs; 16px mobile text
  inputs, coarse-pointer outer targets, safe-area placement, numeric comparisons,
  heading anchors and contained dialog overscroll.
- Browser theme color resolved from the rendered background, including aliased
  theme colors; route titles and login/session-expiry titles.
- Login autofill names, labelled error recovery, first-error focus, busy state,
  and no automatic mobile keyboard opening. Legacy submission and autofocus
  behavior remain in the disabled mode.
- Real workspace destination links, native chart/Unpin sibling buttons, and
  arrow/Home/End keyboard navigation between mobile workspace tabs. Replay
  stays outside the tablist. Disabled mode retains the legacy controls.
- Correct modal semantics for confirmations and readable navigation/status
  foregrounds using theme tokens. Orange underlines and buy/sell colors retain
  their identities. Native selects follow the active theme.
- Explicit transition properties that exclude animated layout dimensions. The
  app's existing reduced-motion behavior remains available in both modes.

All added guideline CSS is scoped to
`:root[data-interface-guidelines="enabled"]`; importing the stylesheet does not
activate it. The shared setting gates component changes, titles and browser
chrome as well. This is an interface-quality option, not a replacement theme.

## Automated validation

Run from `frontend/`:

```sh
npm ci
npm run ui:guidelines:test
npm run ui:guidelines
npm test -- --run --maxWorkers=2
npm run build
npx playwright install --with-deps chromium
npx playwright test -c playwright.guidelines.config.ts
```

For a machine with system Chromium, set
`PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium` on the last command.

The dedicated browser configuration renders the **real React app**, intercepts
all API/WebSocket traffic, and needs no backend or broker credentials. It covers
login, launcher, KITE, Administration, Space and Echo at desktop and mobile
sizes in Light, Dark, Europe and Graphite. It runs axe WCAG A/AA checks against
rendered content, checks skip focus, metadata and input sizing, and exercises
login errors, dialog keyboard focus, mobile tab arrows, narrow-screen/reduced
motion, and toggling/saving/reloading both setting states. The desktop instance
of the mobile-only tab test is intentionally skipped.

The source audit uses the TypeScript JSX parser for element inventory so comments
and arrow expressions cannot masquerade as image/control findings. It compares
per-file rule counts against the merge base, includes working files, rejects
critical zoom/paste regressions, and fails closed if Git comparison is
unavailable. It reports **raw legacy source inventory**, not proof that every
inventory item is an accessibility defect: event delegates, backdrop click
handlers, disabled-mode behavior, and runtime CSS overrides require context.

Evidence is written to `frontend/test-results/` (audit JSON, axe attachments,
failure screenshots/traces) and `frontend/playwright-report/guidelines/`. CI runs
the audit-rule tests, source gate, focused component tests, production build and
browser matrix, then uploads the evidence even when a check fails.

## Verification limits

TV and Radio iframe documents are fixtures in this matrix: the actual media
players, streaming providers, captions and transcripts need separate review.
Empty-account KITE fixtures do not certify real order execution. Safari,
physical devices, assistive-technology traversal, all populated trading tables,
and 200/400% zoom remain outside this Chromium evidence.

The repository-wide frontend run has unrelated failures in
`EgressAddressRow.test.tsx`, `tvIntegrationSecurity.test.ts` and
`mediaExports.test.ts`. The same six failed cases reproduce on the unchanged
review baseline with its normal generated media assets. They are not suppressed
by this workflow. Full-suite and focused outcomes must be reported separately.

GitHub PR/API access is denied from this environment. Git read access works;
that does not establish Actions billing status. Do not describe the earlier
workflow failures as a confirmed billing issue. This branch is for review;
merge, publication, deployment and live-trading certification are separate.

## Recorded local results

- Combined Chromium browser matrix: **67 passed, 1 intentionally skipped** (desktop
  instance of the mobile-only tab navigation test). Axe checks report no
  violations on the tested enabled routes and four appearance settings.
- Toggle/persistence, appearance, login, startup, routing and ticker component
  checks: **237 passed** across 17 selected suites, including the dimensional drawing tool.
- Production build / TypeScript check: passed.
- Source audit-rule tests: 5 passed. Incremental source audit: passed; raw legacy
  findings remain listed for contextual review in the JSON report.
- Guidelines repository-wide frontend run: **2,769 passed, 6 failed** across 319 suites;
  failures match the unchanged baseline. The new state-preservation regression
  was additionally verified in its 30-test component suite.
- Matching baseline comparison: the same six failures reproduced in the three
  unrelated suites listed above. No claim of a green repository-wide suite.

These are local results, not a claim that GitHub Actions ran, that the PR was
merged, or that a production instance received the change.
