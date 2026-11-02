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

The first checkpoint had six unrelated frontend failures. Integrating current
main (`f026b6e3a4cc`) brings in the corrected IP-status promise assertions and
regenerated standalone media exports. The integration also adjusts the new
workspace regression to query destination links in enabled mode, and waits for
Radio's hydration observer before snapshotting Delist availability. All original
visibility and Queue identity assertions remain enabled.

GitHub PR/API and the configured production gateway are denied by this cloud
environment's egress policy. Git transport works. This does not establish Actions
billing status. Merge/push evidence and the gateway's served release SHA must be
reported separately; a successful local build does not prove production rollout.

## Earlier local checkpoint

- Combined Chromium browser matrix: **67 passed, 1 intentionally skipped** (desktop
  instance of the mobile-only tab navigation test). Axe checks report no
  violations on the tested enabled routes and four appearance settings.
- Toggle/persistence, appearance, login, startup, routing and ticker component
  checks: **237 passed** across 17 selected suites, including the dimensional drawing tool.
- Production build / TypeScript check: passed.
- Source audit-rule tests: 5 passed. Incremental source audit: passed; raw legacy
  findings remain listed for contextual review in the JSON report.

The original checkpoint reported **2,769 passed, 6 failed** on the feature branch
and reproduced the same failures on its baseline. The release integration checks
below supersede that checkpoint; no failing cases have been disabled.

## Release integration checks

Integrated main `f026b6e3a4cc`, retaining Enhanced interface alongside Magic,
Magic Dark and Hallmark in the account menu, and retaining all theme styles.
The full frontend regression run passes **2,847 tests across 326 suites**;
the targeted workspace/media-runtime run passes **67 tests**. Production build
and TypeScript checks pass. All five audit-rule tests and the incremental source
audit pass with zero new regressions.

The new Magic Dark browser coverage exposed a native select inheriting pale text
inside the white drawing document. The viewer now explicitly owns its input,
select and option colors, independently of host theme rules. The regression
matrix exercises Magic Dark with Enhanced interface both enabled and disabled.
The expanded production Chromium matrix passes **75 tests with one intentional
skip**, covering desktop/mobile routes, toggling, exports, animation and theme
preference preservation. There are no disabled failures.

Production publication uses the existing main-following presentation supervisor
in [DEPLOYMENT.md](../../DEPLOYMENT.md). Its health response must identify the
final main commit before rollout can be called verified. The environment draft
contains the GitHub API and configured Cloudflare hosts needed for that check;
saving the draft alone does not activate network access.
