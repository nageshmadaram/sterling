# Space TV and Echo Radio — granular Copilot-inspired UI review

Date: 2026-10-30
Branch: `design/app-wide-copilot-integration-20261030`
PR: [#324](https://github.com/nageshmadaram/sterling/pull/324)

## What actually changed

- `frontend/media/experience.css`: added explicit section, row, tab, player-panel, guide, Queue, delisting and diagnostic-dialog styling. Uses existing media theme color tokens and current active-state attributes.
- `frontend/e2e/media/spotify.spec.ts`: two Playwright assertions added for actual sandboxed player content: TV selected state + guide/Queue borders; Radio category active state and mobile chip dimensions.
- No changes to catalogue filtering algorithms, radio playback, streaming retries, EPG request/response logic, video geometry, fullscreen, PiP, gesture handling or backend.
- **Code changes committed; test execution and real-phone acceptance are pending.**

## Space TV artifact register

| Artifact / state | Code selector or fixture | Design change | Verification required | Status |
|---|---|---|---|---|
| Navigation tabs (All, Telugu, Browse, Following) | `.tm-tabs button[aria-pressed]` | Explicit selection underline, focus, 8px+ radius | Click each, ensure one selected and correct content | Implemented in CSS, not run |
| Secondary filter tabs | `.tm-context button` | Matching hover/focus/selection | Category counts and mobile horizontal scroll | Implemented in CSS, not run |
| Mobile bottom navigation | `#tv-mobile-nav [aria-current]` | Previous shared focus/selected-state treatment | No tab overlap, safe-area spacing, back navigation | Not tested |
| Now Playing surface | `#tv-now-playing` | Preserve player geometry; unify information card borders | Portrait/landscape video dimensions, buttons clickable | Not tested |
| Programme Guide section | `.media-programme-section` | Stable rounded panel, stronger section title hierarchy | Appears above About, no modal or freeze | Implemented in CSS, not run |
| Programme items | `.media-inline-programme` | Bounded rows and current-show indicator | Live vs upcoming, long names, time zones | Implemented in CSS, not run |
| Guide retry/more actions | `[data-guide-retry]`, `[data-guide-more]` | Consistent bordered buttons and focus ring | EPG failure, retry, subsequent recovery | Implemented in CSS, not run |
| About this channel | `.media-about` | Shared heading divider | Correct channel metadata and no delist duplication | Implemented in CSS, not run |
| Delist / restore button | `[data-about-delist]` | Consistent button geometry and pressed-state cue | Confirm, notification, restore, busy state, no stale toggle | Implemented in CSS, not run |
| Queue launcher / drawer | `[data-tm-action="queue"]` / `#tm-queue-items` | Matching queue row separator and focus | Open/close, next/previous, explicit queue selection | Implemented in CSS, not run |
| Video PiP | `[data-tm-action="pip"]` | Unchanged functionality | Play/Pause, native PiP, restore while switching channel | Not tested |
| Settings & stream diagnostics | `.stream-health-dialog` | Consistent tab border and selection | Modal focus, tabs, unavailable streams, retry | Implemented in CSS, not run |

## Echo Radio artifact register

| Artifact / state | Code selector or fixture | Design change | Verification required | Status |
|---|---|---|---|---|
| Main/quick category chips | `.radio-all-chip[aria-pressed]` | Matching selected-state and focus treatment | All, Telugu, Shortwave, Akashvani and return Home | Implemented in CSS, not run |
| Radio collections | `#sp-recents-section`, `#sp-collections` | Existing shared browse card surfaces | Empty, loaded and search states; no accidental hiding | Shared layer only, not tested |
| Search suggestions | `.radio-search-suggestions` | Existing shared border, radius, focus | Typing, Enter selection, dismissal, recent searches | Shared layer only, not tested |
| Now Playing details | `#mobile-player-sheet` | Reused panel and heading geometry | Album artwork, station metadata, no scroll mini-player | Implemented in CSS, not run |
| Queue / Up Next | `.rnp-more`, `.rnp-row` | Consistent queue rows/dividers | Queue order, swipe, tap, title = Queue | Implemented in CSS, not run |
| About this station | `.media-about` | Shared heading divider | Station metadata, delist row-end toggle | Implemented in CSS, not run |
| Delist / restore | `[data-about-delist]` | Shared pressed state and focus | Busy, notifications, add/remove, recovery | Implemented in CSS, not run |
| Shortwave/AM tuner | `#sw-player-window` | Original device character deliberately preserved | Preset navigation, frequency updates, dismiss | No new visual change, not tested |
| Wind Down / sleep | `.media-comfort` | Existing shared sheet border/shape | Expand, swipe-dismiss and time selection | Shared layer only, not tested |
| Audio / song metadata | `.radio-np-controls` | No player-engine changes | Play/pause, stream switch, now playing, artwork | Not tested |
| Radio PiP | existing media PiP control | No player-engine changes | Minimize/restore, focus, cross-workspace state | Not tested |

## Acceptance matrix

- Desktop 1440×900; tablet 768×900; phone 390×844 and 320×568; portrait and landscape.
- Spotify, YouTube, and Netflix media modes where available, and light/dark scheme per existing theme rules.
- Mouse, keyboard, touch; real network stream and seeded fixture; normal/loading/empty/error/offline states.
- Media scripts generated with `npm --prefix frontend run media:styles`; browser tests with `cd frontend && npx playwright test -c playwright.media.config.ts`.
- Snapshot and computed-style comparison, no unexpected horizontal overflow, sticky/overlay controls not blocking touch.
- Verify `/__sterling_web_health.release_commit` **after** approved merge/publish. This branch has not been merged or published.

**Decision: SOURCE IMPLEMENTED / BROWSER & MOBILE REVIEW PENDING.** A visual stylesheet change is not a pass for actual playback or device gestures.
