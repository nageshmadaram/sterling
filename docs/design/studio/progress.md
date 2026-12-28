# Studio implementation evidence

Branch: `feature/sterling-studio-ui`. Live To-do: `8dfc3e18e37f`.
Specification: `67e615134a6650f27cae0f779df86d43406e979b`, read all 1,584 lines; attachment comparison PASS.
Canonical main and baseline: `0f097cd541d72ac340cee9fc380b96e62441b013`; no intervening canonical changes at audit time.

Latest status — 18 December 2026: partial local implementation. The latest production build and 59 focused tests pass. Strategy/history and instrument-owner continuity, guarded global Undo and protected playback have bounded browser evidence. Settings desktop/phone and global Undo browser checks pass; fresh media captures are under review. Strict visual alignment remains FAIL. The checkpoint sections below are historical records; later entries supersede their earlier remaining-work statements.

The ledger is a candidate inventory, not a completeness claim. Static import traversal includes conditional and type-only edges. Runtime permissions, enabled boards, portal controls and protected documents require independent browser evidence. Held components remain BLOCKED, explicit archive owners EXCLUDED.

Phase 00: inventory generated (383 TSX owners, 357 candidate reachable; 59 specification screen schedules). Runtime audit NOT RUN. No strategy activation, orders, merge or deployment.
Phase 01: baseline production build PASS; UI inventory PASS (666 artifacts, 1,304 buttons, 48 forms, 585 inputs, 31 dialogs). Initial browser launch BLOCKED because configured `/usr/bin/chromium` does not exist; retry using installed Chrome.
Phases 02–22: implementation and partial validation in progress; see dated checkpoints below. They are not certified complete.

## Verification

1. Run `python3 scripts/ui/studio_inventory.py` from the checkout and inspect `implementation-ledger.json` and `audit.json`.
2. Run `npm run build` and `npm run ui:inventory` from `frontend`.
3. Use intercepted fixtures for browser verification; never submit real transactions.

No user-facing application changes in the audit commit. Build artifacts and browser evidence remain local until reviewed. The full redesign remains in progress.

## Preview parity checkpoint

Owner supplied commit `7c29ca1587daf1a22d504f0011d066d26df3ccca` cherry-picked as `19ca10755`. All uncommitted work was stashed including untracked files and restored successfully with no conflicts. All five reference files read completely. The reference is used only as test input; no prototype data or handlers are shipped.

Implemented locally: independent edition store and selector, draft/order/pending-write guards, local identity scoping, cross-tab prompts, session-only fallback, isolated workbench preferences, scoped tokens/primitives, protected media appearance messages, and ArcOverview metric cards bound to existing broker observations. Existing chart component remains at its original React position. Open position P&L retains its true label; it is not relabelled as day P&L. Missing values remain unavailable.

Validation: production build PASS; 15 edition/picker unit tests PASS. Supplied comparison helper executed at ARC 390×844, 768×1024 and 1440×900; visual parity FAIL. First screenshot inspection exposed overlapping legacy controls under broad reference selectors; removed the shell-wide scope and isolated the unconverted chart regions before repeating. No approved baselines changed.

Remaining work: PreviewLayout shell is not yet wired, SpaceDiscovery and EchoDiscovery are not integrated into private documents, full strategy/archive eligibility isolation and per-control coverage remain NOT RUN. Current/Studio lifecycle browser regression, media playback continuity, comprehensive accessibility and performance evidence remain NOT RUN. Do not claim complete implementation or reviewed alignment. The server SessionPolicy currently supplies no verified tenant identity; such sessions keep selection in memory, as specified. No invented tenant or backend DTO was introduced.

Reproduce: `npm run build`; `npx vitest run src/studio`; `npx playwright test -c playwright.studio.config.ts` from frontend. Comparisons and paired screenshots: `frontend/test-results/studio-parity`. Browser config explicitly uses installed `/usr/bin/google-chrome`. Live To-do remains in_progress. No merge or deployment.

## Stable shell and media continuity checkpoint

The supplied PreviewHeader, PreviewNavigation and PreviewDock now drive real authorized workspace navigation. A stable layout wrapper retains the stage and its chart/player owners across editions. Studio uses the reference rail/header/dock geometry and bypasses legacy viewport fitting without changing saved Current scale. Workspace view controls remain reachable in a disclosure. Signals and Watchlist are actual full-task destinations. Current keeps its existing chrome.

Private media styles now use the reference palette and discovery-rail proportions against existing content. TV hydration race corrected: install appearance listener before the initial ready handshake. Deterministic protected-document tests PASS for both TV and radio through 20 edition messages with original engine node retained. This is DOM lifecycle evidence, not proof of uninterrupted decoding of external live streams.

VECTOR and Archived Strategies launch controls are removed from Studio shared hosts; saved selection is retained with a Current switch instead of mounting the excluded component. The four explicit archived component files remain unchanged.

