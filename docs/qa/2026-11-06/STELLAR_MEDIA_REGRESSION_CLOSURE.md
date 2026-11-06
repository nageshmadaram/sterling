# Stellar player regression closure

6 November 2026 · continuation of draft PR #536
Baseline for this continuation: `f86b27e663309c6fb5bab88c9ae517e495007a1a`.
Implementation commit: `5bb1a792066a7387958c45a9c8ad65b2c35d4ffe`.

The eleven failures recorded in the initial audit were reproduced and traced.
Ten were obsolete or incorrect browser fixtures. One required a touch-target
correction. The user subsequently requested the 44px minimum across all themes.
The first complete corrected real-player run passed **76 cases**
(previously 64 passed / 11 failed); the extra case exercises both Stellar variants.
A final rerun with stronger playback and compile-time checks is recorded below.

No player engine, broadcaster data, backend, financial colors, account keys,
permission gates or native source changes are included in this continuation.

## Findings and corrections

| Original failing case | Confirmed cause | Correction and retained acceptance |
| --- | --- | --- |
| Radio category touch geometry | Shared legacy chips are 32px; the old test asserted 40px without selecting Stellar. | With the user's explicit all-theme preference, ordinary light/dark and Stellar appearances share a 44px minimum. Tests cover 320px/390px, category actions and theme/reset transitions; the enlarged size persists while legacy colors restore. |
| TV recommendation order / paging | Queue selector was misspelled `#tv-now-next` instead of `#tm-now-next`. Offscreen `content-visibility` sections use estimated heights, so the first end coordinate can grow while sections unfold. | Measure the current Queue node, keep scrolling to the actual end, require more than the initial 18 rows, and require the first existing row to survive paging. No direct call to the renderer or reduced row-count assertion. |
| Radio broadcaster programme timeline | `locator.evaluate` callback destructured its first argument as the supplied dates. The first argument is the DOM element, so all schedule date fields became undefined and JSON omitted them. | Accept the element first and the fixture second. The real guide must render two valid, ordered broadcaster slots, scroll horizontally, and retain its position after Queue. No guide/product filtering was weakened. |
| Standalone TV migration/persistence | The init script reseeded the retired skin on every reload; persistence uses asynchronous postMessage processing. | Seed once per session and wait for acknowledged storage state. Reload still must yield the Library skin and persist its canonical value. |
| Standalone Radio source persistence | The intentionally expanded startup Now Playing modal intercepted Create; the test never dismissed it. | Close the modal using its actual button before opening Sources, including after reload. Source kind, edited URL and persistence remain asserted. |
| Radio selected-pill colors | Fixture expected retired green while the current original Sterling design uses orange. | Assert the existing orange and retain selected/unselected/category behavior and light/dark surface checks. No application color value changed. |
| TV and Radio zoom options (two cases) | Optional global invocation could run before Extras initialization. It bypassed the actual menu path. | Open options and Extras through visible controls. Assert viewport/zoom state and continuous local media playback through enable, disable and dismissal. |
| Radio original artwork | Generated Sterling artwork already contains station identity; duplicate overlay labels are deliberately hidden. | Verify generated-art mode, visible artwork and the visible non-empty station title, alongside existing size, centering and spacing bounds at four phone widths. No duplicated caption is forced onto the art. |
| Radio saved-layout queue actions (two cases) | Suggested queue now uses discovery `.sd-row` elements; the old selector addressed the inactive legacy queue. | Click the real suggested row, verify selected title, change to Liked and verify membership, for both current and retired saved layout IDs. The existing geometry and error assertions remain. |

## Scope and reversibility

Stellar discovery colors remain opt-in. The user explicitly selected the
shared touch-target improvement for all themes on 6 November, superseding the
earlier decision to retain compact legacy sizing. Mobile Radio header/category
buttons now have a shared 44px minimum in the common player stylesheet.
The redundant Stellar-only height rule is removed.

Ordinary light and dark modes are tested at 320px and 390px without a Stellar
material selected. Both Stellar variants must begin and end with targets at
least 44px tall; resetting must restore the legacy header colors. Selection,
health, transport and financial colors are unchanged.

Both standalone exports are regenerated from the canonical CSS. Their HTML and
JavaScript must be byte-identical to the baseline after removing the old/new
exact CSS block. The existing immutable publisher gate is retained; no broader
export allowlist or deployment exception is introduced.

## Additional rendered contrast finding

Reviewing actual player screenshots found an inherited dark Explore header
beneath dark light-mode text. The old skin's ID-based `!important` header rule
outweighed a simpler material selector. The fix includes the existing player
ID scope and changes only neutral discovery surfaces and text.

The real-frame audit then found a 2.71:1 selected Atlas label and three 2.13:1
Show all labels in Stellar light. Their text now uses the selected neutral
roles while icons keep their original accents. The regression audits the real
player DOM in both modes, requires more than 100 text checks per mode and zero
measured violations, and compares the legacy header colors after reset.
One measured run checked 192 light and 188 dark text instances with zero
violations. Six image/gradient cases were unknown; they are not claimed passed.

## Preventing fixture regressions

