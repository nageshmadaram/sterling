# Hallmark source-derived themes: implementation and acceptance

Date: 2026-11-02  
Branch: `ui/theme-hallmark`  
Upstream: [Nutlope/hallmark](https://github.com/Nutlope/hallmark), MIT license

## Facts

- **50** namespaced, source-derived material palettes; **34 light** and **16 dark**. Classifications follow the source background luminance for mixed-design materials.
- Inputs: individual `site/themes/<slug>/tokens.css` files. Background, surface, foreground, accent, rule/border, and card radius were taken from the upstream source; OKLCH values were converted to sRGB hex. Typeface selection maps to existing installed/fallback fonts, rather than downloading arbitrary third-party fonts.
- Hallmark is a build-time design skill, **not an application-ready React theme package**. These are adapted runtime visual presets, not copies of the upstream showcase pages.
- The existing appearance store persists selection in `sterling_appearance_v1` and synchronizes it with existing account preferences. The catalog keeps stock Light/Dark/Grey, Europe, and all earlier presets.
- Hallmark is shown in KITE's theme dropdown and the global Account menu. Native disclosure hierarchy: Hallmark → Light/Dark → Theme. Desktop flyouts and narrower touch accordions use the same DOM.
- Shared presentation tokens cover KITE, TV, Radio, home and administration. Broker/signal semantics, order/risk behavior and media playback are untouched.

## Theme index

### Atmospheric

| Light | Dark |
| --- | --- |
| Ink | Darkroom |
| Piste | Dusk |
| Refract | Lumen |
| Studio | Midnight |
| — | Ribbon |

### Editorial

| Light | Dark |
| --- | --- |
| Almanac | Manifesto |
| Atelier | — |
| Broadside | — |
| Editorial | — |
| Newsprint | — |
| Overprint | — |
| Specimen | — |
| Vellum | — |

### Expressive

| Light | Dark |
| --- | --- |
| Brutal | Arcade |
| Carnival | Squeeze |
| Halftone | — |
| Pasteup | — |
| Riso | — |
| Sport | — |
| Sticker | — |
| Ultraviolet | — |

### Modern

| Light | Dark |
| --- | --- |
| Wayfind | Rim |

### Organic

| Light | Dark |
| --- | --- |
| Bloom | Hedgerow |
| Coral | Kiln |
| Dose | Spore |
| Furrow | — |
| Garden | — |
| Hum | — |
| Loom | — |
| Solstice | — |
| Terrazzo | — |

### Technical

| Light | Dark |
| --- | --- |
| Cobalt | Blueprint |
| Formwork | Console |
| Grid | Terminal |
| Werkstatt | Vantage |

## Artifact coverage / current confidence

| Artifact | Implementation | Verification |
| --- | --- | --- |
| 50 theme registry | Committed | Static count, uniqueness, hex and luminance checks |
| Palette contrast | Foreground versus background and surface | Deterministic offline 4.5:1 check; runtime button/hover audit pending |
| Classic/Europe preservation | Existing presets untouched; theme overrides removed on exit | Unit tests added; execution pending |
| Nested theme selector | Shared KITE + Account menu component | DOM tests added; desktop/mobile keyboard/touch test pending |
| Persisted preferences | Existing appearance owner-scoped store | Unit tests added; cross-device API check pending |
| KITE, TV, Radio, Home, Administration | Shared shell + presentation variables | Source integration present; visual screenshot matrix pending |
| Playback, broker, strategies, charts | No execution logic modified | End-to-end regression tests pending |
| Build and CI | Draft PR for isolated branch | GitHub checks reported failed/no job steps; cause of unavailable runs requires operator inspection |
| Merge and deployment | Intentionally untouched | NO-GO until checks pass and exact release SHA tested |

## Acceptance gate

1. Restore working GitHub Actions if job scheduling remains blocked. On the **exact PR head**, run `npm ci`, `npm run build`, targeted Vitest suites, and full frontend tests.
2. Browser-test Hallmark > Light/Dark > Theme in touch, mouse and keyboard: expand/collapse, Escape/back, Tab, arrow navigation, scroll and off-screen overflow at 320, 390, 768, 1024, 1280 and 1920 px.
3. Render all 50 across shared screens, then inspect KITE dashboard, options, orders, watchlists, charts, Signals, Settings, Console, Radio/Echo, TV/Space, Administration and modals; capture before/after screenshots.
4. Check AA contrast, visible focus, reduced-motion preferences, large/long text, touch target sizing, legacy theme migration, account sync, device reload, and theme rollback.
5. Prove media playback/startup/refresh/navigation and trading UI functionality have not regressed. Broker live activation remains out of scope.
6. Merge only after review and evidence. The automatic production publishing process, if configured, must not publish an uncertified branch.

## Rework validation (2026-11-02)

The original branch could not compile: `site/themes/*/tokens.css` in three block
comments closed the comment at the wildcard. Those headers now use `<slug>`.

The shared disclosure selector now supports Right to enter, Left/Escape to return,
Up/Down and Home/End to navigate, restores focus, and hides closed groups from
assistive technology and tab navigation. Opening a sibling closes the previous
branch. KITE's top-level arrow navigation includes the Hallmark summary.
Desktop flyouts use viewport-clamped fixed coordinates, convert through the
application's viewport scale, and scroll within the viewport. Compact and account
menus retain touch-sized inline disclosures.

Validation executed in the cloud environment:

- TypeScript and Vite production build passed.
- Focused appearance/menu suite: 51 tests passed, including all 50 materials in
  five workspaces (250 token application/reset combinations).
- Paper-mode backend `/health`: status `ok`, live execution disabled.
- Backend environment-isolation smoke tests: 8 passed.
- Chromium selected Ink through the account hierarchy with synthetic API fixtures.

`frontend/e2e/hallmark.spec.ts` adds desktop and mobile browser coverage for all
50 selections, persisted reload and return to classic Light. It isolates API
responses; it does not certify broker authentication or real media streams.
Browser binaries are a separate prerequisite; this cloud instance has system
Chromium, while CI installs the Playwright-pinned browsers.

Remaining certification boundaries: this is an adapted material theme system,
not 50 independent page layouts. Live broker operations, authenticated operator
journeys, actual media playback, cross-browser screenshots, and every workspace's
visual presentation are separate checks. No deployment or merge is implied.

Browser follow-through: both all-50-theme selection tests passed in system Chromium
at 1440×900 and 390×900, including reload persistence and classic-Light reset
(2 tests, 54.2 seconds). The standard invocation first failed because the
Playwright-managed browser was not installed; the successful run used a temporary
configuration selecting `/usr/bin/chromium` and the already running Vite server.
The committed spec continues to use the repository's normal CI browser setup.

Secondary text now derives muted/dim/faint colors subject to a 4.5:1 contrast
floor on both canvas and surface for Hallmark materials. The all-material token
sweep checks those foreground pairs in every workspace; semantic trading colors
remain untouched.

## Completed integration rework

This section supersedes the pre-rework execution-pending statuses above.

- Catalog headers compile; all 50 namespaced materials remain registered.
- Secondary text derives accessible muted/dim/faint colors on both canvas and surface.
- Keyboard navigation includes the disclosure summaries, with focus restoration,
  sibling closure and inert hidden groups.
- Desktop cascades clamp to the viewport. The menu suppresses its containing-block
  animation, bounds its scrolling, and positions ancestors before descendants
  when reopening a selected path.
- A narrowly validated display-only bridge propagates Hallmark colors, fonts and
  corners into the real opaque-origin TV and Radio documents. It replays after
  iframe load, accepts readiness only from the mounted frame, and clears material
  overrides on classic-theme reset. No same-origin sandbox permission was added.
- Media search chrome follows the same palette in light and dark modes.
- Standalone TV/Radio exports were regenerated from canonical shared assets.
- The IP-status error-path test fixture now throws from its API wrapper rather
  than from a rejecting spy; existing error-state assertions and production
  behavior remain unchanged.

Validation evidence:

| Check | Result |
| --- | --- |
| Complete frontend suite | 320 files, 2,776 tests passed |
| Additional iframe-load and sender-isolation tests | 2 passed |
| Final affected suites after positioning/load corrections | Passed |
| TypeScript and production build | Passed; bundle-size warning remains advisory |
| Backend isolation smoke | 8 passed; paper-mode health healthy, live execution off |

The browser matrix uses real workspace components and the real sandboxed player
HTML, with deterministic session/API responses and external stream requests blocked.
It covers all 50 selections per route at 390×900 and 1440×900, persisted reload,
classic reset, player material propagation, and visible desktop flyout bounds.
Its screenshot and computed-style attachments are available through the standard
Playwright report. Local Chromium requires its local-network-access test permission
to load player assets from a loopback server; application sandbox restrictions
remain intact.

These checks establish presentation integration, not live broker certification,
actual external-stream playback, cross-device server synchronization, or pixel
approval of every dynamic trading state. No merge or deployment is included.

Browser outcome: all ten workspace/viewport journeys passed across the final
matrix and corrected desktop rerun: 500 theme selections in total. The desktop
assertions measure only visible disclosure branches; retained open descendants of
closed branches are not rendered menu panels. Explicit CSS hiding also prevents
closed branches from retaining fixed-position flyouts. The final desktop journey
includes all 50 materials, viewport bounds, reload and classic reset.

## Release integration with current main

Integrated `a615a79da9da1b1ab326132b116f376dbdc83da6` (main at preparation time).
Resolved theme-selector conflicts by retaining Magic, Magic Dark and Hallmark;
preserved main's IP-status test fixture. Regenerated the TV mobile adapter and
standalone exports from the combined canonical sources.

- Production frontend build/type check passed.
- Frontend suite: 2,832 passed and one Radio Delist failure. The same case fails
  on unchanged main (`tests/mediaRuntime.test.ts`, Radio placement control).
- Browser matrix: all ten workspace/viewport journeys passed, 500 selections.
- Required backend failure-set comparison used isolated candidate and main runs:
  each completed 13,096 cases, with 13,064 passed, 30 skipped, two failed and zero
  setup errors. Failure IDs match exactly; there are no new failures. Both are
  the existing Chromium redirect-chain assisted-login cases (`routing`, `cdp`).

The operator supplied the Cloudflare target
`https://technician-typical-orchestra-ruby.trycloudflare.com`, reporting release
`29a4d44cf355` at that time. A fresh release-health request was denied by this
cloud instance's egress policy. GitHub API and this exact gateway hostname were
added to the environment draft's custom network requirements. Saving those
requirements neither activates them nor publishes a snapshot. Actual production
publication must be verified by comparing the gateway's served release SHA with
the eventual main merge commit; this record does not claim it has happened.


## Hallmark menu simplification

The shared account/KITE menu now exposes only Light and Dark beneath Hallmark.
Each mode opens its theme choices directly, without category disclosures.
The account menu bounds the scrollable theme list so the other mode remains
reachable without traversing every palette.
The 50 palettes and their saved IDs remain available (34 Light, 16 Dark).
Keyboard navigation enters the first theme directly from the mode and Escape
returns focus to that mode.

The navigation regression tests failed against the category-based menu before
the change and pass against the flattened menu. The dedicated browser runner
uses intercepted APIs and the real compiled frontend and media documents:

```sh
cd frontend
npm run build
HALLMARK_PREVIEW=1 npx playwright test -c playwright.hallmark.config.ts
```

Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium` when using a system
Chromium. The matrix selects all 50 themes across five workspaces at desktop
and mobile widths and checks that category disclosures are absent, selected
material tokens reach each workspace, preferences survive reload, and classic
Light can be restored. Local validation does not establish publication; compare
the served release SHA after an approved deployment.

Simplified-menu local verification: all **2,847 frontend tests across 326 suites**
passed; the focused Hallmark/theme selector run passed **13 tests**; the compiled
browser matrix passed **10 journeys / 500 selections** with no skips; production
build/TypeScript and the incremental interface audit passed. A mobile visual
check confirmed Dark remained visible while the Light list was open.
