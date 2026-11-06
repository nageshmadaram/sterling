# Stellar implementation and audit acceptance

Updated: 6 November 2026 (IST)
Audit branch: `codex/stellar-audit-20261105`
Integration baseline: `8018be47e47fc751aedc8086ef5f5523c60fad18` (merged PR #535)
Implementation commits: `204e32f8b` (build alignment), `22134fae2` (Stellar fixes)
Original requested branch: `feature/stellar-theme-20261105`, tip `01d8fc3750bd976a3b44c5155ddcb102e4345f04`

**Disposition: source improvements and player regression closure implemented; complete release acceptance remains open.**
The eleven original media failures are closed in the
[6 November continuation](../2026-11-06/STELLAR_MEDIA_REGRESSION_CLOSURE.md),
with a final full 78-case pass, real-player contrast checks and strengthened playback checks. GitHub
Actions remains blocked by account billing/spending policy. Passing local
fixtures do not certify live trading, external broadcasts or real devices.

This record replaces the original branch's obsolete claims about Hallmark,
bundled fonts, pending compilation and an unknown CI cause. The original
implementation was subsequently rebased and integrated through PRs #524,
#525, #531–#535. This audit extends that current implementation instead of
restoring retired source or assets. Earlier evidence remains in
`STELLAR_COMPLETION.md` and `DESIGN_SYSTEM_FLOW_AUDIT.md`.

## Ownership and design constraints

Stellar and Stellar Dark remain original, opt-in Sterling appearances. The
reference URL could not be accessed during this audit; no claim of a measured
visual superiority to its authenticated profile page is made. General criteria
are clear hierarchy, useful density, grouped controls, restrained surfaces,
accessible states and predictable navigation. No reference source, logos,
copy, artwork, images or proprietary fonts are incorporated.

The current catalog retains Europe, Magic, Magic Dark, Stellar and Stellar
Dark alongside the existing base modes. Retired presets are not reintroduced.
Stellar uses installed system fonts (`system-ui`, Apple system and Segoe UI
fallbacks); it downloads or bundles no new font. Financial and time displays
inherit tabular numerals. Existing financial/status tokens, candle colors,
user-selected studies, broker authorization and media transport retain their
existing owners.

### Shared accessibility exception

The user explicitly requested enlarged shared Radio category targets across
all themes on 6 November. Their 44px minimum is intentionally common to all
appearances. Stellar palettes and discovery-surface styling remain opt-in;
financial, status and transport colors are unchanged.

## Audit findings and root causes

| Finding | Evidence and cause | Disposition |
| --- | --- | --- |
| All five requested Actions workflows fail without logs | Run annotations explicitly report failed account payments or a spending limit. Across the five runs, 19 jobs expose zero executable steps and no assigned runner. Repository Actions is enabled and permits all actions. | Account-level blocker confirmed; no YAML/secret/lockfile change can supply an unavailable runner. |
| An unrelated workflow interpolates commit text into shell source | Actionlint flags `github.event.head_commit.message` in the one-shot patcher's inline shell. Shell metacharacters in commit text can become executable syntax before the gate runs. | Pass text through an environment variable; retain existing branch, PR and application gates. All workflow YAML passes Actionlint after correction. |
| Stellar Dark chart canvas ignores its neutral palette | `InstrumentPane` supplies material through `theme`, but the legacy chart's dark branch replaces that object with fixed colors. The outer toolbar also defines a separate fixed palette. | Explicit typed neutral channel reaches canvas, subpanes, split views and toolbar. Series/study palettes remain separate. |
| Same-base appearance changes rebuild charts | Neutral material changes the object used as a structural chart dependency. | Existing chart instances repaint through `applyOptions`; data, subscriptions and synchronized viewport are retained. Base light/dark changes retain their existing structural palette behavior; a universal zero-frame-drop guarantee is not asserted. |
| Drawer reopens after a desktop/phone round trip | `open` persists when the breakpoint stops rendering modal behavior. Its close button can also retain focus after becoming hidden. | Clear modal state on expansion; move focus to a visible destination. Unit and browser regressions cover the round trip and focus restoration. |
| Small drawer controls and unpadded screen edges | Trigger is 42px, close control 36px, and drawer padding ignores safe areas. | Both controls are 44px; mobile drawer padding respects safe-area top, bottom and left. All rules remain under the Stellar appearance selector. |
| Native floating dock ignores gesture/navigation insets | Fixed bottom and side margins are independent of device safe areas. | Stellar dock uses existing safe-area context with minimum margins. Legacy dock styling is retained. Actual-device acceptance remains open. |
| Media test execution erases unrelated browser evidence | Media Playwright config defaults to the parent `test-results` directory. | Use `test-results/media`; Stellar screenshots keep their separate output directory. |
| Existing player regressions are not covered by the passing shell matrix | Historical baseline: 64 passed / 11 failed. The continuation traced ten incorrect fixtures and one touch-target gap (now 44px across all themes by explicit user preference). | Closed on 6 November: complete 78-case suite passes. Original evidence and per-case causes are preserved in the closure record. |
| Clean frontend install cannot reproduce standalone exports | The committed players embed HLS 1.5.15, but the lockfile installs 1.7.4. Regeneration changes embedded transport JavaScript, causing the export determinism test to fail. | Pin the already-shipped 1.5.15 bytes in manifest/lockfile; regeneration is byte-identical to both committed players. No player-engine upgrade is included. |
| Native CI would fail SDK compatibility | A clean Expo check first exposes stale SDK packages, then incompatible React/AsyncStorage/worklets versions against the aligned SDK. | Align all nine direct dependencies with Expo 58.0.23: constants 58.0.15, linking 58.0.16, router 58.0.30, safe-area 5.11.1, React/DOM 19.3.0, AsyncStorage 2.2.0 and worklets 0.13.0. Compatibility check, TypeScript, tests and Android/iOS/web export pass. Device upgrade/storage continuity remains open. |
| Historical implementation record is inaccurate | It describes retired assets/presets and previously unexecuted checks as the current state. | Replace it with the current artifact ledger and explicitly bounded acceptance. |

## CI evidence

All five runs below target the exact original branch tip cited above. Each has
a failure annotation identifying account payments/spending policy, no assigned
runner and no executable step evidence:

| Workflow | Run | Jobs |
| --- | --- | --- |
| CI | [41973515333](https://github.com/nageshmadaram/sterling/actions/runs/41973515333) | 12 |
| Theme consistency evidence | [41973515370](https://github.com/nageshmadaram/sterling/actions/runs/41973515370) | 4 |
| Regression Gate | [41973515372](https://github.com/nageshmadaram/sterling/actions/runs/41973515372) | 1 |
| Web Interface Guidelines | [41973515361](https://github.com/nageshmadaram/sterling/actions/runs/41973515361) | 1 |
| Snapback release gate | [41973515347](https://github.com/nageshmadaram/sterling/actions/runs/41973515347) | 1 |

Total: **19 jobs**, including dependent/skipped jobs; none reports executable
steps. The latest merged main also reproduces the same billing annotation:
[main CI, Frontend Type Check](https://github.com/nageshmadaram/sterling/actions/runs/42076573219/job/127418238584).
The table is not a failing-test receipt. The captured API evidence is in
[`STELLAR_CI_EVIDENCE.json`](STELLAR_CI_EVIDENCE.json).

An authorized account owner must resolve the failed-payment/spending-limit
condition before GitHub can execute reruns. No billing change, replacement
runner, weakened gate, merged PR or publication is performed by this audit.
Manifest and lockfile root dependency ranges agree for frontend and mobile.
Clean frontend and native installs were exercised. The HLS pin restores
standalone export determinism; native packages are aligned to the SDK, rather
than excluding them from compatibility checks. No missing secret is required by the
isolated theme checks. Workflow static validation uses checksum-verified
Actionlint 1.7.12, with external shellcheck disabled; it does not replace
executed Actions jobs.

## Artifact ledger and workflow review

| Area / artifact | Current architecture and review | Changes in this audit / validation |
| --- | --- | --- |
| Catalog, store, token installation | Existing catalog, allowlisted preference application and synchronous token cleanup; no default migration | Source guards, token parity/contrast, legacy theme and switching tests retained; no catalog/store rewrite |
| Player discovery contrast | An inherited ID-based header rule made Explore text unreadable in light mode; selected lens and shelf links also failed measured text contrast | Scoped neutral discovery roles and readable text; real-player light/dark contrast and exact legacy color restoration tested |
| `stellarTheme.ts`, `stellar.css` | Neutral dictionary, scoped surfaces, focus ring, financial token exclusions and tabular numbers | Existing contracts retained and rerun; no financial token values changed |
| `stellarLayout.css` | Home hierarchy, permission-derived rail, account cards, profile forms and responsive geometry | 44px drawer controls and safe-area padding only within Stellar selectors |
| `StellarRail.tsx` | Granted/visible destinations, explicit admin hub, inert closed drawer, background isolation, Back/Escape and focus return | Close on breakpoint expansion and avoid hidden-control focus; regression in unit and all-theme browser suite |
| Home / chooser / router | Existing compact launcher, truthful zero-access explanation and permission guards | Desktop/mobile geometry, route access and Classic isolation retained; no navigation/authorization owner replaced |
| Kite overview / orders / holdings | Existing verified-empty, missing/failed/offline/stale data vocabulary | Full frontend and browser data-state suites; no financial calculations, API or order/risk handlers changed |
| `InstrumentPane.tsx` | Candle/indicator ownership stays with existing chart | Pass Stellar neutrals separately; memoize series palette independently from neutral selection |
| `TradingViewKiteChart.tsx` | Existing toolbar, menus, replay/range and workspace controls | Neutral toolbar CSS variables and system type only when explicitly supplied; reset removes overrides; buy/sell/P&L channels excluded |
| `TradingViewKiteChartLegacy.tsx`, `chartChrome.ts` | Existing series, studies, drawings and listeners | Typed canvas chrome; repaint background/grid/labels without series mutation for neutral-only changes; dark palette reaches canvas |
| `MiniGridPane.tsx` | Existing synchronized split charts | Repaint existing panes; regression asserts no rebuild, viewport reset or resubscription |
| Echo / Space wrappers and material bridge | Existing opaque-origin iframe, validated presentation messages and stable document keys | No wrapper/transport changes; existing bridge unit tests plus real-document continuity/reset test |
| Player continuity fixture | Previously external streams blocked with no actual media progress assertion | Original 30-second generated clip, muted local playback in actual audio/video elements; advancing time, stable source/node and no load/pause/stall events through light/dark/reset |
| Profile / settings / administration | Existing identity rail, keyboard tabs, save/discard/rejection, nested previews, sessions/security and permissions | Existing 320/390/1440px browser and unit coverage retained; no duplicate account destination or endpoint |
| Native theme preference / picker | Existing canonical IDs, revision-safe hydration and serialized persistence | Existing persistence, race and palette tests retained; no persistence API change |
| Native tab layout | Existing tabs and Stellar-specific floating dock | Respect device safe-area bottom/left/right; typecheck, tests and Expo export checked separately from real-device acceptance |
| Dependency manifests / locks | Existing build and native SDK compatibility contracts | Pin shipped HLS bytes; align nine Expo SDK dependencies and refresh locks. No version check is suppressed; native storage upgrade acceptance remains open. |
| Theme workflow | Existing source/unit/browser/native/media gates | Watch chart artifacts and frontend manifests/lockfile; no test scope narrowed |
| One-shot patch workflow | Existing gated maintenance job | Commit text passed as environment data instead of shell source |
| Media Playwright config | Real private templates in loopback preview | Separate output directory, structured JSON and passing Stellar touch screenshots |
| Media fixture typing and playback helper | Existing player documents and local generated clip | Strict fixture compilation in CI; shared continuity invariant also covers actual zoom menus |

## Historical player baseline: failures closed on 6 November

These failures were observed on the unchanged baseline player source before
the continuation. The table preserves that original evidence. Their confirmed
causes, corrected fixtures, shared touch-target fix and passing follow-up are
recorded in the linked closure document; player engines remain unchanged.

| Case | Observed failure / diagnosis boundary |
| --- | --- |
| Compact Radio categories (`library.spec.ts:274`) | Header chip height 32px versus required 40px; `radio-tv-layout.css` explicitly sets 32px. |
| TV More like this (`:328`) | Measurement references missing `#tv-now-next`; inspect current discovery/queue structure before replacing the expectation. |
| Radio broadcaster programmes (`:352`) | Injected schedule yields zero cards rather than two; fixture/catalog interaction requires further diagnosis. |
| Standalone TV persistence (`:616`) | Stored retired skin remains `netflix` rather than `library`; the test reseeds it on each navigation. DOM migration and storage expectation need separate validation. |
| Standalone Radio sources (`:756`) | Default Now Playing modal intercepts the Create action; test does not dismiss it as the shared player helper does. |
| Radio selected pills (`:776`) | Expected retired green accent; current original Sterling layout supplies orange. Validate against the current design contract, not a retired skin. |
| TV and Radio zoom options (`:1002`, two cases) | Extras dialog is not found after direct optional global invocation; use and validate the actual initialization/menu entry path. |
| Radio expanded artwork (`:1194`) | `#sheet-art-name` is hidden at tested geometry; inspect current original-art/title hierarchy before asserting duplicate text is required. |
| Radio saved layouts (`:1346`, two cases) | Expected `.radio-queue-item` absent; suggested queue now uses the discovery engine's `.sd-queue` rows. Validate queue actions against the current engine. |

The continuation distinguishes ten fixture failures from one UI correction.
No case is skipped and no Stellar touch threshold is lowered. New cases test
ordinary light/dark and both Stellar variants, with enlarged targets preserved
and legacy colors restored. The previously failing cases now pass within the
complete 78-case media suite.

## Reproducible local checks

From the repository root:

```sh
npm --prefix frontend ci
npm --prefix frontend run build
(cd frontend && npx vitest run --maxWorkers=2)
node frontend/scripts/verify-stellar-theme.mjs
node frontend/scripts/verify-stellar-layout.mjs
(cd frontend && STELLAR_AUDIT_ALL=1 npx playwright test -c playwright.stellar.config.ts)
(cd frontend && npm run e2e:media)
npm --prefix mobile run ts:check
npm --prefix mobile test
(cd mobile && CI=1 npx expo install --check)
(cd mobile && CI=1 npx expo export --platform all --max-workers 2 --output-dir dist)
```

Use `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` and `MEDIA_CHROME_PATH` for an
installed Chrome/Chromium when Playwright's browser is unavailable. Both web
harnesses use isolated loopback previews and intercepted services. No production
backend restart, real broker connection or live order is required.

## Acceptance checklist and sign-off boundary

Automated engineering sign-off is limited to checks with recorded successful
execution. This is not a human visual, accessibility, device, trading or release
approval. Final local counts are recorded below after verification completes.

- [x] Original Sterling assets; no copied reference assets or new font files.
- [x] Existing theme IDs and financial/status palettes retained.
- [x] Fresh frontend and native dependency installs; both manifest roots match locks.
- [x] Expo SDK compatibility check and Android/iOS/web bundle exports pass.
- [x] Stellar source and structure guards pass.
- [x] All workflow YAML passes static Actionlint after the interpolation fix.
- [x] Targeted chart/rail regressions pass (18 cases).
- [x] Actual player documents keep local muted playback through material changes (2 cases).
- [x] Native TypeScript and existing 43 native tests pass.
- [x] Final production frontend build and complete suite: 3,063 tests in 350 files.
- [x] All-theme/browser/data-state matrix: 83 passed, including drawer breakpoint/focus checks.
- [x] Generated media mirrors retain baseline HTML/JavaScript bytes outside the exact reviewed CSS block after pinning the shipped runtime.
- [x] Eleven original player failures traced and closed; final full 78-case suite passed. Real-player contrast and public HLS observations are in the closure record.
- [ ] GitHub Actions executes and passes on one immutable reviewed SHA after billing is repaired.
- [ ] Real iOS/Android safe areas, screen reader, touch, cold-start visual acceptance and persisted-data continuity across the SDK dependency alignment.
- [x] Short public HLS probe: warmed ordinary/Stellar transitions retained playback with zero additional dropped frames. Cold-start drops are recorded separately.
- [ ] Live Radio (browser HTTP 403), real-device PiP/reconnect, sustained playback and representative-device frame timing.
- [ ] Live Kite streaming and chart light/dark transitions measured on representative devices.
- [ ] Human design comparison and visual acceptance of dynamic/rare states.

No backend source, broker/trading logic, theme defaults or persisted account
contracts are changed. No deployment or merge has been performed. Unchecked
items remain release acceptance gaps; they are not signed off by this document.

## Final local verification receipt

Broad checks completed on 5 November 2026 IST; the player, affected unit,
publisher and build checks were repeated after the shared touch-target change
on 6 November. Toolchain: Node 24.22.2, npm 11.19.1, lockfile-installed frontend
dependencies, Google Chrome via the explicit executable overrides.

| Check | Observed result | Scope / limitation |
| --- | --- | --- |
| Frontend production build / TypeScript | PASS | Existing chunk-size and Vite import-extension warnings remain |
| Complete frontend unit/integration suite | **3,063 passed / 350 files** | Includes exact export regeneration; jsdom canvas/navigation warnings do not constitute visual QA |
| Complete all-theme browser matrix | **83 passed** | Mocked account/broker APIs; rendered contrast, routes, responsive geometry, account states and drawer round trips |
| Complete real-player browser suite | **78 passed** | No skipped, unexpected or flaky cases; includes shared 44px Radio targets in ordinary light/dark and both Stellar appearances |
| Focused chart and rail suite | **18 passed** | Same live series/subscriptions through neutral-only changes; split viewport preserved |
| Actual Radio/TV material + local playback | **2 passed** | 30-second muted fixture; no observed reload/pause/stall events, stable source/node and advancing time |
| Native TypeScript / tests | **PASS / 43 passed** | Device rendering and storage migration are not certified |
| Expo SDK compatibility | PASS | Uses supported package versions; no exclusions |
| Expo export | PASS for Android, iOS and web | Builds JS/Hermes bundles; not a signed native application or device run |
| Source/structural guards | PASS | Token parity/contrast, protected roles, scoped layouts and native composition |
| All workflow YAML, Actionlint 1.7.12 | PASS | Static validation, external shellcheck disabled |
| Historical initial player baseline | **64 passed, 11 failed** | Superseded by the 6 November 78-case passing closure; original failures retained above for provenance |
| GitHub Actions | BLOCKED | Confirmed account billing/spending condition prevents runner assignment |

Backend source, chart financial series/study color paths, trading calculations,
broker/risk/permission handlers, account persistence keys and player transport
source are unchanged. Both standalone player documents differ from the
integration baseline only by the reviewed CSS block; the HLS dependency pin
prevents an incidental transport upgrade. No production backend was restarted.

A repository post-commit hook attempted deployment during the first review
commit, but its log redirection failed before the command could launch because
this isolated worktree has no runtime directory. Subsequent review commits
retain the existing pre-commit validation through a task-local hooks directory
and omit the deployment hook. No deployment occurred.

Engineering sign-off: **the passing automated checks above only**. Complete
release, real-device, streaming and human-design acceptance remain unsigned.
