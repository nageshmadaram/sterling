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


## Product presentation contract — 7 November 2026

The independent app shell remains the only Stellar composition. Trading, Research and System groups are collapsible; System starts closed. The workspace chooser lives in the header. This pass extends the architecture into the domain-owned views. Ordinary themes retain their presentation.

| Reference mechanism | Sterling surfaces | Presentation contract |
| --- | --- | --- |
| Context header and segmented navigation | All KITE modules, order sections, Markets tools, settings | One page title; concise purpose; keyboard-operable sections; native controls with selected states |
| Metric strips | Positions, holdings, orders, funds | Derived solely from the existing snapshot; missing/error values explicit; units and scope stated |
| Hairline ledger tables | Positions, holdings, orders, GTT, SIP, alerts, bids, data | Shared density, sticky labels, tabular numbers, accessible actions, horizontally contained overflow |
| Split-pane surfaces | PCR, astrology, historical research, settings, administration | Consistent surfaces and gutters; retain functional chart/grid geometries; stack constrained columns on narrow viewports |
| State surfaces | Broker reads, module loading, empty and filtered results | Distinguish unavailable/loading from an observed empty result; provide existing retry/reset/navigation actions |
| Dialog and toolbar anatomy | Order entry/modification, baskets, notifications, account | Consistent fields, boundaries, action hierarchy, focus rings and viewport constraints; keep existing submit and confirmation guards |
| Media workspace | Echo and Space host and hosted discovery/player artifacts | Preserve persistent players, geographic discovery, queue/volume behavior and hosted-only command integration |
| Operational artifacts | To-do, pull requests, release history, Help | Dense legible filters, structured sections and disclosures; preserve real provenance and write permissions |

Implementation choices: preserve the stateful domain components and rebuild their presentation slots. A second router or data-query layer would risk drafts, authenticated state and mutation ownership. Use explicit component classes and shared primitives; do not infer application state by inspecting the DOM. New controls must invoke an existing owner or operate on the current local view. No decorative market values or inert product actions.

Verification requires regression coverage of filters and keyboard operation, unavailable data, theme isolation and trading mutations. Automated source/build checks cannot certify rendered visual quality. Browser verification is currently restricted and must remain explicitly unverified.


## Ledger interaction contract — 7 November 2026

Stellar position row actions use an anchored body portal, arrow/Home/End navigation, Escape and Tab dismissal, viewport clamping and explicit focus return. Polling may reposition the surface without resetting focused actions. Hidden or missing owners dismiss the menu; existing domain callbacks retain all order/basket/watchlist behavior.

Position details resolve the selected identity against the latest existing rows. Full-quote depth uses only the quote already fetched by the owner; absent/empty ladders, missing prices and failed refreshes are explicit. Quote confidence expires after 35 seconds while observed levels remain visible. Order modification drafts receive the current target’s limits without overwriting input. Transient position state clears across account/cache owners.

Analytics and display preferences share the Stellar focus-managed dialog frame. Native exchange/selection controls keep their own geometry; text-field styling excludes them. Mobile Back closes Stellar forms and details through the existing UI-layer stack. Classic frames and canonical submit/confirmation guards remain owned by their existing modules.
