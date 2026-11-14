# Meridian redesign plan

Scope agreed with the owner: presentation and navigation only. No change to
domain hooks, API calls, orders, risk logic or any invariant in `CLAUDE.md`.
Every phase ships behind the Meridian theme, so Light, Dark, Magic, Stellar and
Europe keep working. Each phase is its own small PR with unit, build and
Playwright theme-contrast evidence.

## Rules for every phase
- The working content is first on the page. Decoration is removed, not restyled.
- One action colour. Trading colours and Kite orange are never changed.
- No gradients, glow, lift, nested cards or icon tiles (`npm run ui:meridian`).
- Copy is plain and specific (SlopMonster 5/5).
- CSS first. Touch TSX only to add a stable class or label, never a handler.

## Phases
| Phase | Surface | Change | Status |
|---|---|---|---|
| 1 | Home hub | Launcher list: name, purpose, one action per row; 3D art removed | Done (this PR) |
| 1 | Administration | Overview strip, compact access note, tier filters as one row; layers illustration removed | Done (this PR) |
| 2 | Shared shell | Account menu: Meridian accent for selected states in every workspace, theme chips as a two-column grid. Header was already flat. The command palette exists only in the Stellar layout, so it is out of scope here | Done (this PR) |
| 3 | KITE panes | Pane header density, watchlist rows, signals board, empty and error states | Done. Reviewed with synthetic data: Dashboard, Orders, Holdings, Positions, PCR and all four Signals boards (SuperTrend, Gamma Unwind, Snapback, EMA Trend). Fixed: SuperTrend header text drawn over the status chip; the EMA Trend paper-operations panel (unstyled buttons, plain text warnings) redesigned with theme-safe tokens; Snapback safety notices in pale amber at 2:1 now use the warn ink. Gamma Unwind needed no change |
| 4 | KITE tables | Orders, positions, holdings: tabular columns, sticky headers, row actions | Done for Positions and Orders: in a pane under 600 px wide the minor columns are hidden (Positions keeps Instrument, Qty, P&L, Chg.; Orders keeps Type, Instrument, Qty, Status), switchable in Settings. Orders Modify and Cancel still need a short sideways scroll in a 283 px pane. Holdings not changed |
| 5 | Dialogs and forms | Order ticket, login, profile, appearance: one field rhythm, inline validation | Partly done: generic field rules plus a fix for the holdings search icon overlapping its placeholder. Order ticket and login dialogs not reviewed |
| 6 | TV and Radio shells | Toolbar and library chrome only; player documents untouched | Reviewed at 390 px with a fixture player; no change needed |
| 7 | Mobile | 390 px pass on every surface; footer navigation and sheets | Done for the five routes with fixture data: no horizontal overflow; header workspace name now truncates with an ellipsis |

## Not in scope
Backend, broker integration, strategy engines, chart engine internals, and the
media players' own documents. Anything that changes what an order, signal or
limit does needs a separate request.

## Checks per phase
1. `npx vitest run` for touched areas, `tsc --noEmit`, `npm run build`.
2. `playwright test -c playwright.stellar.config.ts theme-contrast -g "theme meridian"` (rebuild `dist` first: the harness serves the built app).
3. Screenshots at 1440 and 390 px in both variants, reviewed by a person.
4. `npm run ui:meridian`.

## How KITE was checked with data
`frontend/e2e/fixtures/stellarFixture.ts` holds synthetic holdings, positions, margins, quotes and
candles. Copy `e2e/theme-contrast.spec.ts`, answer `/api/v1/kite/*` GETs from `stellarFixtureData`
(add a few orders), switch tabs, then screenshot and run `auditVisibleThemeContrast` on each tab.
Rebuild `dist` first. Contrast findings that remain are Kite's own red, orange and blue, which a
theme must not change (the same findings appear in Light and Magic).

