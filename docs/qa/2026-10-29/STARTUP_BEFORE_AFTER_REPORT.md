# Sterling startup and workspace-switch report — 29 October 2026

## Outcome

**The phone user confirmed: “Full-page loader is gone.”** This follows the additional media-switch fix, tested using the Echo/Space text beside STERLING. The earlier phone observations were 3–4 seconds, then about two seconds with the full-page loader still visible.

The verified application shell now stays interactive during media preparation. Radio and TV retain their granted sandboxed player screens, prepare standby UI after the initial shell is ready, and pause inactive media. A slow first player open uses a small player-area indicator rather than covering the account header or rebuilding the entire shell. Authentication and permission checks remain protected.

**The universal one-to-two-second cold-start target is not fully met.** Public first downloads and an immediate first Radio choice can still exceed two seconds. The results below distinguish shell startup, first workspace opening, prepared switches and broadcaster playback; they are different measurements.

## Before / after — usable initial workspace

Controlled Chrome, 393×844 and 1440×900; actual disposable API/SQLite, +80ms per API call, external requests blocked. Each row has four observations: two fresh contexts, each followed by a warm reload. The old parser-blocking Telegram script was delayed 500ms before rejection in the baseline. This dependency penalty is part of the baseline, not a claim of equivalent public-network conditions.

| Platform | Workspace | Before median ms | Final median ms | Final max ms | Median reduction |
|---|---|---:|---:|---:|---:|
| Mobile | Radio | 2056 | 1122 | 1412 | 45.4% |
| Mobile | Tv | 1981 | 1230 | 1262 | 37.9% |
| Mobile | Administration | 1388 | 938 | 1030 | 32.4% |
| Mobile | Kite | 1484 | 1033 | 1134 | 30.4% |
| Desktop | Radio | 2028 | 1185 | 1262 | 41.6% |
| Desktop | Tv | 1912 | 1258 | 2056 | 34.2% |
| Desktop | Administration | 1396 | 969 | 1068 | 30.6% |
| Desktop | Kite | 1505 | 1054 | 1198 | 30.0% |

Final controlled batch: **32 starts; 31/32 within two seconds; maximum 2.056s**. Zero uncaught browser errors and horizontal overflow. One fresh `/auth/me` call per start and one persistent initial icon. Four samples per row do not establish a population P95 guarantee.

## Workspace switching — public origin

The before test recreated/downloaded a player document on every chooser switch. The final test uses the actual **Echo/Space/Kite header cycle**, including leaving and returning through Kite. Both use the public origin and actual authenticated media admission; external streams are blocked and other writes are blocked or preferences fulfilled locally. These are browser UI timings, not physical-phone audio/video timings.

| Viewport | Before switch range ms | Final prepared-media switch range ms | Documents across four media switches | Full-page masks |
|---|---:|---:|---:|---:|
| 393px | 1365–1889 | 64–93 | 5 → 2 | 0 |
| 1440px | 1445–1509 | 50–100 | 5 → 2 | 0 |

The browser test verifies the same iframe remains connected, inactive players are inert and paused, a controlled native radio tone stops when leaving, and mobile Back stays in the selected workspace. Revoked or hidden grants dispose cached media; Kite is never warmed as a hidden trading runtime. The phone user separately confirmed the full-page-loader fix, without supplying final millisecond timings.

## First opening and cold/repeat limits

First choice from a fresh home/chooser is clicked immediately, without waiting for background preparation:

| Viewport | Workspace | Click → usable player ms | Full-page masks |
|---|---|---:|---:|
| 393px | radio | 2885 | 0 |
| 393px | tv | 2374 | 0 |
| 1440px | radio | 2383 | 0 |
| 1440px | tv | 1874 | 0 |

Direct URL page loads, each workspace starting in a separate fresh browser context followed by one repeat:

| Viewport | Workspace | Fresh browser ms | Repeat ms |
|---|---|---:|---:|
| 393px | radio | 2806 | 1596 |
| 393px | tv | 3642 | 1696 |
| 1440px | radio | 3690 | 1781 |
| 1440px | tv | 2064 | 1399 |

All functional checks pass, but the cold budget remains open. Player dependency preloads reduce the sequential asset-download waterfall; retained frames eliminate that download from prepared return switches. A broadcaster can still buffer after the UI is usable. The earlier operator report of BBC Earth US 1080 starting in about two seconds and later unspecified 2–3-second media observations are retained as observations, not formal stream latency certification.

## What changed

