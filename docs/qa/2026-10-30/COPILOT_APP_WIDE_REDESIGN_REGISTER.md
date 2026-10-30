# Sterling Copilot-inspired redesign — granular screen and interaction register

Date: 2026-10-30. Baseline: 82 distinct functional task views / 164 desktop-mobile review targets from the 2026-10-29 inventory. Current main adds the Changelog / Release Center, bringing the scope to **83 known functional views / 166 desktop-mobile review targets**. Dialogs, state variants and menus require additional review.

## Certification boundary

- **Implemented this increment:** one shared application CSS token/rule layer; KITE navigation icon harmonization; admin section icons; media browse/sheet style rules; the terminal event-console implementation from the previous draft branch.
- **Not established:** per-view before/after visual comparison, automated regression success, real-device mobile behavior, WCAG contrast across all themes, stream playback, or Cloudflare publication.
- **Scope distinction:** a design layer touching shared components is *not* proof every one of 83 known views has been individually redesigned or certified.
- **Trading controls:** no modification to broker APIs, order execution, strategy algorithms, permissions, session handling, or media playback mechanics.

## Execution gates and evidence required

| Gate | Minimum evidence | Current status |
|---|---|---|
| CSS/TS build | `cd frontend && npm run build` | Not run |
| Frontend regression | Existing Vitest suites and terminal focused tests | Not run |
| Browser navigation | Screens + keyboard/selection/focus, 390/768/1440px | Not run |
| State coverage | Loading, empty, error, disconnected, disabled, permission denied | Not run |
| Media | TV/Radio home, browse, search, library, full player, PiP, queue, delist | Not run |
| Trading safety | Orders, signal rows, chart, strategy selection unchanged | Not run |
| Theme matrix | Default light, dark, GPT light, GPT dark, plus relevant media themes | Not run |
| Release proof | `/__sterling_web_health.release_commit` and device screenshots | Not run |

## 83 individual task views

