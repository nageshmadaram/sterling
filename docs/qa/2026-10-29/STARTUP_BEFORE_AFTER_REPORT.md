# Sterling startup performance report — 29 October 2026

## Result

The chain of session, workspace, settings, administration and media loading cards
has been replaced with one icon-only startup curtain. The actual UI mounts and
lays out behind it, then becomes interactive after its critical state is ready.
No branded steps or changing startup text are displayed. Fast starts under 150ms
skip the icon animation entirely. Authentication and workspace permissions are
still verified before protected workspaces mount.

The final controlled run recorded **32 starts**, every one below **2 seconds**;
maximum **1.626s**, with zero uncaught browser errors or horizontal overflow.
There is one persistent icon element, not one loader per stage. These numbers
are measured browser tests, not a promise that a failed server or arbitrarily
slow phone/network can finish in two seconds. Recovery/error UI remains available.

## Before vs after — time to usable initial workspace

All values are milliseconds. Four observations per row combine two fresh browser
contexts, each followed by a warm reload. Median and observed maximum are given;
a four-sample maximum is not a population P95 guarantee.

| Platform | Workspace | Before median | After median | After maximum | Improvement |
|---|---|---:|---:|---:|---:|
| Mobile 393×844 | Radio | 2056 | 1016 | 1244 | 50.6% |
| Mobile 393×844 | Tv | 1981 | 1371 | 1626 | 30.8% |
| Mobile 393×844 | Administration | 1388 | 915 | 953 | 34.0% |
| Mobile 393×844 | Kite | 1484 | 930 | 981 | 37.4% |
| Desktop 1440×900 | Radio | 2028 | 976 | 1026 | 51.9% |
| Desktop 1440×900 | Tv | 1912 | 1028 | 1069 | 46.2% |
| Desktop 1440×900 | Administration | 1396 | 910 | 942 | 34.8% |
| Desktop 1440×900 | Kite | 1505 | 923 | 989 | 38.7% |

### Cold / warm detail

“Cold” means a fresh browser context/cache, not a new Sterling account. Each
version uses the same persistent, disposable identity fixture during its run;
first-ever preference initialization is included when it occurs. The final
fixture runs the current merged API; the baseline used the earlier API before
independent Delisted/EPG additions. No synthetic response replaces auth or policy.

| Platform | Workspace | Mode | Before median ms | After median ms |
|---|---|---|---:|---:|
| 393px | Radio | cold | 2087 | 1122 |
| 393px | Radio | warm | 1960 | 977 |
| 393px | Tv | cold | 2071 | 1178 |
| 393px | Tv | warm | 1889 | 1533 |
| 393px | Administration | cold | 1427 | 942 |
| 393px | Administration | warm | 1360 | 885 |
| 393px | Kite | cold | 1466 | 975 |
| 393px | Kite | warm | 1500 | 890 |
| 1440px | Radio | cold | 2021 | 1008 |
| 1440px | Radio | warm | 2028 | 960 |
| 1440px | Tv | cold | 1937 | 1018 |
| 1440px | Tv | warm | 1889 | 1049 |
| 1440px | Administration | cold | 1448 | 941 |
| 1440px | Administration | warm | 1353 | 875 |
| 1440px | Kite | cold | 1571 | 974 |
| 1440px | Kite | warm | 1431 | 884 |

## What caused the delay, and what changed

