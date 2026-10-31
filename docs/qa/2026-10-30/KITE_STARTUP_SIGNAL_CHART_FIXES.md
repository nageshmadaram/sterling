# KITE startup, signal interaction and chart recovery — 30 October 2026

## Scope and safety

Frontend presentation and navigation resilience only. No broker/order API, signal-generation strategy, execution authority, account session boundary or backend file is changed. KITE's original Zerodha brand tokens and financial red/green/orange colors remain untouched. No new signal-table background palette has been introduced.

## Source defects addressed

| Area | Reproduced source-level failure mechanism | Change |
| --- | --- | --- |
| Blank/locked KITE on entry | Optional KITE status, watchlist, engine, ticker and lazy section loads registered global startup pending; the HTML curtain covers/inerts the **entire** app | Keep authentication's pending gate, but show local skeletons/progress for optional panels, bounded to 300ms before surfacing the real pane |
| Blank while lazy section loads | Post-authorization KITE lazy chunks also registered the global curtain | Show an accessible local route/pane loading notice, not an app-wide mask |
| Sluggish signal updates | KITE motion MutationObserver synchronously read **offsetWidth for each inserted row**, forcing layout/reflow on busy data updates | Remove MutationObserver and per-row forced reflow; retain CSS-only hover/focus |
| Click chart/Buy/row | Nested interactive control pointer/keyboard events bubbled up to the row's expand handler | Restrict row toggle to its own surface and keyboard target; preserve each nested control's own action |
| Signal table over-coloring | Alternate, option leg, expanded and hovered rows used filled backgrounds, amplified by the Europe palette | Neutralize all signal **row** fills and retain thin separators, indentation and keyboard outlines. Preserve red/green trading values, status text and original broker action buttons |
| Chart render crash | A React chart rendering exception propagated out to the root error boundary | Add chart-local error boundary with retry; stop the switching loader upon a caught rendering error |
| Section chunk/render crash | Optional section failures propagated to the root boundary, replacing the workspace | Add section-local error boundary with Retry, Dashboard and safe reload for missing chunks |
| Main bundle never mounts | Prepaint spinner had no recovery text/action if JavaScript stalled | After 8 seconds show an informative recovery prompt, never force reload or bypass auth |

## Evidence, limitations and acceptance

- SOURCE REVIEW: Changes committed to review branch. Authentication still masks unverified sessions and existing broker permissions remain enforced.
- TESTS ADDED/UPDATED: chart and pane error-boundary tests; stalled-startup boundary tests; signal-row neutral-surface and nested chart-control tests.
- EXECUTION: A passing TypeScript/Vite build, Vitest, Playwright, real laptop and mobile/Cloudflare device checks are **not yet demonstrated** in this record. The above are code changes and test definitions, not field certification.
- PERFORMANCE: The per-row forced-layout path is removed by code inspection; quantitative long-task, FPS and input-latency improvements require browser traces.
- REQUIRED REAL-WORLD CHECKS: slow auth versus slow optional panels; chart switching and unavailable candle data; signal row / nested chart / order-button interaction; 100+ signal rows; no P&L or broker changes; mobile width 390 and desktop 1440; Cloudflare and port 5180 served release SHA; safe refresh and unsaved drafts.
- DEPLOYMENT: GitHub changes cannot operate the laptop's existing Cloudflare tunnel. Verify `/__sterling_web_health.release_commit` after host publication. Do not bypass the 2 GiB publisher disk reserve or restart the broker backend for a UI update.