| # | Functional ID | Screen | Shared redesign layer included | Visual/functional verification |
|---:|---|---|---|---|
| 01 | `shared.sign-in` | Sterling sign-in | Shared shell + sign-in/profile tokens | Not executed |
| 02 | `shared.chooser` | Workspace home / chooser | Shared shell + sign-in/profile tokens | Not executed |
| 03 | `shared.request-access` | Workspace access request | Shared shell + sign-in/profile tokens | Not executed |
| 04 | `shared.profile` | Profile & account security | Shared shell + sign-in/profile tokens | Not executed |
| 05 | `shared.photo-crop` | Profile photo crop | Shared shell + sign-in/profile tokens | Not executed |
| 06 | `kite.dashboard` | Dashboard | KITE workspace/dock/navigation system | Not executed |
| 07 | `kite.astro` | Astrology | KITE workspace/dock/navigation system | Not executed |
| 08 | `kite.pcr` | PCR | KITE workspace/dock/navigation system | Not executed |
| 09 | `kite.orders` | Orders | KITE workspace/dock/navigation system | Not executed |
| 10 | `kite.holdings` | Holdings | KITE workspace/dock/navigation system | Not executed |
| 11 | `kite.positions` | Positions | KITE workspace/dock/navigation system | Not executed |
| 12 | `kite.journal` | Journal | KITE workspace/dock/navigation system | Not executed |
| 13 | `kite.data` | Data | KITE workspace/dock/navigation system | Not executed |
| 14 | `kite.backtest` | Backtest | KITE workspace/dock/navigation system | Not executed |
| 15 | `kite.help` | Help | KITE workspace/dock/navigation system | Not executed |
| 16 | `kite.settings.account` | Broker accounts | KITE settings/form/selected-state system | Not executed |
| 17 | `kite.settings.truedata` | TrueData Feed | KITE settings/form/selected-state system | Not executed |
| 18 | `kite.settings.diagnostics` | Feed & API Checklist | KITE settings/form/selected-state system | Not executed |
| 19 | `kite.settings.feedTest` | Test data feeds | KITE settings/form/selected-state system | Not executed |
| 20 | `kite.settings.mode` | Trading Config | KITE settings/form/selected-state system | Not executed |
| 21 | `kite.settings.manualRules` | Manual Trade | KITE settings/form/selected-state system | Not executed |
| 22 | `kite.settings.autoRules` | Algo Trade | KITE settings/form/selected-state system | Not executed |
| 23 | `kite.settings.engine` | SuperTrend | KITE settings/form/selected-state system | Not executed |
| 24 | `kite.settings.gammaMove` | Gamma Unwind | KITE settings/form/selected-state system | Not executed |
| 25 | `kite.settings.snapback` | Snapback | KITE settings/form/selected-state system | Not executed |
| 26 | `kite.settings.emaTrend` | EMA Trend | KITE settings/form/selected-state system | Not executed |
| 27 | `kite.settings.priceRules` | Price Rules | KITE settings/form/selected-state system | Not executed |
| 28 | `kite.settings.archived` | Archived | KITE settings/form/selected-state system | Not executed |
| 29 | `kite.settings.markets` | Markets & Tools | KITE settings/form/selected-state system | Not executed |
| 30 | `kite.settings.notifications` | Notifications | KITE settings/form/selected-state system | Not executed |
| 31 | `kite.settings.push` | Push notifications | KITE settings/form/selected-state system | Not executed |
| 32 | `kite.settings.experience` | Experience | KITE settings/form/selected-state system | Not executed |
| 33 | `kite.settings.dataLake` | Offline Data | KITE settings/form/selected-state system | Not executed |
| 34 | `kite.markets.bids` | Bids | KITE secondary navigation/tabs system | Not executed |
| 35 | `kite.markets.funds` | Funds | KITE secondary navigation/tabs system | Not executed |
| 36 | `kite.markets.mf` | Mutual Funds | KITE secondary navigation/tabs system | Not executed |
| 37 | `kite.markets.alerts` | Alerts | KITE secondary navigation/tabs system | Not executed |
| 38 | `kite.markets.backtest` | Backtest | KITE secondary navigation/tabs system | Not executed |
| 39 | `kite.markets.data` | Data | KITE secondary navigation/tabs system | Not executed |
| 40 | `kite.markets.operations` | Operations | KITE secondary navigation/tabs system | Not executed |
| 41 | `kite.markets.price-rules` | Price Rules | KITE secondary navigation/tabs system | Not executed |
| 42 | `kite.signals.supertrend` | SuperTrend | KITE signal context, borders only | Not executed |
| 43 | `kite.signals.gamma-unwind` | Gamma Unwind | KITE signal context, borders only | Not executed |
| 44 | `kite.signals.snapback` | Snapback | KITE signal context, borders only | Not executed |
| 45 | `kite.signals.ema-trend` | EMA Trend | KITE signal context, borders only | Not executed |
| 46 | `kite.instrument.chart` | Instrument chart | KITE dock/overlay system | Not executed |
| 47 | `kite.instrument.option-chain` | Option chain | KITE dock/overlay system | Not executed |
| 48 | `kite.instrument.fundamentals` | Fundamentals | KITE dock/overlay system | Not executed |
| 49 | `kite.instrument.oi-change` | OI change | KITE dock/overlay system | Not executed |
| 50 | `kite.instrument.open-interest` | Open interest | KITE dock/overlay system | Not executed |
| 51 | `kite.signal-detail` | Signal detail / setup chart | KITE dock/overlay system | Not executed |
| 52 | `kite.watchlist` | Watchlist | KITE modal/actions and terminal system | Not executed |
| 53 | `kite.order-entry` | Order entry / trading terminal | KITE modal/actions and terminal system | Not executed |
| 54 | `kite.basket` | Order basket | KITE modal/actions and terminal system | Not executed |
| 55 | `kite.replay-signals` | Replay signals | KITE modal/actions and terminal system | Not executed |
| 56 | `kite.replay-trades` | Replay trades | KITE modal/actions and terminal system | Not executed |
| 57 | `kite.backtest.equity` | Equity curve | KITE dock/table/typography system | Not executed |
| 58 | `kite.backtest.drawdown` | Underwater drawdown | KITE dock/table/typography system | Not executed |
| 59 | `kite.backtest.trades` | Trade ledger | KITE dock/table/typography system | Not executed |
| 60 | `kite.backtest.monte_carlo` | Monte Carlo | KITE dock/table/typography system | Not executed |
| 61 | `admin.people` | User directory | Admin directory/forms/section-navigation system | Not executed |
| 62 | `admin.requests` | Access requests | Admin directory/forms/section-navigation system | Not executed |
| 63 | `admin.brokers` | Central broker connections | Admin directory/forms/section-navigation system | Not executed |
| 64 | `admin.accounts` | Login accounts | Admin directory/forms/section-navigation system | Not executed |
| 65 | `admin.user.overview` | User overview | Admin directory/forms/section-navigation system | Not executed |
| 66 | `admin.user.access` | User access & permissions | Admin directory/forms/section-navigation system | Not executed |
| 67 | `admin.user.brokers` | User broker assignments | Admin directory/forms/section-navigation system | Not executed |
| 68 | `admin.user.telegram` | User Telegram destinations | Admin directory/forms/section-navigation system | Not executed |
| 69 | `admin.user.activity` | User activity | Admin directory/forms/section-navigation system | Not executed |
| 70 | `admin.create` | Create user with initial permissions | Admin directory/forms/section-navigation system | Not executed |
| 71 | `radio.home` | Radio Home | Media browsing/sheet/filter system | Not executed |
| 72 | `radio.browse` | Station / category results | Media browsing/sheet/filter system | Not executed |
| 73 | `radio.search` | Radio search | Media browsing/sheet/filter system | Not executed |
| 74 | `radio.library` | Radio library | Media browsing/sheet/filter system | Not executed |
| 75 | `radio.playing` | Radio Now Playing | Media browsing/sheet/filter system | Not executed |
| 76 | `radio.receiver` | Shortwave & AM receiver | Media browsing/sheet/filter system | Not executed |
| 77 | `tv.home` | TV Home | Media browsing/sheet/filter system | Not executed |
| 78 | `tv.browse` | Channel / category results | Media browsing/sheet/filter system | Not executed |
| 79 | `tv.search` | TV search | Media browsing/sheet/filter system | Not executed |
| 80 | `tv.library` | TV library | Media browsing/sheet/filter system | Not executed |
| 81 | `tv.playing` | TV Now Playing | Media browsing/sheet/filter system | Not executed |
| 82 | `tv.multiview` | Four-channel multiview | Media browsing/sheet/filter system | Not executed |
| 83 | `kite.changelog` | Changelog / Release Center | Shared visual tokens + release-center CSS | Not executed |

