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
| 3 | KITE panes | Pane header density, watchlist rows, signals board, empty and error states | Not started: needs rendered live or fixture data to verify; empty states were reviewed and left as they are |
| 4 | KITE tables | Orders, positions, holdings: tabular columns, sticky headers, row actions | Partly covered by the generic table rules (tabular figures, quiet header, row hover); not verified on real rows |
| 5 | Dialogs and forms | Order ticket, login, profile, appearance: one field rhythm, inline validation | Partly covered by the generic field rules (every control and state); order ticket and login not reviewed |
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
