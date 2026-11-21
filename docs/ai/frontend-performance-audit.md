# Sterling frontend audit and verification

Baseline `b3f7b87995d19f85e7feec799a4850c35632e0f3`. The inventory CSV lists all 1,360 tracked frontend paths at that revision and their Git object IDs. Retrieval does not imply visual or functional sign-off for individual files. The local reproduction omitted the tracked environment configuration and used test accounts and fixture data.

## Findings

| Severity | Area | Source and cause | Change |
|---|---|---|---|
| P0 | First load and reload | Baseline `frontend/src/components/StartupCurtain.tsx:9–39`, `dataSettled` required 300 ms of query-cache quiet with a 6 s cap. | Release on explicit authentication and route readiness. Exercise a slow unrelated query in the curtain regression suite. |
| P1 | Public entry bytes | Baseline `frontend/src/App.tsx:16–17,43–46` statically imported the workspace router even on About and Help. | Load the workspace router inside the authenticated boundary. |
| P2 | Enrollment | Baseline `frontend/src/components/auth/LoginGate.tsx:4,219–226` loaded the QR encoder for every visit. | Load it alongside the enrollment request when setup is required. |
| P1 | Public network requests | Baseline `frontend/index.html:173–194` started session verification whenever a remembered token existed on a public information page. | Skip that bootstrap on the two public information routes. |
| P1 | Startup script delivery | `frontend/nginx.conf:179`, SPA script allowlist, had drifted from the inline bootstrap. | Regenerate exact hashes from index.html and verify the allowlist test. |
| P2 | Workspace prefetch | Baseline `frontend/src/utils/startupPreparation.ts:21–34`, `prepareVerifiedStartup`, started media access preparation for both granted players on unrelated pages. | Warm only the requested visible player. Keep administrator home prefetch because home resolves to Administration for that role. |
| P2 | Mobile touch | Baseline `frontend/src/styles/sterlingExperienceV3.css:148–161` and `frontend/index.html:209` allowed small information links and a 36 px retry target. | Enlarge mobile navigation links and the retry target. Public links measured at least 44 px high on all three mobile widths. |
| P2 | Keyboard search | `frontend/src/components/stellar/StellarCommandPalette.tsx:14–23` repeated filtering when hidden or the selected row changed. | Skip hidden and empty searches. Memoize matches and normalize the command once per search. |
| P2 | Typography and radius | `frontend/src/components/kite/OIView.tsx:189–284` used raw body, footnote and caption sizes and inconsistent radii. | Use the shared responsive type and radius variables. Verify the existing design-literal budget. |
| P2 | Accessible names | `StellarCommandPalette`, `StellarHub` and existing account and player assertions had inconsistent product naming. | Align the accessible names and test the existing focus, iframe, account and navigation behavior with the current labels. |

## Before and after on /about

Headless Chromium loaded separate local production builds over HTTP. Each run used a fresh browser at each width, one cold navigation and two reloads. The server allowed hashed assets to be cached. Reload values are medians of two samples. Timings are milliseconds. The ready mark measures the application's shell gate. Long tasks and layout shift were observed through 200 ms after shell readiness. These are small laboratory samples on a shared host.

| Build | Width | Navigation | FCP | LCP | Shell ready | Resource entries | DOM nodes | Long tasks | CLS |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| before | 390 | cold | 336 | 436 | 866.9 | 11 | 94 | 2 | 0 |
| after | 390 | cold | 312 | 556 | 379.5 | 12 | 95 | 2 | 0 |
| before | 390 | reload | 450 | 450 | 774.15 | 11 | 94 | 1 | 0 |
| after | 390 | reload | 278 | 278 | 270.6 | 12 | 95 | 1 | 0 |
| before | 1440 | cold | 324 | 548 | 706.4 | 11 | 94 | 2 | 0 |
| after | 1440 | cold | 388 | 632 | 514.3 | 12 | 95 | 3 | 0 |
| before | 1440 | reload | 672 | 672 | 1068.85 | 11 | 94 | 1 | 0 |
| after | 1440 | reload | 140 | 174 | 164.45 | 12 | 95 | 1 | 0 |

Entry JavaScript was 137.90 kB gzip at baseline and about 84.4 kB after. Entry CSS was 87.88 kB and 80.87 kB respectively. These sizes cover the entry chunks only. The browser reported 12 resource entries after the change and 11 before on the unsigned About page. In a separate remembered-token test, the public pages made zero session or preference reads after the change.

## Route checks

At 375, 390, 430, 1280, 1440 and 1920 px, Chromium rendered About, Help, sign-in, administrator home, Hub, KITE, Administration, Radio, TV and GitHub. Each check waited for the startup-ready state, recorded the title or heading, measured horizontal overflow and captured uncaught page exceptions. All 60 recorded zero overflow and zero uncaught page exceptions. Protected routes used the repository's API fixture and the Stellar appearance. Radio and TV checks cover the workspace shells.

## Open verification

Cold desktop LCP was higher in the candidate sample. Long tasks remain. The sample is too small to attribute either result to one source line. The individual impacts of the ten findings have not been independently timed. End-to-end INP, frame pacing on mid-tier physical hardware, live media playback, every appearance preset and data-heavy operator workflows still need profiling before a release-wide performance sign-off.