Validation: production build PASS; 30 focused unit/regression tests PASS (edition, picker, retired navigation, retired journal, unsaved drafts); chart-owner Current → Studio → Current browser test PASS. Strict ARC visual comparison remains FAIL. Differences include actual-data text widths, legacy chart typography/geometry and incomplete screen composition. No synthetic data was introduced to satisfy comparison. Media visual parity and comprehensive permission/state coverage remain NOT RUN.

## Real workspace composition, cards and overlay checkpoint — 18 December 2026

ARC now composes the existing mounted history, Watchlist and strategy owners into the preview dashboard grid. CSS subgrid changes placement without duplicating owners or subscriptions. Native Watchlist rows use reference icon/name geometry and an explicit quote-details button. Narrow strategy rows use source-backed cards with entry, stop, target, trail, quote age, source time and separate recorded exit/rule progress. Original chart/detail/trading callbacks and expanded content owners remain in place; excluded strategy identities retain their existing renderer outside eligible shared hosts.

Space's cinematic feature and artwork rails read the actual channel catalog. Echo's feature pair, artwork and persistent transport read its actual station catalog. The existing protected documents retain engine elements, queues, delegated actions and hydration/security checks. New bounded navigation intents reuse existing handlers. Mobile host navigation replaces duplicate inner docks. A validated appearance-only layout width prevents an iframe from applying a second narrower breakpoint. Current appearance is restored separately. No preview data, prototype runtime or simulated order/media handlers were added to the application.

The real broker/feed/market/routing pulse has a Studio destination. Studio's inset uses the supplied broker opening balance with its accurate label; it no longer infers and labels a total balance. Shared confirmations, trade dialogs, profile, replay, notification sheets, order ticket, action menus, command palette and media search receive owned presentation scope. Header clearance measures the preview header. Evidence charts repaint options in place and restore captured Current appearance; series calculations, datasets and visible ranges are not changed by this presentation adapter.

Validation: production build PASS. Focused suite 155 PASS (17 files), including source-card semantics, owner retention, broker balance semantics, chart option restoration, media commands and Watchlist regression. Expanded Stellar suite 239 PASS and one classic-markup assertion FAIL; the identical failure reproduces on untouched canonical baseline (16 PASS/1 FAIL). Order ticket handoff/paper-variety regressions 10 PASS. Earlier broad strategy suite 740 PASS/1 baseline failure and profile-media 6 PASS/3 baseline failures remain disclosed. These numbers are overlapping suites, not a summed pass count.

Browser evidence at this checkpoint: Watchlist query and chart period retention plus notification-sheet bounds, focus and Escape PASS at 390 and 1440. Chart-owner edition round trip and broker/routing pulse visibility PASS. Supplied strict workspace comparisons run at 390×844, 768×1024 and 1440×900: all nine FAIL. Paired screenshots were inspected and corrected repeatedly, including clipped iframe height, duplicate mobile docks, legacy cinematic radio layout, palette specificity and breakpoint inheritance. Remaining reported differences include text-dependent intrinsic widths, real catalog cardinality, subgrid computed serialization, media frame/player geometry and incomplete presentation details. The helper and reference baselines remain unchanged; no reviewed-parity claim is made.

Both protected players PASS advancing local-media playback through 20 edition transitions with original engine node/source, volume, mute and playback state retained and no extra load/emptied/abort/pause/waiting/stalled events. Malformed layout width is rejected without blocking subsequent valid revisions. External live broadcasts and real trading were not exercised.

Outstanding: full active screen/state and permission coverage, exact visual alignment, strategy eligibility for account-specific configurations, comprehensive accessibility and performance. Source audit also identifies a Classic-interface Studio content integration gap: the shared shell/media can opt in, but the existing Classic ARC content/layout owner still needs a stable presentation adapter. Do not replace this with an edition-keyed owner remount or claim Classic coverage from New-interface evidence. SessionPolicy still has no verified tenant identity, so actual edition persistence remains session-only.

Delivery: local branch in progress; no PR, merge, production deployment, live trading or strategy configuration changes. Live To-do remains in_progress. Evidence directories: frontend/test-results/studio-parity, studio-interactions and media. Latest menu/ticket refinements have build/unit evidence; the next traversal will cover active trading routes and their overlays.

## Native ledgers and Classic workspace checkpoint — 18 December 2026

Studio now presents the mounted Classic workspace owners through an edition-scoped adapter, without selecting a different layout component. Default phone and desktop paths retain the original market chart and Watchlist input nodes, query text, Current appearance and saved dock arrangement. This closes the previously identified default-layout gap; focused, minimized, fullscreen and replay combinations still require separate traversal.

Native Positions, Orders and Holdings now use the preview's paper cards, metric colors, typography, pill controls and phone card geometry. Source selection, sorting, partial fills, order history, details and trading callbacks remain in their owners. Holdings distinguishes missing broker fields from observed zero values in Studio, including totals; Current rendering and business calculations retain their existing path. Applying an edition waits for pending Current preference saves. Shared profile presentation now works in Classic Studio. The Positions phone scan found and corrected summary-list markup, link contrast, closed-row contrast and basket accessible-name issues.

