# KITE Europe: source-level follow-up and acceptance register

Date: 2026-10-30
Baseline: `efa3779b240e4fd649b232b0c7f2c748fe8c27b8` (merged PR #330).
Branch: `feature/kite-europe-hardcoded-ui-followup-20261030`.
Scope: KITE-only presentation; no changes to TV, Radio, Kite execution, strategies, order routing, broker writes or page layout.

## Implemented in this branch

- **Option chain and chart:** selection tabs/expiries, muted row overlays, ATM strike contrast and dropdown/toolbar elevations use KITE-Europe presentation tokens. The chart renderer now receives canvas-safe Europe neutral, border, foreground and informational-blue values only. Original trading call/put bars, red/green financial sign colours and indicator-study palettes remain unchanged; real chart rendering still requires browser validation.
- **Order ticket:** search/switch affordances, modal/backdrop surfaces and overlay elevations use KITE-Europe tokens; order calculations, state, confirmation and broker submission are unchanged.
- **Orders:** completion, pending, cancellation and rejection tints and buy/sell badges use appropriate Europe status backgrounds; status labels use contrast-safe Europe success/warning/danger tokens with their original legacy foregrounds retained as fallback. Financial gain/loss semantics remain unchanged.
- **Positions/Portfolio:** neutral borders, selected row, MIS/NRML badges, shadows and unsettled-holdings warning use Europe presentation values; P&L sign colours are preserved.
- **Watchlist:** selection hover and floating menu shadows use Europe tokens while existing search, sort and data access remain unchanged.
- **Engine terminal:** only the *light* terminal header text can inherit Europe foreground. Independent dark console and log colour modes are untouched.
- **KITE layout / Connect / settings popover:** six additional Europe-scoped elevation references use the exact original shadow values as fallbacks.
- **Order notifications:** rejected/uncertain notices are no longer evicted by the four-transient-notice cap, an important safety fix. The notice stack now fits narrow mobile viewports and scrolls when critical alerts accumulate. Europe-specific title status colours meet the stronger contrast palette while other themes retain the previous colours.
- Added Vitest token-definition, red/green invariance and chart-palette regression checks, plus a notification-store test that exercises 25 subsequent notifications without losing rejected/uncertain order alerts.
- Corrected the theme-evidence workflow to execute `europeTheme.test.ts`, the critical-notification store tests, a TypeScript/Vite production build and existing light/dark token tests.
- Extended the Playwright desktop/mobile contrast matrix with attached DOMContentLoaded, load-event and first-contentful-paint timing observations. The fixture stubs authentication/API and therefore **cannot certify field performance**.
- Fixed the repository-wide theme scanner's file-count semantics and added a full per-file KITE component inventory, including source files with zero matches; the scanner's generated output still requires execution on CI or a development host.
- Added executable contrast assertions for Europe NRML badges, warnings, success/rejection status chips and option-chain strike labels. Deterministic palette calculations gave **5.55:1 to 8.19:1** for these five combinations; actual DOM contrast still needs browser evidence.

Every UI replacement has the form `var(--kite-europe-..., ORIGINAL_VALUE)`. Thus the original literal remains the fallback in Light, Dark and Grey. The new variables exist only within the selector gated by **both** `data-workspace="kite"` and `data-appearance="europe"`.

## Source scan (not a computed-style audit)

Heuristic regex: `#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)`. A value inside a CSS variable fallback is still a literal, so raw matches intentionally do not decrease in this migration. Exactly **47** presentation references were added in 7 high-priority files.

| File | Raw colours before | Raw colours after | New scoped references |
| --- | ---: | ---: | ---: |
| InstrumentPane.tsx | 38 | 38 | 10 |
| OrderWindow.tsx | 8 | 8 | 8 |
| OrdersPane.tsx | 9 | 9 | 9 |
| PositionsPane.tsx | 8 | 8 | 8 |
| PortfolioPane.tsx | 8 | 8 | 8 |
| SterlingWatchList.tsx | 8 | 8 | 3 |
| EngineTerminal.tsx | 5 | 5 | 1 |
| **7-file subset total** | **84** | **84** | **47** |

**Deterministic fallback checkpoint (source only):** before the later canvas-palette and accessibility changes, all seven original component files were compared against the PR #330 merge baseline. After unwrapping each `var(--kite-europe-..., ORIGINAL_VALUE)` reference, all seven were byte-for-byte identical: **47/47** initial fallbacks were preserved. The subsequent chart override and label changes intentionally make the latest source *different* from that baseline. Their legacy palette and CSS fallbacks are retained, but byte-for-byte equivalence is no longer claimed for the entire current diff. This does not establish browser, accessibility or trading workflow correctness.

These counts are raw matches, not defects, test results or proof that every literal should be eliminated. In particular the large chart palette remains hardcoded by design pending visual/chart-library validation.

## Current acceptance evidence and uncompleted work

| Check | Status | Limitation |
| --- | --- | --- |
| KITE source changes committed | DONE | Review branch only; includes chart UI palette, persistent critical alerts and responsive notification stack |
| Legacy fallback for Light, Dark and Grey | SOURCE CONTRACT | Not yet screenshot-verified |
| Trading red/green token override absent | SOURCE CONTRACT + TEST AUTHORED | Vitest execution pending |
| CI/Vite/TypeScript build | NOT VERIFIED | Theme workflow configured to run Vite build, Europe palette and notification-store tests; execution still pending |
| Desktop and mobile screenshots, keyboard, screen reader | NOT VERIFIED | Needs browser/device execution |
| Complete component-by-component UI audit | INCOMPLETE | Seven high-priority residual files migrated here; remaining surfaces not exhaustively inspected |
| Terminal/chart data rendering | UNCHANGED | Visual library colour compatibility not independently validated |
| Real-device performance benchmark | NOT PERFORMED | No first-contentful-paint, FPS, memory, CPU, bundle measurement |
| Live localhost 5180 / Cloudflare / mobile SHA | NOT VERIFIED | GitHub commit alone cannot prove publisher availability |

The initial 20-file sample still has 116 literal-looking matches, and the seven files here keep their 84 matches because of deliberate backward-compatible fallbacks. Full inventory and computed-style certification remain open.

**Release decision:** no performance or device-certification claims. Merge/release only after check execution, especially chart/order-ticket accessibility and workspace isolation.