- `tsconfig.media-e2e.json` and `npm run check:media-tests` compile the real media
  browser suite. Node type declarations are a development dependency only.
- Player-global declarations describe existing document globals used inside
  frame callbacks; they add no runtime code or fallback globals.
- A controlled negative check confirmed the compiler rejects the original
  missing-element callback signature. The intentionally invalid scratch file
  is outside the repository and is not part of the test suite.
- Theme CI runs the fixture type check before installing/running the browser;
  its path filter includes the new configuration.
- `fixtures/playbackContinuity.ts` shares one local, muted clip invariant across
  material and zoom tests: advancing time, the same source and node sentinel,
  unchanged volume/mute, and no reload, pause, abort, waiting or stall events.
- Media runs produce structured JSON evidence in their separate output
  directory. Passing touch-target cases retain screenshots for both variants.

## Verification

Observed initial closure: **76 real-player cases passed** in 2.8 minutes.
Observed strengthened playback subset: **4 passed** (Radio/TV material and zoom).
Fixture TypeScript and its negative contract check passed. Production frontend
build, both Stellar source guards and all workflow YAML static lint passed.
The existing immutable publisher regression suite passed **32 cases**.

Final local validation:

| Check | Result |
| --- | --- |
| Complete frontend unit/integration suite | **3,063 passed in 350 files** |
| All-theme browser/account/data-state matrix | **83 passed** |
| Complete real-player browser suite after shared touch-target follow-up | **78 passed**, zero skipped, unexpected or flaky results |
| Post-visual-fix material/touch/contrast subset | **4 passed** |
| Exact media exports, Stellar tokens and media-scheme unit checks after final CSS | **33 passed** |
| Immutable publisher regression suite | **32 passed** |
| Production frontend build and fixture TypeScript | PASS |
| Both Stellar source guards and workflow Actionlint | PASS |
| Actual final export-byte proof | PASS for both standalone files |

The final byte proof is recorded in
[`STELLAR_MEDIA_EXPORT_PROOF.json`](STELLAR_MEDIA_EXPORT_PROOF.json). Removing
exactly one old/new CSS block leaves identical HTML/JavaScript hashes. Backend,
media transport source and protected frontend contracts also match the baseline.
Native source is unchanged by this continuation; the prior 43-test, TypeScript,
SDK-compatibility and Android/iOS/web export receipts remain applicable.

## Public network media observations

These probes used fresh browser profiles and real player documents. Only the
local harness and selected public stream hosts were allowed; auxiliary catalog
and artwork requests were deliberately blocked. No production login or backend
was used. The HLS comparison started muted playback on the already-buffered
player element to establish a playing precondition; it is not a device gesture
or audible-output certification.

- Public TV HLS played through Stellar light, Stellar dark and reset with the
  same media source/node and no load, abort, pause, waiting or stall events.
- Cold probes each reported two dropped frames, in different theme windows at
  a similar elapsed playback point. These observations alone do not establish
  a theme-caused regression.
- A subsequent 12-second warm-up, with no theme changes, also recorded two
  dropped frames. After that warm-up, five transitions (ordinary light, ordinary
  dark, Stellar, Stellar Dark, ordinary dark reset) recorded **zero additional
  dropped or corrupted frames**, with continued playback and no reset events.
- One comparison never met its playing precondition (buffered but paused), so
  it supplied no transition/performance evidence. It is retained in the receipt.
- Both public Radio MP3 servers returned **HTTP 403 to the browser**. Their HEAD
  responses alone were 200; the streams never entered playback. Live Radio
  continuity is therefore unverified. No origin, certificate or access-policy
  bypass was attempted.
- Device execution tools (`adb`, emulator, `xcrun`, `idevice_id`) are unavailable
  here. No physical iOS/Android result is claimed.

Metrics, failed preconditions and status codes are preserved in
[`STELLAR_NETWORK_MEDIA_QA.json`](STELLAR_NETWORK_MEDIA_QA.json). A short warmed
probe is evidence of the observed transitions, not a universal no-drop promise
or sustained, real-device playback sign-off.

## Remaining acceptance boundaries

The clip exercises actual player documents and media elements with local muted
media. It does not establish external HLS/broadcaster reliability, audible
output, real-device PiP/reconnect, sustained frame timing, or live trading
readiness. Those acceptance items remain open.

GitHub's account billing/spending block was confirmed in all six PR workflow
runs at the previous reviewed head. Source changes cannot repair account
billing; new remote results must be reported by their actual status, not called
green because local checks pass. No merge, deployment or service restart is
part of this continuation.

## Shared touch-target follow-up

The all-theme sizing preference is implemented in the shared stylesheet rather
than conditional Stellar geometry. Every visible category control is checked
at 320px and 390px in ordinary light/dark and both Stellar appearances.
Four focused browser cases passed, fixture
TypeScript passed, and the affected style/export unit checks passed 33 tests.
Publisher proof regressions passed 32 tests. Both generated standalone exports
still differ only by the exact reviewed CSS block; media transport JavaScript
and backend source are unchanged.

The expanded complete player suite passed **78 cases** in 2.9 minutes, with
zero skipped, unexpected or flaky results. The frontend production build and
both Stellar source guards also passed after the shared sizing change.
