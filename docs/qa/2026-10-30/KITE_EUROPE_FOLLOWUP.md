# KITE Europe: source-level follow-up and acceptance register

Date: 2026-10-30
Baseline: `efa3779b240e4fd649b232b0c7f2c748fe8c27b8` (merged PR #330).
Branch: `feature/kite-europe-hardcoded-ui-followup-20261030`.
Scope: KITE-only presentation; no changes to TV, Radio, Kite execution, strategies, order routing, broker writes or page layout.

## Implemented in this branch

- **Option chain:** selection tabs/expiries, muted row overlays, ATM strike contrast and dropdown/toolbar elevations use KITE-Europe presentation tokens. Original candlestick indicator palettes and trading call/put bar colours are unchanged because the chart rendering contract has not been verified.
- **Order ticket:** search/switch affordances, modal/backdrop surfaces and overlay elevations use KITE-Europe tokens; order calculations, state, confirmation and broker submission are unchanged.
- **Orders:** completion, pending, cancellation and rejection background tints and the buy/sell badges use appropriate Europe status backgrounds without changing the data-derived green/red foreground semantics.
- **Positions/Portfolio:** neutral borders, selected row, MIS/NRML badges, shadows and unsettled-holdings warning use Europe presentation values; P&L sign colours are preserved.
- **Watchlist:** selection hover and floating menu shadows use Europe tokens while existing search, sort and data access remain unchanged.
- **Engine terminal:** only the *light* terminal header text can inherit Europe foreground. Independent dark console and log colour modes are untouched.
- Added a Vitest token-definition and red/green invariance regression check.
- Corrected the theme-evidence workflow to execute `europeTheme.test.ts` along with existing light/dark token tests.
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

**Deterministic legacy-equivalence check (source only):** all seven edited component files were compared against the exact pre-change PR #330 merge baseline. After unwrapping each `var(--kite-europe-..., ORIGINAL_VALUE)` reference with a parenthesis-aware parser, each file was byte-for-byte identical to its baseline. All **47/47** new references preserve their original literal fallbacks. This is not a browser rendering, accessibility or trading workflow result.

These counts are raw matches, not defects, test results or proof that every literal should be eliminated. In particular the large chart palette remains hardcoded by design pending visual/chart-library validation.

## Current acceptance evidence and uncompleted work

| Check | Status | Limitation |
| --- | --- | --- |
| KITE source changes committed | DONE | Review branch only |
| Legacy fallback for Light, Dark and Grey | SOURCE CONTRACT | Not yet screenshot-verified |
| Trading red/green token override absent | SOURCE CONTRACT + TEST AUTHORED | Vitest execution pending |
| CI/Vite/TypeScript build | NOT VERIFIED | Europe unit test is now included in the theme workflow; execution still pending |
| Desktop and mobile screenshots, keyboard, screen reader | NOT VERIFIED | Needs browser/device execution |
| Complete component-by-component UI audit | INCOMPLETE | Seven high-priority residual files migrated here; remaining surfaces not exhaustively inspected |
| Terminal/chart data rendering | UNCHANGED | Visual library colour compatibility not independently validated |
| Real-device performance benchmark | NOT PERFORMED | No first-contentful-paint, FPS, memory, CPU, bundle measurement |
| Live localhost 5180 / Cloudflare / mobile SHA | NOT VERIFIED | GitHub commit alone cannot prove publisher availability |

The initial 20-file sample still has 116 literal-looking matches, and the seven files here keep their 84 matches because of deliberate backward-compatible fallbacks. Full inventory and computed-style certification remain open.

**Release decision:** no performance or device-certification claims. Merge/release only after check execution, especially chart/order-ticket accessibility and workspace isolation.