## Loader motion and cleanup

The startup curtain now honors saved motion settings before React mounts. When the app becomes ready, the curtain releases its video resource and retains the still image. In a Chromium production-build check, the saved off setting selected a still image with no CSS animation. System mode with ordinary motion selected a video. Both cases ended with a still image and no video element after readiness.

Mounted illustration loaders and workspace canvases observe operating-system and applied appearance changes. A regression test switches the appearance from system to off and back, checking that phrase rotation stops and resumes on the same loader.

## Open-interest expiry controls

The KITE chart previously rendered clickable spans for expiries and defined its numeric cells and bars inside the chart component. Live refreshes therefore replaced those child elements. Expiry buttons now expose selection and support native keyboard activation. Static sample expiries without data are disabled. Cell and bar component types remain stable across refreshes. In a two-expiry Chromium fixture, Tab, Shift+Tab, Enter and Space worked at 375, 390, 430, 1280, 1440 and 1920 px. The first button measured 84 × 44 CSS pixels at every width. The component regression test also verifies DOM identity after a data refresh.

## Open-interest payout calculation

The original KITE chart scanned the full chain for each potential settlement strike. For nonnegative integer open interest and integer strikes within exact arithmetic bounds, the chart now finds the minimum using cumulative weights. Already-sorted chains take linear time; unsorted chains use a sorted copy. Equal-payout strikes retain the first candidate in the supplied order. Fractional, nonfinite and out-of-range inputs retain the original calculation. Baseline or display-mode changes reuse the result when the underlying open-interest rows are unchanged.

| Synthetic sorted integer chain | Reference median | Revised median |
|---:|---:|---:|
| 100 strikes | 0.035 ms | 0.006 ms |
| 1,000 strikes | 2.952 ms | 0.006 ms |
| 3,000 strikes | 26.610 ms | 0.018 ms |

Local Node microbenchmark, median of nine timed batches. These timings cover only the payout calculation. The comparison suite checks all 64 three-strike binary call/put books in all six orders, plus empty, duplicate, fractional and invalid inputs.

## Research workspace payout curve

The research study displays the payout for every returned strike, including ties. For sorted integer strikes with exact intermediate values, the implementation computes the first payout and then updates the curve using its slope between neighboring strikes. Unsorted rows use a sorted copy and the output preserves the original order, including duplicates. Fractional strikes and values outside the exact-arithmetic bound use the previous implementation. The curve component also skips recomputation when its input rows and PCR are unchanged during unrelated form edits.

On a synthetic 1,000-strike integer chain, the previous calculation took 2.295 ms and the revised calculation took 0.110 ms (local Node benchmark, median of 11 batches of 20 calls after warmup). All returned values matched direct enumeration on 10,000 additional seeded chains. These measurements cover the calculation only.

## Research premium plots

Building the straddle and fixed-put strangle series previously called two linear searches for each point. The chart now indexes the first quote at each strike once per row set. Both series preserve input ordering and exclude the same unavailable quotes. Changes to unrelated study controls reuse the series and their SVG plots. A local Node comparison of 1,000 straddles and 700 strangles took 1.301 ms before and 0.130 ms after, including index construction (median of 11 batches of 30 after warmup). The plotted premium values matched the direct searches. These measurements exclude rendering and network time.

## Research number labels and premium controls

Research number labels now share an en-IN formatter across table cells and chart labels. On 1,000 synthetic values, median time across 11 local Node batches fell from 59.99 ms to 0.83 ms. All strings matched the previous implementation for that dataset and for missing, nonfinite, signed-zero and rounding-edge inputs. This measures number formatting only.

In a three-strike Chromium fixture at 375, 390, 430, 1280, 1440 and 1920 px, the Put strike and Call strike comboboxes were accessible by role and name. Selecting new strikes changed the displayed premium from 8 to 7 to 6 and produced the expected two strangle points.

## Research timestamp formatting

The research workspace reuses its en-IN timestamp formatter and shared Asia/Kolkata market-date formatter across historical labels, expiry comparisons and date inputs. In nine local Node batches of 1,000 labels, median formatting time fell from 115.34 ms to 2.10 ms. Timestamp strings matched on all 1,000 samples and additional cases around midnight in India, leap day, epoch zero, invalid values and the JavaScript date limits. This isolates formatting cost from rendering and network time.

## Modal keyboard navigation

The shared modal hook previously omitted disclosure summaries and could select inert descendants or disabled controls with an explicit tabindex. Focus boundaries now include the first summary of each disclosure and update as disclosures open and close. Shared ancestor display checks are cached for the current keyboard event. In a Chromium dialog fixture, opening focus, forward and reverse wrapping, disclosure expansion and Escape focus restoration passed at 375, 390, 430, 1280, 1440 and 1920 px. The regression test also covers an inert subtree and a disabled fieldset.

When a parent dialog closes before its child, focus stays in the child and returns to the original workspace control on final close. The regression failed before the fix and passed afterward. The production frontend build passed.