| Area | Before | After |
|---|---|---|
| Session verification | 3 `/auth/me` calls for Kite/radio/TV; 2 for administration | 1 fresh call, reused by workspace policy and preferences |
| Loading screens | Media startup traversed 5 visible stage surfaces; admin also used separate capability/user loaders | 0 textual startup screens; one pre-paint icon |
| Code loading | Workspace chunk requested only after login and policy screens | Destination code preloads while session verification runs |
| Settings | Another identity request, then preference restoration | Owner-aware restore starts after the fresh identity reply; concurrent consumers share it |
| Media admission | Waited for preference gate, then requested media access | Access starts alongside preference restoration; same-user, short-lived result consumed once |
| Administration | Capabilities first; directory/inbox afterward | Server-authorized capabilities, directory and inbox requests overlap |
| Media reveal | Script `ready` could dismiss loading before saved settings and first layout | Separate source-validated `painted` handshake after hydration and two animation frames |
| Duplicate radio hydration | Frame load and script ready both reapplied settings | One hydration per frame revision |
| Telegram | Parser-blocking third-party script on ordinary browser visits | Async script only for Telegram launches |
| Fonts | Requested CSS for 14 families on every visit | Only a chosen remote family, after startup; local/system fonts avoid the request; optional font swap |
| Kite surfaces | Separate boot card, panel skeleton swaps and reveal fades | Shared curtain while initial real surfaces build; no panel reveal fade |
| Permissions/security | Separate verified permission checks | Fresh verified policy reused for 5s; normal periodic/reconnect checks and authoritative denials retained |
| Production CSP | Old hashes no longer matched the new bootstrap | Exact inline-script hash updated; no unsafe script execution allowance added |

Native media remains inside opaque-origin sandboxes. Early access is keyed to
the authenticated token, is not reused across users, and does not authorize
trading APIs. Revoked/expired sessions still unmount protected content. Stored
preferences remain owner-scoped, with queued saves and recovery intact. A late
script-ready signal cannot clear a failed player until its painted signal arrives.

The independently shipped Delisted, EPG, Queue/Guide/Wind down and latest spacing
changes were retained. Regression verification also restored Wind down's large
swipe dismissal using its current resize grip, and eliminated the temporary grey
play-control color fade during theme changes.

## Verification

- **2,540 frontend tests passed** across 283 files, including expiry/revocation,
  account isolation, preference ownership, startup handoff, CSP and exports.
- **50 media browser journeys passed**, including actual controlled native audio,
  keyboard controls, sheets, themes, queue navigation and retained newer features.
- **35 backend access/CSP tests passed**; no trading backend restart was needed.
- Production TypeScript/Vite build passed. Deterministic media exports passed.
- **64 controlled navigations**: 32 baseline + 32 final, mobile and desktop,
  fresh contexts and warm reloads. Final run: one session request per navigation,
  one icon element, no browser exceptions or horizontal overflow.
- Before/after screenshots, raw timing/resource receipts and logs:
  [execution bundle](../../evidence/2026-10-29/startup-refinement/README.md).

The measurement adds 80ms to API requests and blocks unrelated external network.
It deliberately adds 500ms before rejecting the old blocking Telegram script,
representing a slow third-party dependency; that is part of the measured before
cost. Warm reloads retain the app's browser cache but that blocked external
request is not cached. The result is a reproducible controlled comparison, not
real-phone, broadcaster playback, mobile-network or public-tunnel certification.
Live quotes, programme schedules and catalogues can still update after the shell
is usable; ordinary live-data updates are not additional startup screens.

## Screen count and later redesign

There are **6 top-level screens** on each platform: sign-in, chooser, Kite,
Echo, Space and administration. The [detailed task register](SCREEN_INVENTORY.md)
identifies **82 functional task views/panes per platform**, or **164 mobile +
desktop review targets**, with **82 functions in the deduplicated union**.
This count includes settings, signal boards, instrument panes and forms; it does
not count every station, user, filter value, theme or browser-owned fullscreen
window as a new screen. Basic/Pro currently resolve to the same Kite terminal.

The structural audit separately found 173 interactive React source artifacts,
776 JSX button sites, 341 input/select/textarea sites, 16 form sites and 25 static
React dialog sites. Each canonical media template adds controls and dynamic
sheets; standalone exports duplicate those interfaces and are not extra screens.
See `UI_CONTROL_INVENTORY.json` for the exact scope of those static counts.

The complete UI/UX upgrade is recorded as a **later TODO**, on a new branch from
then-current main (`codex/uiux-end-to-end-revamp`, create when work starts).
It covers all 164 platform targets, shared tokens, typography, spacing, responsive
layout, Light/Dark, accessibility, forms, overlays, permissions and error states,
with per-screen before/after evidence. Physical-phone media/push/Kite acceptance
remains a separate final check; the operator-deferred push tests are not resumed.