## Sub-view and control-level checklist (cross-cutting; not additional task views)

Each item below requires both desktop/mobile, keyboard/touch, light/dark, and normal/loading/empty/error where applicable.

- Header: brand, workspace switcher, account menu, search, overflow, active/hover/disabled/keyboard states.
- Navigation: rail icon geometry, text labels, selected programmatic state, scrollable mobile tabs, correct routing/back behavior.
- Workspaces: dock headers, drag handles, resizing, minimize/maximize/fullscreen, dialog z-index, no text clipping.
- Tables: headers, sortable/filterable groups, aligned numerals, sticky columns, today-first signal rows and expandable details.
- Trading: order ticket, broker state, confirmations, disabled states, position P&L, basket and chart controls with untouched semantics.
- Settings: left rail, mobile picker, 18 sections, navigation reorder icons/checkboxes, validation/errors, saves/drafts, switches, dialogs, explicit denials.
- Release Center: build SHA/version, release history filters, search, expanded notes, older entries, empty/error/offline and stale-manifest states.
- Notifications: order status severity, live announcements, dismiss actions and mobile overflow.
- Administration: user search, directory, access matrix, requests, broker assignments, login accounts, audit/activity.
- Radio/TV: library, categories, search suggestions, player, PiP, queue, guides, Wind Down, delisted list, playback errors.
- Profiles/auth: sign-in, photo crop, profile security, permission requests, session expiry, accessibility.
- Terminal: source/type/severity filters, multiline details, timestamps, dismiss action, diagnostic download and scan status.
- Command Palette: portal-safe surface and search stroke icon, current result row, empty state, keyboard Up/Down/Enter/Escape and mobile focus containment.
- Insets: responsive safe-area and minimum tap targets, horizontal overflow, orientation and zoom.

