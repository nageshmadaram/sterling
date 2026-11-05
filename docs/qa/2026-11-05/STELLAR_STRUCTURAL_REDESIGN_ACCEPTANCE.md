# Sterling Stellar — structural redesign and acceptance

Date: 2026-11-05
Branch: `feature/stellar-structural-redesign-20261105`
PR: #525 (draft)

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
