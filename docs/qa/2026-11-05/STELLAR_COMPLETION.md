# Stellar completion: original Sterling interface and verification

Date: 5 November 2026
Integration baseline: `625512a03874b3e74a34ebab4dd8a517de2402d2`
Branch: `codex/stellar-completion-20261105`

This extends the already integrated Stellar and Stellar Dark themes.

**Follow-up:** the later [flow and design-system audit](DESIGN_SYSTEM_FLOW_AUDIT.md)
adds workflow fixes, broader validation and an immutable CSS-mirror proof.
The original draft/publication blockers below are historical checkpoints;
consult the latest merge and release receipt for actual disposition. The old
PR #522 draft narrative predates the merged theme, structural redesign and
sidebar. It must not be treated as the current deployment state.

## Design ownership and licensing boundary

The supplied Investology analysis is a reference for general principles:
warm neutral surfaces, clear hierarchy, deliberate density, grouped settings,
and responsive navigation. It explicitly says the authenticated profile
screen's dimensions and interaction behavior were not verified. The changes
here are an independently written Sterling implementation, not a reproduction
of that unverified screen.

No Investology source, copy, screenshots, logos, illustrations, icon files or
font files are incorporated. No SF Pro files are distributed. Existing system
font stacks and Sterling assets remain. Existing Inter and asset license
notices/attributions continue to apply; this change adds no asset dependency.

A public brand guide does not establish a license to reuse a website's source
or assets. General design concepts and protected expression are distinct;
see the US Copyright Office's [website guidance](https://www.copyright.gov/circs/circ66.pdf).
That distinction is not a jurisdiction-specific legal clearance or a claim
that all visual designs are free to copy.

## Artifact ledger

| Artifact | Existing integrated implementation | Completion in this branch |
| --- | --- | --- |
| Theme catalog | Stellar and Stellar Dark, opt-in persistence | Preserve both IDs and every existing theme |
| Tokens and type | Original neutral palettes, system/Inter fallback, tabular numbers | Retain financial/status roles; fix dark profile initials contrast |
| Home and navigation | Authorized sidebar, responsive drawer and hub | Exercise existing geometry, permissions and theme-switch checks |
| Kite and charts | Neutral shell/chart treatment; canonical market colors | Browser checks compare terminal gain/loss to current canonical Kite roles rather than obsolete literals |
| Profile structure | Identity rail and section tabs | Original section headings/copy, bounded desktop layout and compact navigation |
| Profile editing | Existing profile API and avatar crop | Explicit dirty/save state, reset, rejection recovery, in-flight edit/dismissal protection |
| Settings navigation | Profile, Appearance, Security, Sessions | Vertical desktop and horizontal mobile keyboard behavior; valid `?account=` links restore the selected section |
| Appearance | Existing catalog and visual preference persistence | Full gallery in account settings; nested preview uses modal stack and restores focus; gallery remains usable after selecting Classic |
| Security and sessions | Existing credential/session operations | Associated mismatch error and unsaved-draft protection; no new endpoint or authorization behavior |
| Mobile forms | Existing stacked account layout | Wrap tabs, settings grids and long icon labels at 320/390px; keep buttons within pane |
| Mobile Back | Existing overlay history layer | Optional explicit dismissal veto preserves the layer across repeated Back presses; existing void callbacks retain behavior |
| Echo / Space | Existing opaque-origin player material bridge | Fix Echo canvas selector specificity; verify both player documents and reset without stream/network operations |
| Native mobile | Existing Stellar variants and theme persistence | Run native typecheck and existing theme/API tests; no native source change |
| Validation | Existing source guards, unit and browser specs | Repair stale selector/fixture assumptions; isolated static-preview matrix without broker auth setup; CI path coverage |

## Isolation and persistence

All new visual rules are scoped to the Stellar appearance IDs. Catalog defaults,
other theme colors, backend source, build fingerprint, frontend API transport,
trading permissions, broker tokens, orders, protective stops, price series and
media transport are unchanged.

New profile behaviors activate only for a matching Stellar preset/base pair.
The already-open appearance gallery stays mounted when the user changes to a
non-Stellar theme, so they can reverse their selection. Fresh Classic sessions
retain their existing profile flow. The shared Back-layer hook recognizes an
explicit `false` dismissal veto; its prior void callbacks still dismiss.

Account links contain only an allowlisted section name. Workspace path, other
query parameters, hash and router history state are preserved. Form drafts,
passwords and photo data are not written to the URL or storage. Closing removes
the account parameter. Unsaved drafts remain in memory and block accidental
close/reload; profile changes save through the existing server API. Appearance
preferences continue to save through their existing local/server mechanism.