## Known failure modes and mitigations

| Risk | Mitigation |
|---|---|
| Global CSS changes order ticket semantics or signal colors | Scope colors to surfaces and navigation; preserve trade signal classes; browser trading-control comparisons |
| Media controls become unclickable due to overlay stacking | Do not modify media positioning/z-index/fullscreen/PiP; run real playback and tap tests |
| Inherited themes lose contrast | Use inherited theme tokens and validate light/dark and GPT variations |
| High-density mobile tables clip or overflow | Avoid changing signal row padding/grid, test 390px and landscape |
| CI reports failed status before actual steps | Require executable logs plus local/build/browser evidence, no assumed pass |
| Automatic publisher serves stale frontend | Check deployed SHA and stale/error fields, then verify on phone |

## Release decision

**REVIEW ONLY.** The shared design migration is implemented as source code but is **not app-wide visually certified**. Keep the pull request draft and do not merge/publish until execution evidence covers this register.

## Granular media continuation

- TV and Radio source-specific controls are now tracked separately in [MEDIA_ARTIFACT_REDESIGN_REVIEW.md](MEDIA_ARTIFACT_REDESIGN_REVIEW.md), including 23 TV/Radio artifacts and their required normal/error/mobile interaction checks.
- Shared media CSS now covers tab selections, inline programme guide headings/items, Queue rows, About and delist controls, and stream diagnostics tabs without changing underlying playback or gesture logic.
- Two real-player Playwright assertions were added to `frontend/e2e/media/spotify.spec.ts`, but **not executed**; their addition does not certify browser appearance.
- The TV and Radio release/UI acceptance status remains pending actual desktop, mobile, and stream verification.

## Current integration increment

- Review branch: `design/app-wide-copilot-integration-20261030`; draft PR [#324](https://github.com/nageshmadaram/sterling/pull/324).
- Preserved newer main's Changelog navigation and build-aware release-center code, then aligned its surfaces with shared Sterling tokens.
- Reworked Navigation & Shortcuts controls with consistent row icons and touch targets; added focused ordering/visibility tests.
- Updated dashboard calendar source semantics, neutral settings rail states, live order toast accessibility and responsive styling, and modal panel borders.
- CI checks are reported as failed with zero execution steps in the retrieved job summaries, so test outcomes are **unverified**. TypeScript build and browser/device visual acceptance have not been completed.
- Release decision remains REVIEW ONLY; do not merge or deploy until executable evidence passes.

## Continuation: TV/Radio and Command Palette styling

- Committed granular CSS refinements for selected TV/Radio tabs, inline EPG rows and headings, Queue rows, About/delist controls, and diagnostic dialog focus/selected states.
- Added two targeted actual-player Playwright cases in `frontend/e2e/media/spotify.spec.ts` for TV selected tab/guide/queue boundaries and Radio category chip selection and sizing.
- Unified global Command Palette icon, modal border, keyboard guidance and empty results; added assertions to `frontend/e2e/gpt-theme.spec.ts`.
- The media screens and states are itemized in `MEDIA_ARTIFACT_REDESIGN_REVIEW.md`. No build, browser, video/audio or device test was executed in this connector-only pass. Every newly added test remains **unverified**, not PASS.