## User options (added after phase 3)
Density, Home layout and Colour live under Settings > Themes & appearance > Meridian. See
`frontend/DESIGN.md`. They are stored as `meridianDensity`, `meridianHome`, `meridianAccent`, `meridianTables` and `meridianTrading`
in `sterling_appearance_v1`; packages saved earlier load with the defaults.

## Trading colours and the order ticket
The order ticket is a Kite identity surface (Buy blue, Sell orange) and its contrast findings are
identical in plain Light, so Meridian leaves it alone. The remaining contrast findings in KITE came
from Kite's own red, orange and blue. Settings > Meridian > Trading colours > Higher contrast keeps
each hue and changes the shade; with it on, the synthetic-data audit of Dashboard, Orders, Holdings
and Positions reports no findings in either variant (classic: 3 to 6 per tab in light, 2 in dark).
Not changed: the order ticket's duplicated "limited to NFO/BFO options" notice, which is product copy.

## Reviewed with data, no change needed
- Holdings: three columns at pane width, totals aligned, search icon fixed earlier. No remaining findings with Higher contrast on.
- PCR: layout is sound. With Higher contrast on it has one finding, the selected "OI" tab label, which uses Kite's brand orange (an identity colour that option leaves alone).

## Signals boards: what the fixtures were
Gamma Unwind used the builders from its own test file. EMA Trend and Snapback were built from their
TypeScript types (`types/emaTrend.ts`, `hooks/useSnapback.ts`). Plain amber text (`k.amber`) is still
used in other files. GammaMoveBoard's nine text uses (scan issue, loss streak, risk notes, tier labels,
history banner) now use the shared `WARN_INK` in `board/warnInk.ts`. OrderWindow needed nothing: its five
uses are a badge fill, tinted backgrounds that already pair with warn-ink text, and a checkbox accent.
The rest were reviewed one by one. Where amber is a fill, a dot or a border it stays (EngineToolbar's
state dot, the amber tints and borders everywhere, OrderWindow's badge and checkbox). Where it is text on
the page or on its own amber tint it now uses the warn ink: the entry-decision chip and note, signal and
detail-pane status pills and origin flags, the estimate mark, the TSL value, the Navigator eligibility value,
the OI "sample" chip, terminal WARN lines, the risk-reward ratio and the replay banner. `inkOf()` in
`board/warnInk.ts` swaps only the plain amber, so green, red and blue text are untouched.

## Found, not fixed
The "ALGO BLOCKED" chip on a SuperTrend row (from PR #656) is clipped to "AL" in a default-width Signals
dock, because several fixed-width pills follow the instrument name in a fixed-width track. The tooltip and
the detail pane still give the reason. A real fix changes the chip copy or the row track, so it is left for
the owner of that feature.

## Gaps closed in the last pass
- **Chip clipping:** the "ALGO BLOCKED" chip is no longer clipped. The instrument cell content is bounded by the cell and wraps, so the contract name keeps its width and the ALGO pill and outcome chip drop to a second line only when they do not fit.
- **Sign-in follows the theme:** the saved appearance was applied only after sign-in (by `WorkspaceRouter`), so the sign-in, authenticator and backup-code screens ignored every preset, not only Meridian. `LoginGate` now applies it for every phase except `ready`. Meridian also uses its own focus colour on those fields.
- **Higher contrast and the brand orange:** the option now covers `--k-brand` and `--k-kite-orange` in light mode (PCR's selected tab was the one remaining finding). With it on, every KITE tab audits clean in both variants.

## Still open, and why
- Orders Modify and Cancel need a short sideways scroll in a 283 px pane. Status already fits; the pane is simply narrower than the five columns plus two actions.
- Real broker data, the TV and Radio player documents, and states the fixtures cannot reach (OI sample chip, terminal WARN lines, risk-reward colour) were not verified.
- Deployment: the frontend publisher on the operator host builds from main and is likely blocked by the backend change in PR #656 until the backend is rolled out.