## Reproducible verification

Run from `frontend/` after installing the lockfile's dependencies:

```sh
npm run build
node scripts/verify-stellar-theme.mjs
node scripts/verify-stellar-layout.mjs
npx vitest run --maxWorkers=2 src/components/kite/__tests__/ProfileMenu.stellar.test.tsx src/components/kite/__tests__/ProfileMenu.media.test.tsx src/hooks/__tests__/useMobileBackLayer.test.tsx src/styles/__tests__/stellarTheme.test.ts src/styles/__tests__/magicTheme.test.ts src/styles/__tests__/europeTheme.test.ts src/components/stellar/__tests__ src/pages/__tests__/WorkspaceRouter.test.tsx src/components/kite/__tests__/ThemeToggle.menu.test.tsx src/components/media/__tests__/useMediaMaterial.test.tsx src/appearance
npx playwright test -c playwright.stellar.config.ts
npx playwright test -c playwright.media.config.ts stellar-material.spec.ts
```

The Stellar config runs 20 route/theme/viewport cases, six account cases at
320/390/1440px, a Classic exit/return case and a repeated mobile Back case. It uses the production build on
loopback 5193, intercepted API/WebSocket fixtures, and no broker setup project.
It waits for the startup curtain to finish, measures visible contrast and geometry, and records screenshots. It does not
approve newly generated pixel baselines. To audit all themes, set
`STELLAR_AUDIT_ALL=1`; non-Stellar contrast issues are recorded separately.
Use `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` / `MEDIA_CHROME_PATH` to select an
already installed Chromium. The optional `STELLAR_BASE_URL` runs a fixture check
against an existing static server without starting one.

From `mobile/`: `npm run ts:check` and `npm test`.

## Acceptance scope

Browser fixtures validate rendered UI, theme isolation, drafts, previews,
responsive geometry and player material propagation. They do not establish
real-device accessibility certification, actual streaming continuity, broker
readiness, live-entry authorization or a successful production deployment.
Screenshots use synthetic account data; no production credentials are included.

The production backend and presentation services must not be restarted for this
work. Publication must use the existing immutable frontend publisher and its
unchanged source/contract compatibility gate. Keep the previous release if any
required validation or compatibility proof fails.

## Local evidence, 5 November 2026

- Production frontend TypeScript/build: passed; Vite reports existing large-chunk warnings.
- Stellar browser matrix: **28 passed** (Home/Kite/Administration/TV/Radio,
  both variants, profile/appearance at 320/390/1440px, previews, reload,
  Classic exit/return, repeated mobile Back and draft protection).
- Frontend regression suite: **191 passed in 14 files**, including profile request
  rejection/pending states, Classic isolation, mobile Back veto/legacy behavior,
  margins, theme tokens, media bridge, catalog, chooser, home and route permissions.
- Native TypeScript: passed. Native theme/API tests: **43 passed in six files**.
- Real TV and Radio document material/reset cases: **2 passed** with external
  streams blocked; this does not establish playback continuity.
- Both dependency-free Stellar source/structure checks: passed.
- Backend tree and protected frontend build/API/preference contracts: unchanged
  from the integration baseline.

The exploratory **all-theme** browser run reported 52 passes and 25 failures:
two 320px account overflow cases were corrected in this branch; the remaining
23 were non-Stellar theme cases. Classic Light Home's orange WORKSPACE HUB label
measured 3.2:1 and was independently reproduced against the existing published
`625512a` build on loopback 5180. No styling change was made to that theme.
The all-theme audit must not be represented as green. CI retains the all-theme
selection (`STELLAR_AUDIT_ALL=1`), rather than masking those failures by selecting
only Stellar. Runtime smoke does not authorize bypassing CI or release gates.

## Concrete publication blocker

The repository pre-commit hook regenerates the tracked standalone player mirrors
`sterling-iptv/sterling-iptv.html` and `sterling-radio/sterling-radio.html` when the
canonical frontend media CSS changes. These generated deltas are retained for
source/export consistency. The running backend's complete source tree and the
protected frontend contracts still match this branch, but the publisher's
unchanged path policy rejects the standalone exports:

`UNAPPROVED_SOURCE_PATH_sterling-iptv/sterling-iptv.html`

This was reproduced by calling the existing immutable-source compatibility
function against the branch commit and the running `ecab0f10f` backend. No
allowlist, manager source, backend process or deployment gate was modified.
A PR/source implementation is not a published release. The broader theme CI
failures and static-export policy need resolution before this revision can be
promoted; do not restart the trading backend to work around either condition.
