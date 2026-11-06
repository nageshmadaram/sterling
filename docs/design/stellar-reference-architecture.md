# Stellar presentation architecture

Date: 6 November 2026. Reference inspected: https://investology.mrchartist.com/app/dashboard.
All five user-supplied screenshots inspected, including expanded/collapsed
navigation, dashboard, account menu, profile, preferences and command search.

## Observed pattern and Sterling mapping

| Reference pattern | Sterling composition |
| --- | --- |
| Single collapsible primary sidebar | Authorized Home, KITE, Echo, Space, Administration and grouped KITE workflows |
| Contextual command header | Workspace breadcrumb, command search, account and selected appearance |
| Status pills and time display | Verified session/feed state, data age and measured refresh time; unavailable means unknown |
| Segmented filter controls | Overview/worklist views, panel visibility and persisted compact/comfortable density |
| Main content with adjacent panels | Independent KITE canvas plus integrated watchlist/signals/terminal regions; no floating dock system |
| Profile summary with metric/readiness panels | Authenticated Sterling profile, appearance, security and sessions |
| Secondary settings rail and divided groups | Existing authorized configuration registry and account sections |
| Thin-bordered data panels | Shared module canvas, semantic metrics, dense tables, actual price/position indicators |
| Command search with list selection | Permission-filtered global navigation and existing safe actions; keyboard/focus management |
| Structured empty state | Clear unavailable/disconnected/loading states with working recovery actions |

## Architectural boundaries

Stellar and Stellar Dark select a separate React application shell. The ordinary
workspace header, old rail, SimpleTerminal, KiteLayout, dock grid, activity rail,
floating docks and footer navigation are not mounted in that branch. Base,
Europe and Magic themes retain their existing composition. The new stylesheet
is isolated by the active Stellar appearance and component roots.

WorkspaceRouter remains the sole authorization boundary. PreferenceGate,
MediaDeck continuity, ViewQueryProvider, KiteTab detail/order state, notification
handlers, session guards, settings draft guards and execution handlers remain
their existing owners. The new workspace receives their actual content and
callbacks; it must never duplicate or synthesize account or order state.

Use crisp light mineral surfaces and dark slate/obsidian surfaces, one-pixel
borders, a 4px spacing scale, 12px card radii, 8px controls and 150ms transitions.
Numerals use tabular figures and monospace; micro-labels use uppercase tracking.
Bullish/positive, bearish/risk and warning roles remain semantic, independent
of the neutral theme and navigation accent. Missing values never become zero.

## Verification contract

1. Selecting either Stellar variant changes the actual React hierarchy and
   never mounts `.term-root`, `.sterling-workspace-shell`, `.kw-pane`,
   `.kite-activity-rail` or legacy footer navigation.
2. Other themes restore their original hierarchy with no Stellar shell.
3. Authorization and visibility filter every navigation/command destination;
   denied routes do not mount protected data surfaces.
4. Command palette supports focus, Escape, arrows, Enter, empty search results
   and restoration to its trigger. Mobile sidebar traps focus and restores it.
5. Desktop, tablet and phone have bounded page geometry, reachable controls,
   readable tables and no horizontal document overflow.
6. Dashboard, telemetry and quantitative indicators use returned domain data;
   unknown, failed, stale and disconnected responses are explicit.
7. Actual test/build results and any unavailable checks are recorded separately
   from these proposed user checks. No live broker actions are part of QA.
