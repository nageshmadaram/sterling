# Magic theme: implementation and audit register

Date: 2026-11-02
Scope: app-wide (Home, Administration, KITE, TV/Space and Radio/Echo shells). Native mobile (`mobile/`) is not in scope.
Branch: feature/magic-theme-20261102 (from origin/main; origin/dev was an ancestor of main)
Pattern: follows the Europe theme (`docs/qa/2026-10-30/KITE_EUROPE_IMPLEMENTATION.md`): semantic token dictionary in TypeScript, scoped stylesheet, store gating, picker entries, canvas-safe chart colours, unit + Playwright coverage.

## A. Specification

Two presets in the `Sterling` family:

| Preset id | Name | Base | Character |
| --- | --- | --- | --- |
| `magic` | Magic | light | Pale lavender canvas, white panels, amethyst accent, gold focus |
| `magic-dark` | Magic Dark | dark (also Grey) | Indigo-black canvas, layered violet panels, lavender accent, gold focus |

Differences from Europe:

- **Europe is KITE-only. Magic applies everywhere.** `applyAppearance` sets `data-appearance="magic|magic-dark"` in every workspace whenever the preset matches the Light/Dark base.
- **Outside KITE, the app chrome adopts the Magic accent** (`--k-brand`, `--brand*`; `MAGIC_CHROME_ACCENT`). Inside KITE, the Kite orange/blue identity is kept, exactly as with Europe.

Unchanged: routes, layout, workflows, fonts (no downloads), broker/order/strategy logic, media playback, video and artwork colours, and the buy/sell, P&L, signal-row and chart-study colours.

## B. Artifacts

| Artifact | File | Change |
| --- | --- | --- |
| Token dictionary (Light + Dark) | `frontend/src/styles/magicTheme.ts` | New. `MAGIC_LIGHT_TOKENS` / `MAGIC_DARK_TOKENS` (same key set as Europe plus `accent-glow`, `gold`, `gold-soft`); every `--k-*` neutral mapped via `MAGIC_NEUTRAL_ROLES`; `--st-ui-*` design-system roles; the existing `--kite-europe-*` presentation hooks; legacy `--bg`/`--text-*` aliases |
| Stylesheet install | `frontend/src/styles/installThemeStylesheet.ts` | Appends `magicThemeCss()`. Selector `html:root[data-appearance=…]` outranks the later `:root[data-theme=…]` blocks |
| Visual treatment | `frontend/src/styles/magic.css` (imported in `main.tsx`) | Global focus, selection, inputs, scrollbars; Home/Admin night-sky or dawn canvas (static gradients); translucent header with violet-gold underline and gradient wordmark; chooser cards with glow hover; dialogs and account menu; Admin depth; KITE panes and header like Europe, with orange nav preserved; reduced-motion and Motion: off |
| Gallery presets | `frontend/src/appearance/catalog.ts` | `Magic` and `Magic Dark` tiles |
| Appearance store | `frontend/src/appearance/store.ts` | Magic is a semantic (stylesheet) preset: no inline neutrals and no preset accent. A custom accent still applies |
| KITE theme menu | `frontend/src/components/kite/ThemeToggle.tsx` | Adds `Magic` and `Magic Dark` radios with check state; arrow-key navigation covers them |
| Account menu (all workspaces) | `frontend/src/components/AccountMenu.tsx` | Adds `Magic` and `Magic Dark` toggle buttons in every workspace; Europe stays KITE-only (`showEurope`) |
| KITE instrument chart (canvas) | `frontend/src/components/kite/InstrumentPane.tsx` | `magicChartColors()` overrides chart neutrals only (bg, surface, hover, border, text, dim) |
| Other KITE canvases | `SetupChart`, `KiteDashboard` | No change. They already re-read `--k-*` via `readThemeHex` when the appearance changes |
| CI | `.github/workflows/theme-consistency.yml` | Runs the Magic unit suites |
| Browser matrix | `frontend/e2e/theme-contrast.spec.ts` | Adds `magic` and `magic-dark` × 5 routes × 390/1440 px; asserts Magic hooks on every route, Kite orange inside KITE and the Magic accent outside it; Home account-menu reachability |

## C. Accessibility (unit-asserted)

`frontend/src/styles/__tests__/magicTheme.test.ts`, both variants:

- **Text and status colours:** primary, secondary, tertiary and muted text, plus success, warning, danger, info, accent and gold, are ≥ 4.5:1 on all six surfaces.
- **Inverse text:** ≥ 4.5:1 on accent and on text-secondary (the option-chain strike).
- **Focus ring:** ≥ 3:1 against every surface.
- **Status chips and NRML badge:** ≥ 4.5:1 foreground on background.
- **Theme-picker glyph:** the gold ✦ uses `--gold`, falling back to `--k-warn-ink` outside Magic, so it stays AA-readable in every theme.

## D. Verification evidence (2026-11-02, local)

| Check | Result |
| --- | --- |
| `tsc --noEmit`, `npm run build` | Pass |
| Theme unit suites (17 files, 193 tests) | Pass |
| Full Vitest (320 files) | 6 failures in `tests/mediaExports.test.ts`, `tests/tvIntegrationSecurity.test.ts`, `EgressAddressRow.test.tsx`. The same 6 fail on clean `origin/main`, so they are unrelated to this branch |
| Playwright `theme-contrast` Magic matrix, Home/KITE/Admin × 2 modes × 2 widths | 12/12 pass (system Chrome, private port, `--no-deps`) |
| Playwright Light Home tests, including Magic Dark reachability from the account menu | 2/2 pass |
| Playwright TV/Radio routes | Fail with a sandboxed-iframe `localStorage` exception and zero measured text. Light/Dark/Europe fail identically on `main` (12/12), so this is the existing fixture, not Magic |
| Rendered screenshots | Inspected: Home and Admin in both variants; KITE desktop in both variants, including the theme menu; KITE mobile. Header gradient pixels sampled: violet → gold → violet |

Not verified: real devices, assistive technology, live broker data, the actual TV/Radio player documents, and performance numbers.

## E. Safety boundary

- **Never aliased by Magic** (test-enforced): `--k-green*`, `--k-red*`, `--k-blue*`, `--k-orange*`, `--k-kite-*`, `--k-amber*`, `--k-warn*`, `--k-tint-*`, `--k-surface-warm`, `--k-border-brand`, and `--k-brand` inside KITE.
- **Not styled by `magic.css`:** signal rows, order tickets, iframes and video.
- **Untouched:** broker routing, strategy, risk, calibration and media transport code.