| Area | Before | Current behavior |
|---|---|---|
| Startup presentation | Session → workspace → administration → settings → radio/TV loading cards | One icon while the initial verified UI is built; no changing branded loading text |
| Media navigation | Player destroyed on each workspace change | Owner-scoped, granted Radio/TV screens retained; inactive playback paused |
| Full-page curtain | Media initialization could re-cover the application | Initial-only media pending state; later preparation stays inside the player area |
| Downloads | Late-discovered player CSS/scripts add sequential waits | Explicit player-dependency preloads start together |
| Session | Repeated identity reads across gates | One fresh verified session reused by router and owner-aware preferences; expiry/revocation still fail closed |
| Preferences / media admission | Sequential operations after workspace mount | Verified preparation overlaps; token-keyed bounded media admission result consumed once |
| Trading bootstrap | Chart library/setup loaded for every workspace | Chart setup only in lazy Kite runtime |
| Fonts / Telegram | Many font families and parser-blocking Telegram dependency | Selected font after readiness; Telegram script async only for Telegram launches |
| Newer media changes | Concurrent development could regress exports or Back behavior | Latest programme-guide, Back-boundary and removal of automatic scroll-mini-player changes retained; exports regenerated |

No backend restart, order submission, broker-account mutation or push test was required. Prepared media documents remain in opaque-origin sandboxes; private data is not moved into persistent document caches.

## Verification

- **2,566 frontend tests passed across 286 files**, including startup curtain, both players, grants/revocation, preference isolation, mobile themes, current Back navigation and deterministic exports.
- **54 media browser journeys passed**, including controlled native playback, player controls, sheets, themes, EPG and current mobile scroll behavior.
- **35 backend access/visibility/CSP tests passed**.
- Production TypeScript/Vite build passed.
- Three real-browser security cases passed: pending Radio, pending Kite and rejected session; zero protected requests before fresh session verification.
- Final controlled startup batch and public header-cycle/first-open/direct-load receipts are retained with source hashes and a checksum manifest.
- Graph tooling was consulted first; its graph did not cover the startup React components, so source inspection and executable tests supplied the detailed impact checks.

The focused test failures encountered during integration were corrected: Back tests now assert inactive cached players are inert, mobile adapter fixtures declare the new host-activity state, and security assertions reflect the intentional removal of automatic scroll PiP. The final full suite above passes.

## Screen inventory and later redesign

There are **6 top-level containers per platform**: sign-in, chooser, Kite, Echo, Space and administration. Across both platforms this is 12 platform presentations, or six deduplicated containers.

The detailed task inventory counts **82 mobile views/panes, 82 desktop views/panes, 164 platform review targets, and 82 deduplicated functional views**. Desktop panes count even when co-located; filters, individual stations, theme variants, errors and browser-owned fullscreen are not extra task screens. Containers are not added again to the 82.

| Area | Mobile | Desktop |
|---|---:|---:|
| Shared | 5 | 5 |
| Kite pages | 10 | 10 |
| Kite settings | 18 | 18 |
| Kite Markets | 8 | 8 |
| Signal boards | 4 | 4 |
| Detail views | 6 | 6 |
| Task panels | 5 | 5 |
| Backtest results | 4 | 4 |
| Administration | 10 | 10 |
| Echo | 6 | 6 |
| Space | 6 | 6 |

[Screen-by-screen register](SCREEN_INVENTORY.md) · [Machine-readable register](SCREEN_INVENTORY.json) · [Execution bundle](../../evidence/2026-10-29/startup-refinement/README.md). The structural control inventory lists 173 interactive React artifacts, 776 JSX button sites, 341 inputs/selects/textareas, 16 forms and 25 static dialog sites; dynamic media controls are separate.

The complete granular UI/UX redesign is a **later TODO**, on `codex/uiux-end-to-end-revamp` from then-current main; that branch is not started here. It covers all 164 targets, shared tokens, typography, spacing, both themes, responsive layouts, roles/errors, overlays and per-screen visual evidence. This inventory is not a claim that the entire existing design has passed final visual certification. The retained Light-mode radio rail screenshot still shows a contrast/theme issue requiring that audit.

## Remaining acceptance

- Cold public initial-page and immediate first Radio opens still exceed the one-to-two-second target in some observations; continue profiling first-download dependencies and phone CPU/network separately.
- Physical-phone final media first-audible/first-frame and channel-switch samples need stream names, browser, network and repeated timings.
- Latest phone loader observation passes; no final phone timing distribution or video recording was supplied.
- Push delivery/navigation at the current origin remains deferred at the user’s request. Historical success on earlier origins is not current certification.
- Fresh successful Kite connection and full page-by-page physical-device certification are separate evidence gates, not inferred from this startup work.
