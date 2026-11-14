# Sterling iPhone Safari TV/Radio P0 — source and acceptance audit
Date: 2026-11-11
Baseline: `nageshmadaram/sterling@ab6f42ae3a7e0f08b806468227bff7d5d31b7261`
Branch: `fix/ios-safari-media-p0-20261111`

## Scope and safety
Only the isolated TV/Radio front-end runtime, responsive CSS, media document exports, and browser regression tests were modified. No broker routing, order execution, trading controls, credentials, authorization boundary, or backend API behavior changed. The TV/Radio iframes remain sandboxed with their existing allowlists.

## Confirmed causes and remediations

| Priority | Surface / artifact | Source evidence | Correction | Confidence |
| --- | --- | --- | --- | --- |
| P0 | TV full-screen entry/exit, `backend/app/media_templates/tv.html` | Container `requestFullscreen` was attempted before `video.webkitEnterFullscreen` and only element full-screen state was checked. iOS native player uses separate state/events. | Capability-based synchronous native iOS video entry; native exit; restore `video.controls` on `webkitendfullscreen`; preserve Android/desktop standard API and orientation cleanup. | Source-confirmed; browser-shim validated |
| P0 | Overlay tap interception, `frontend/media/experience.css` | WebKit offline-state tests failed to click Radio close button because `.media-connection` consumed pointer events. | Banner body is pointer-transparent; its dismiss button remains hit-testable. | WebKit failure reproduced and target case passes |
| P0 | Radio portrait/landscape sizing, `frontend/media/radio-tv-layout.css` and `backend/app/media_templates/radio.html` | Competing `100dvh`, hard-coded minimums and `calc(100dvh - 430px)` artwork can collapse or overflow on short screens. | Introduce late, explicitly iOS-scoped `frontend/media/ios-safari.css`: bounded artwork, flexible stage/grid, safe-area padding, scrollable overlay and reachable close/player controls. | Source-confirmed; simulated iPhone geometry passed |
| P0 | TV expanded player and landscape, `frontend/tv-mobile/mobile.css` | Fixed player stage `height:100dvh` competes with the dynamic Safari visual viewport. | Late iOS overrides constrain player and video stage to live visible height while retaining existing desktop/Android layout. | Browser-layout validated in simulated iPhone profiles |
| P0 | Media visual viewport, `frontend/public/media/mobile-no-zoom.js` | Original min clamp accepted 1-pixel transient `visualViewport` measurement, which could collapse fixed sheets. | Reject temporary dimensions under 200px; use stable layout viewport fallback; refresh for visual scroll and pageshow; tag iOS device by UA/iPadOS multi-touch. | Source-confirmed; simulated UI validation |
| P1 | Host workspace sizing, `frontend/src/styles/workspace.css` | Media inherited minimum heights inappropriate for sub-600px landscape viewport. | Compact-screen min-height/min-width override for active media deck/iframe; no trading surface change. | Source-confirmed; frontend build passed |
| P1 | Stellar host layout, `frontend/src/styles/stellarLayout.css` | Active media deck forced `min-height:500px` in landscape phones. | Clear min-height only on active Stellar media decks for compact landscapes. | Source-confirmed; frontend build passed |
| P1 | Native HLS / playback path, TV/Radio templates | TV already prefers native HLS for iOS and Radio has Apple-native HLS capability branch; media elements contain `playsinline` attributes. | Retained existing native media stream path; no invented media decoder changes. | Static audit only; live stations untested |
| P1 | Swipe/equalizer/settings | Native radio dialog exists and can be dismissed by close button. Existing pointer-drag Playwright helper uses Chromium CDP. | Verified accessible WebKit close separately; touch-drag remains a physical-device acceptance gate. | Partial |
| P1 | Generated public media assets, `sterling-iptv/` and `sterling-radio/` | Canonical templates must be exported after CSS/JS updates. | Regenerated with `npm run media:exports`, including iOS CSS export. | Build passed |
| P1 | Media test contract, `frontend/e2e/media/library.spec.ts` | No explicit WebKit-native fullscreen lifecycle/portrait-landscape close-control/offline-blocker coverage. | Added deterministic native WebKit API shim, five-width layout checks using iPhone UA, and offline close/dismiss regression. Updated geometry assertion to center relative to actual scrollport rather than viewport including scrollbar. | Automated passes below |

## Automated evidence
- `npm run media:exports`: PASS.
- `npm run check:media-tests`: PASS.
- `npm run build`: PASS (bundler issued existing large-chunk advisory, not a build error).
- `git diff --check`: PASS.
- Selected 23 media layout/playback regression tests: Chromium 23/23 PASS.
- Focused iPhone fullscreen/layout tests: WebKit 3/3 PASS; offline banner regression WebKit 1/1 PASS; Radio map `dark 390` WebKit 1/1 PASS; Radio artwork centering WebKit 1/1 PASS; Radio equalizer accessible close WebKit 1/1 PASS when isolated.
- Combined WebKit selection: 19/23 passed initially. A 2.5px artwork-centering assertion was corrected to refer to the actual scrollport, and the test passed in isolation. A Chromium-CDP-only swipe test was updated to exercise the accessible close path in WebKit, and passed in isolation. Other failures were browser-context termination prior to test execution (Box/WebKit environment instability); not asserted as product passes. The broad 110-test WebKit batch was interrupted after repeat WebKit failures and environment instability; it is NOT a passing suite.

## Open release/acceptance gates
1. Physical iPhone Safari checks (minimum: 375x667, 390x844, 430x932; rotate to short landscape): open/close, notch/home-indicator clearance, orientation changes, autoplay policy, full-screen native exit/re-entry, tab switch, background/foreground, network loss/recovery. **UNVERIFIED.**
2. Real HLS stream video/audio on iPhone, native WebKit decoder/network permissions and third-party playlists: **UNVERIFIED**. Stream availability and codec legality cannot be inferred from a static build.
3. iPadOS Safari (desktop UA + touch), iPhone Chrome (WebKit), PWA/home-screen view and iOS private mode: **UNVERIFIED**.
4. WebKit gesture-swipe touch realism: **UNVERIFIED** without real touch hardware. Accessible dialog close was tested separately.
5. Full 110-test cross-browser media suite and hosted authenticated end-to-end regression: **NOT PASSED / UNVERIFIED**.
6. CI required checks, code review, merge, host installation, CDN publication, exact deployed SHA and real iPhone production smoke: **UNVERIFIED** until executed and evidenced.

## Release controls
- Do not announce the app as fully repaired or production-deployed solely from source changes.
- Do not suppress blocked CI or claim physical iPhone acceptance from desktop WebKit.
- Preserve fail-closed trading controls and the sandbox isolation of the TV/Radio documents.
- Use immutable SHA promotion and independently verify the deployed front-end, media-template asset version, and iPhone Safari smoke before closing P0.
