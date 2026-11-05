# Sterling Stellar — structural redesign and acceptance

Date: 2026-11-05
Branch: `feature/stellar-structural-redesign-20261105`
PR: #525 (merged 2026-11-05; pre-merge evidence preserved chronologically below)

## Scope

This change is a **layout and component redesign**, not a palette replacement.
It is based on the licence-clean `main` after PR #524, where the first-party
Stellar/Stellar Dark appearance variants already exist. No retired vendor
illustrations, themes, fonts or playback libraries are restored.

| Surface | Actual structural change | Preserved contract |
|---|---|---|
| Home | React hero, bento workspace grid, guidance rail and permission-derived count | Workspace grants, access requests, chooser navigation |
| Shared header | Auth-filtered segmented navigation rail | Profile/auth/permission gating and unsaved-draft checks |
| Kite | Context strip, segmented primary navigation, dock pane framing | Simulation banner, user-controlled resizer coordinates, BUY/SELL and candle semantics |
| Echo | Library studio title, real `#library-app` 3-pane surfaces, first sidebar responsive width | Broadcast sources, filters, EPG, artwork, audio engine, volume and scrolling |
| Space | Studio title, `#app-workspace` canvas and watch-context surfaces | Video dimensions, source control, HLS, fullscreen/PiP, actual player DOM |
| Administration | Sidebar navigation, KPI tiles, two-pane user management | Authorized APIs and account/access state |
| Profile | Split avatar/identity rail, section navigation, form pane | Circular avatar, crop, focus, credentials and session operations |
| Mobile web | Stacked hub cards, mobile header and media viewport accounting | Native Back/pull-to-refresh, player availability and touch controls |
| Expo native | Conditional markets/settings sections, tab dock and data cards | Trading/broker/safety APIs, prices, status and P&L meaning |

The inner Echo/Space media material CSS was corrected to target first-party
`#library-app` rather than retired `#spotify-app`/`#youtube-app` surfaces.
The real-player Playwright spec now sends the actual `sm-*` material tokens and
checks computed background on the Library and Space player canvases.

## Safety and accessibility gates

- Styling activates only for the currently selected compatible Stellar variant.
- Authorization-gated navigation displays only visible granted workspaces.
- New navigation reuses the existing route guard; it does not call broker services.
- The simulation banner remains above the new Kite context bar.
- Resizable Kite pane grid track positions, chart interaction and execution paths are unchanged.
- Media controls, artwork, PIP/fullscreen, file inputs and stream lifecycle are not modified.
- Responsive layouts provide 390 px and 1440 px Playwright assertions, plus native
  structural activation tests; these tests must actually run before approval.
- The design loads no external CSS, fonts or images.

## Additional review fixes, 5 November

- Profile cropper was incorrectly auto-placed into the 190–250px identity
  rail. It now spans the full modal grid; an actual browser geometry check
  was added for both Stellar modes.
- The profile fetch failure banner was auto-positioned below the content.
  Its grid row is now explicitly ahead of identity/settings content.
- Zero-permission user policy previously left an empty navigation landmark
  and a vacant header grid track. The rail now appears only with granted,
  visible destinations or administration authority; request-access cards
  remain independently available. A unit regression covers this.
- Real Echo Library canvas background image is removed only from the neutral
  page surface, retaining album artwork and media transport surfaces.
  The embedded-player test checks computed background image and fill.

## CI blockage evidence

For PR #525 head `77c86fe0e0ef77713cc99c815fa08eb708d32ff5`,
the GitHub Actions run `41987142830` reported failure, but all four theme
jobs had **empty step lists**. Job log download returned GitHub storage
`BlobNotFound`. Mainline failures showed the same early termination pattern.
This does **not** prove whether the source compiles or works. Repo Actions
settings and billing/runner entitlement could not be inspected via the
available integration; their status and the precise cause remain unknown.

The isolated verification environment also cannot resolve `github.com`,
so it cannot independently clone and execute this repository. Testing on the
actual Sterling host or a working CI runner remains mandatory.

## Current evidence limits

Source-level inspection and selector checks have been performed. **No passing
executable frontend build, native TypeScript build, Vitest, Playwright, or
actual-device playback result has been obtained for this PR**. GitHub Actions
jobs failed within a few seconds and returned no trustworthy executed-step
logs; other workflows on `main` show similar failures. The infrastructure
root cause is unknown.

A verified release requires:
1. `cd frontend && npm ci && npm run build`
2. `cd frontend && npx vitest run src/pages/__tests__/WorkspaceRouter.test.tsx src/components/stellar/__tests__/StellarHome.test.tsx` and full affected suite
3. `cd frontend && npx playwright test e2e/theme-contrast.spec.ts --project=chromium`
4. `cd frontend && npm run e2e:media` against current private player templates
5. `cd mobile && npm ci && npm run ts:check && npm test`
6. Manual desktop/mobile QA for auth-denied routes, profile modal, Kite docks,
   watchlist signals, actual Echo/Space playback and full-screen controls
