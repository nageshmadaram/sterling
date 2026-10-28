# Sterling acceptance evidence — 29 October 2026

This bundle extends the 28 October register. It records executed checks, rather
than certifying unobserved devices or all third-party streams. Functional changes
are in `d8170ae8d`; published-history reconciliation is `5b2952f97`; automatic
update handling is `c22f0f7d7`. Browser verification and build typing fixes are in `d338780e9`. The final evidence commit contains only evidence and browser-harness refinements; application sources remain identical. Timestamps in JSON/logs are UTC; this work occurred
on 29 October in Asia/Kolkata.

## Implemented behavior

- Echo, Space and Kite names cycle through granted, visible workspaces, without
  a chevron. The unsolicited Kite connection badge and access-state arrow are
  removed. The account menu uses the member's profile image or initial.
- A transient policy poll failure retains the last verified workspace for up to
  60 seconds. A real 401/403 or grant revocation closes access. Media document
  credentials retry bounded network failures and timeouts with fresh signals.
- Both players use a database-backed **Stream health → Needs review** list.
  A failed play queues verification of all known sources. A working mirror
  restores availability; only definite failure of every source moves a stream
  to Needs review. Timeouts, rate limits and uncertain responses preserve status.
  HLS checks try alternative variants and prefer current live segments.
- A single worker uses one connection, five seconds between stations and a
  30-day schedule. Manual per-stream or whole-catalogue checks take priority.
  Manual move/restore is durable. Removed source entries retain history but leave
  active scans. Source uploads, storage and network reads are bounded; DNS and
  redirects cannot reach private addresses. Checks are transport verification,
  not proof of decoding on every device. The initial catalogue scan is gradual.
- The old temporary unavailable filter, Retry offline, search Play button,
  Share beside EPG and decorative radio spectrum are removed. TV discovery starts
  below the initial desktop watch viewport. Player controls, clipping, sheets and
  theme handling remain shared. The radio canvas switches immediately to Light
  so dark text does not sit over an interpolating dark background.
- Radio uses broadcaster/favicon metadata with bounded refresh/cache and neutral
  initials when a verified image is unavailable. Search tolerates spaces/typos.
- Admin uses a management rail, directory/detail workspace and mobile drill-in.
  User creation accepts workspace grants, visibility and settings permissions
  before first sign-in.
- Native playback shortcuts include F, K/Space, mute, volume, next/previous,
  captions, theatre and PiP. Seeking/rate shortcuts apply only where supported.
  The cursor hides after ten seconds of playback inactivity.
- Successful `main` builds are promoted atomically. [Local/public verification](published-release.json) confirms the automatic promotion of `d338780e9`. The new supervisor default
  fetches main every 15 seconds; the currently running older supervisor retains
  its existing cadence until its next ordinary restart. The gateway/tunnel is
  preserved. Open clients check their origin every ten seconds and reload when
  safely idle. Drafts, dialogs, playing media and pending API writes defer reload.
  Suspended probes retry and a per-target guard prevents reload loops. Existing
  tabs running the old watcher need one refresh to receive this updater.

## Executed results

| Check | Result / receipt |
|---|---|
| Full backend suite | **12,662 passed, 30 skipped** — [log](backend-suite.log). This run started before the final HLS/publisher refinements; the focused current-source run below covers them. |
| Current publisher, gateway, health and access tests | **170 passed** — [log](backend-publisher-health-tests.log). |
| Full updated frontend suite | **2,536 passed** — [log](frontend-suite.log). |
| TypeScript and Vite | Passed — [build](build.log). |
| Template/hook regression check | **48 passed** before automatic-update additions — [log](template-hook-tests.log). |
| All media browser journeys | **41 passed** — [log](media-browser-tests.log), [captures](media/). |
| Repeated radio sticky-control interaction | **10 consecutive passes** with the sheet opening animation settled before scrolling — [log](radio-sticky-repeat-tests.log). |
| Native fullscreen, keyboard scope and theme | [Browser log](keyboard-theme-browser.log). |
| Real health API / SQLite / worker path | [Receipt](stream-health/results.json): all failed mirrors checked, review survives reload, manual restore persists, successful recheck restores availability. Probe transport is synthetic and no public network is used. |
| User creation, initial access, visibility, settings grants and subsequent login | [Receipt](admin/admin-create-browser.json), including 16 admin section/theme/viewport checks. Disposable users and database; real API handlers and JWT. |
| Mobile and desktop automatic updates | [Receipt](automatic-updates/results.json): actual reloads at 393/1440 pixels, repeat-loop prevention, active native audio preserved, refresh after user pause. Release offer/audio/clock are controlled fixtures. |
| Page-by-page visual and geometry audit | **743 captures**, seven widths (320, 360, 390, 412, 600, 844, 1440), Light/Dark, no horizontal overflow or uncaught browser errors. [Phone](visual-mobile.json), [desktop](visual-desktop.json), [other widths](visual-other-widths.json), [captures](visual/). Layout audit preceded the automatic-update addition; update behavior has separate browser evidence. |
| Restart preflight | Broker flat, no pending orders, consistent database backup; [safe receipt](release-preflight.log). Backup is kept locally and excluded from Git. |
| Published mobile/desktop browser | [Public-origin smoke](published-browser.json): all three permitted workspace names cycle correctly, no stale version notice, no uncaught errors. |
| Running API | [Authenticated read-only checks](runtime-api.json): all member workspaces granted; both health endpoints respond with the 30-day interval. |
| Live Kite | [Read-only broker profile](kite-live-profile.json), with no order mutation. |

Controlled mobile-browser startup samples (10 each) are in
[timing-results.json](timing-results.json): radio median/P95 **69.1/221.9 ms**,
TV **238.1/262.7 ms**. TV measures the first decoded frame and radio the playing
event, using local generated media. These numbers do not measure a phone speaker,
a broadcaster, or mobile network latency. The operator reported approximately
2–3 seconds on the phone; separate named initial/switch samples remain unrecorded.

## Remaining device evidence

Phone push re-enrolment, delivery and exact signal-detail navigation remain
explicitly deferred at the operator's request. Current screenshots and browser
emulation do not replace physical phone rendering/audio checks. The operator
previously confirmed profile-picture saving. No new push was sent in this pass.
The complete live catalogue has not been certified playable on every device.

No sessions, credentials, push endpoints, databases or backup contents are included.
`SHA256SUMS` covers the retained evidence files, not unobserved behavior.
