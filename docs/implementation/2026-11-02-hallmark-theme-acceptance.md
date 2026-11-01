# Hallmark source-derived themes: implementation and acceptance

Date: 2026-11-02  
Branch: `ui/theme-hallmark`  
Upstream: [Nutlope/hallmark](https://github.com/Nutlope/hallmark), MIT license

## Facts

- **50** namespaced, source-derived material palettes; **34 light** and **16 dark**. Classifications follow the source background luminance for mixed-design materials.
- Inputs: individual `site/themes/<slug>/tokens.css` files. Background, surface, foreground, accent, rule/border, and card radius were taken from the upstream source; OKLCH values were converted to sRGB hex. Typeface selection maps to existing installed/fallback fonts, rather than downloading arbitrary third-party fonts.
- Hallmark is a build-time design skill, **not an application-ready React theme package**. These are adapted runtime visual presets, not copies of the upstream showcase pages.
- The existing appearance store persists selection in `sterling_appearance_v1` and synchronizes it with existing account preferences. The catalog keeps stock Light/Dark/Grey, Europe, and all earlier presets.
- Hallmark is shown in KITE's theme dropdown and the global Account menu. Native disclosure hierarchy: Hallmark → Light/Dark → Category → Theme. Desktop flyouts and narrower touch accordions use the same DOM.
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
2. Browser-test Hallmark > Light/Dark > Category > Theme in touch, mouse and keyboard: expand/collapse, Escape/back, Tab, arrow navigation, scroll and off-screen overflow at 320, 390, 768, 1024, 1280 and 1920 px.
3. Render all 50 across shared screens, then inspect KITE dashboard, options, orders, watchlists, charts, Signals, Settings, Console, Radio/Echo, TV/Space, Administration and modals; capture before/after screenshots.
4. Check AA contrast, visible focus, reduced-motion preferences, large/long text, touch target sizing, legacy theme migration, account sync, device reload, and theme rollback.
5. Prove media playback/startup/refresh/navigation and trading UI functionality have not regressed. Broker live activation remains out of scope.
6. Merge only after review and evidence. The automatic production publishing process, if configured, must not publish an uncertified branch.
