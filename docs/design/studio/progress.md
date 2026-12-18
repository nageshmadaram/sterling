# Studio implementation evidence

Branch: `feature/sterling-studio-ui`. Live To-do: `8dfc3e18e37f`.
Specification: `67e615134a6650f27cae0f779df86d43406e979b`, read all 1,584 lines; attachment comparison PASS.
Canonical main and baseline: `0f097cd541d72ac340cee9fc380b96e62441b013`; no intervening canonical changes at audit time.

The ledger is a candidate inventory, not a completeness claim. Static import traversal includes conditional and type-only edges. Runtime permissions, enabled boards, portal controls and protected documents require independent browser evidence. Held components remain BLOCKED, explicit archive owners EXCLUDED.

Phase 00: inventory generated (383 TSX owners, 357 candidate reachable; 59 specification screen schedules). Runtime audit NOT RUN. No strategy activation, orders, merge or deployment.
Phase 01: baseline production build PASS; UI inventory PASS (666 artifacts, 1,304 buttons, 48 forms, 585 inputs, 31 dialogs). Initial browser launch BLOCKED because configured `/usr/bin/chromium` does not exist; retry using installed Chrome.
Phases 02–22: NOT RUN.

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