Archived strategy identities are excluded at shared board and detail admission points in Studio, including child legs; the original records return in Current and real position origins remain visible. The explicit archived component files remain unchanged. The chart inspector retains its existing source owner beside Signals or Watchlist; the history plot supports keyboard value inspection without changing the selected period. Studio strategy tabs use readable pills with live engine indicators and counts. No strategy rules or automation configuration were changed.

Additional navigation and media refinements are under rendered verification: Studio task ordering and workspace switch order now follow the reference, and Space's original quick-channel buttons use catalog artwork cards. These are presentation changes over existing authorized destinations and channel handlers. Strict visual parity is still incomplete. The supplied comparison helper and reference remain unchanged. All-screen and all-state coverage, comprehensive accessibility, permission permutations and performance remain outstanding. Local work only; no merge, deployment or live transaction.

The strategy workspace now shows its already-mounted market history beside the board before a row is selected. Choosing Chart uses the existing instrument owner. Four browser cases PASS for New/Classic at 390 and 1440: initial history node retained, source card fields present, loaded chart with bars and canvas, side-by-side desktop placement, and the instrument canvas retained through Current → Studio. No additional chart dataset or subscription owner was introduced.

Undo now belongs to the account-scoped edition state and survives closing Appearance. It expires after eight seconds, pauses on hover/focus, clears on account changes and follows the same draft, order, queued-preference and pending-write guards. Browser evidence PASS for the phone toast bounds and chart owner retention after Undo. Focused unit suite PASS: 54 tests across 10 files, including expiry, focus pause, guarded Undo, account isolation, restricted navigation and archived-source detail admission. Broader transaction-markup suite still has the previously reproduced baseline failure; it is not reported green.

Space's existing quick catalog buttons now form an artwork rail. Scoped selectors correct Current theme gradients and artwork-tinted player backgrounds that previously outranked the Studio palette. Phone media documents can span the viewport for their fixed native transport while discovery retains its gutters. Both protected players PASS the final local-media continuity check through 20 edition transitions each. This remains isolated local decoding evidence, not external stream reliability or production acceptance.

Settings now retains its native capability-filtered sections, selected editor and unsaved-draft behavior in a horizontal desktop section strip or phone selector, with a paper editor card. Additional rendered checks and final paired captures are in progress. All nine strict home comparisons still FAIL; recent corrected media colors do not establish reviewed visual alignment. There is no completion, accessibility-wide or performance certification.

Latest validation: Settings New/Classic at 390 and 1440 plus global phone Undo PASS (five browser cases). The queued-write readiness regression is corrected by observing the existing API pending-write counter; request results and write-settled behavior are unchanged. Expanded unit run: 90 PASS/11 known baseline failures across 18 files. All 11 failures are AccountMenu.magic assertions reproduced on untouched canonical baseline. The focused Studio/owner group is 57 PASS across 11 files, including overlapping-write observation and observer-failure isolation; the six API regression files pass. Studio media header map/search controls are checked against header bounds. Fresh strict captures remain in progress.


## Native state review and guarded sheets — 22 December 2026

Current checkpoint: build PASS; focused Studio/owner suite 59 PASS across 12 files. The earlier expanded API suite recorded 90 PASS/11 baseline-reproduced AccountMenu failures; those overlapping suite totals are not added together. Current's native backdrop behavior remains covered separately from Studio's protected trade-draft behavior.

The latest native order editor captures retain the original quantity restriction, partial-fill state, price fields, live-account message and disabled action. Studio's phone editor now uses the full viewport width, 28px top corners, 12px field corners, readable type and pill actions. Current styling remains separate. Studio backdrop presses retain the trade draft; explicit Cancel and keyboard cancellation remain with the existing owner. Four rendered New/Classic cases PASS at 390 and 1440, including zero order writes.

Echo's source quick stations now use artwork cards, following its real catalog feature pair. The phone home gives priority to those features; native exploration and category capabilities remain available through map/search and Bands & languages. The native shortcut/Explore regression PASS retains station selection and the protected audio engine through Current restoration. The final isolated playback check PASS for both players through twenty edition messages each, with local decoding advancing. No prototype catalog or runtime was added to production code.

The final comparison review found an important tooling limitation: desktop prewarming retains a correctly inert inactive media workspace before the active one in DOM order. The supplied helper's common querySelector can read that hidden main. The test now selects the active heading for idle-state interaction and attaches active-workspace geometry separately. The supplied helper and approved source remain unchanged; its raw FAIL reports are preserved. This does not establish reviewed parity or waive remaining visual differences.

Paired native Orders, Holdings, Settings, strategy/history and order-editor captures supplement all nine home comparisons at matching viewport dimensions. The prototype Preview order is the visual reference for native Modify geometry; actual fields and safeguards are preserved. Native position-detail variants are recorded without claiming an exact corresponding prototype state.

Delivery remains a local branch in progress. All-screen/state, Classic focused/fullscreen/replay, comprehensive permission/accessibility and performance coverage remain incomplete. No live trading, strategy configuration changes, merge or production deployment.
