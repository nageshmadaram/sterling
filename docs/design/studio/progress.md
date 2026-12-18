# Studio implementation evidence

Branch: `feature/sterling-studio-ui`. Live To-do: `8dfc3e18e37f`.
Specification: `67e615134a6650f27cae0f779df86d43406e979b`, read all 1,584 lines; attachment comparison PASS.
Canonical main and baseline: `0f097cd541d72ac340cee9fc380b96e62441b013`; no intervening canonical changes at audit time.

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