7. Independent release and broker safety sign-off; only after that, merge and
   verify the publisher's immutable SHA on local and Cloudflare surfaces.

**Release state: DRAFT / NO-GO.** No merge, deployment, published UI, or live
trading authorization is asserted.


## Additional verified source corrections (14:14 IST follow-up)

The latest changes address four independent source-level defects:

1. The underlying WorkspaceRouter **direct URL authorization** now evaluates
   both a feature grant and `visibility !== false`. Previously a granted but
   explicitly hidden feature could still mount when directly addressed. A test
   verifies that hidden TV does not mount until a fresh policy makes it visible.
2. Home's bento chooser uses **automatic grid rows**, not a fixed two-row
   template. Permission-hidden Kite no longer leaves a phantom blank track
   below Echo and Space. The responsive chooser regression verifies the
   remaining number of cards.
3. Kite's `.term-root` previously retained legacy hard-coded dark neutrals
   even under Stellar Light. Only `--t-bg`, `--t-bg2`, `--t-bg3`,
   neutral text/border roles and visible header colors now reference the
   Stellar semantic palette. `--t-green`, `--t-red`, stop/entry
   indicators and chart study colors are unchanged. Browser assertions verify
   light/dark canvases and gain/loss roles.
4. Expo Settings' intended Stellar card rounding was accidentally overwritten
   by a later Classic `borderRadius` declaration. The style now assigns one
   conditional radius and padding value. The actual-player Playwright spec
   also stopped requiring initially hidden TV Now Playing and desktop-only
   Radio header controls to be visible on a mobile viewport.

**Source consistency audit:** 11 directly affected files checked, no missing
selector/authorization markers. **Runtime tests remain unexecuted.** CI must
report assigned runners, executed steps and preserved logs before release.



## Merge / integration disposition (2026-11-05)

The repository owner explicitly requested the PR to be merged after the
structural changes were rebased onto current main. The integration contains
**opt-in presentation code** and does not modify broker order routing,
credentials, execution authorization, or global new-entry safety gates.

The GitHub Actions runners remain unavailable (failed jobs have zero executed
steps and no assigned runners). Any merge performed under this condition is an
**unverified code integration**, not a passed build or independent certification.
Do not mark UI, mobile, playback, operations, or trading execution as verified
on the basis of GitHub mergeability. The automated publisher's actual runtime
SHA, successful build, and Cloudflare URL must be verified separately on the
actual host before claiming a published release.

Integration baseline: upstream main `053520324bd9a509e2931a7f52f4455050e8bebc`;
feature integration commit `202f70a8ea5e08ee696a52607cf497ecc8c12e29`.
The merge retained upstream Clay assets and removed a stale development-only
`agentation` import from `frontend/src/main.tsx`; Stellar stylesheet remains
installed. Documented release/production NO-GO and the independent broker-live
execution gate remain **unchanged**. Monitor deployment only after actual
runtime evidence, and revert the presentation commit if new errors are observed.

## Post-merge acceptance checkpoint — 2026-11-05

**Integrated, not certified.** PR #525 merged into `main` at
`97a028e5c874f9f2c864b86caa00da96f51508fe`. Subsequent PRs
#527 (standalone media exports), #528 (pre-commit compatibility), and
#529 (Stellar WorkspaceChooser syntax fix) advanced `main` to
`703c842c066f48c1ae93edb44b70615128fce231` when this checkpoint
was recorded. Earlier 'draft' and 'no merge' statements document the
historical pre-merge state, not the current GitHub merge status.

The extra closing brace corrected in #529 was a known TypeScript
compilation blocker in the first merged Stellar revision. The fix is
present in source, but no successful executable build receipt exists.

On the newer revision, CI run 42002757509, Regression Gate 42002757634,
and Snapback Release Gate 42002757752 all ended in failure without
verified application-step execution. A targeted Frontend Type Check rerun
was accepted and CI reached attempt 2, but the new type-check job
127202163994 also failed without a recorded step list. The
runner-entitlement/policy/billing explanation remains unconfirmed.

The theme-consistency workflow was originally PR/manual-only, leaving
merges and subsequent hotfix pushes without a Stellar-specific post-merge
receipt. The accompanying follow-up PR adds path-filtered `main` push
checks, including actual backend media templates and standalone
Radio/TV exports. **Adding a workflow trigger is not proof it ran.**

Remaining acceptance:

1. Obtain working GitHub Actions runners and immutable-SHA build,
   theme/unit/browser/media/native and safety-gate job logs.
2. Verify local `./sterling.sh status` and `./sterling.sh urls`
   report the successfully built and published SHA rather than merely
   the desired Git ref; verify Cloudflare content and mobile devices.
3. Prove frontend build-failure rollback leaves the prior release
   serving and preserves broker/backend process ownership.
4. Validate authenticated/unauthorized routes, responsive geometry,
   profile avatar/crop, Kite terminal panes, Echo/Space player playback,
   and keyboard/touch/back navigation on representative devices.

**Live trading remains explicitly NO-GO.** No current deployment,
Cloudflare publication, device functionality, passed regression gate,
or release certification is asserted.
