# Sterling UI audit: Icons8, Profile, workspace chooser

Date: 2026-11-03. Work branch: `fix/icons8-profile-audit-20261103`.
Review: [PR #465](https://github.com/nageshmadaram/sterling/pull/465).

## Certification

**NO-GO for merging, deployment or claiming complete end-to-end QA.**

Source-level findings are addressed in this PR, but GitHub Actions has not
executed the required checks. The latest inspected CI run was
`41650307560`: its frontend typecheck, Vitest, backend jobs and mobile
checks are reported failed with no steps in the returned job metadata;
Playwright is skipped. Missing runner/test execution cannot be classified
as a passing test or as evidence of a source-code error. Do not infer that
repository billing is the cause without explicit provider confirmation.

Not yet verified: npm build, TypeScript, Vitest, Playwright, browser visual
screenshots, actual handset accessibility, rendered light/dark/Hallmark/Magic
themes, icon CDN/cache behavior, profile API integration against a running
backend, Web Audio playback on Safari/Android, Cloudflare release SHA.

## Audited artifacts and actionable findings

| Artifact | Issue / risk | Remediation on branch | Evidence status |
| --- | --- | --- | --- |
| `frontend/src/components/icons8/lineAwesomeManifest.ts` | Exact SVG filenames differ from naive `name.svg` (regular/solid pack) | Enumerated all 1,544 vendored files into 1,393 unique resolved icon names | Tree/manifest inspected |
| `frontend/src/components/icons8/lineAwesomeCatalog.ts` | 404s for solid-only icons, untrusted names resolving inherited properties | Safe exact-path resolver, unknown glyph fallback | Static check + tests authored |
| `frontend/src/components/icons8/LineAwesomeIcon.tsx` | Decorative fallback announcements | Empty alt and aria-hidden without title | Static check + tests authored |
| `frontend/src/components/icons8/Icons8Icon.tsx` | Unknown glyph silently displayed success check | Unknown glyph is visibly unknown; explicit icon-stroke variants | Source inspected |
| `frontend/src/components/icons8/Icons8ProfileSection.tsx` | SVG avatars rejected by PNG/JPEG/WebP-only API; selections persisted before save; indefinite decode; hardcoded blue; misleading license/plan text | Rasterize to PNG with timeout; keep choice pending; theme selection; correct descriptions; accessible controls and status | Unit tests authored |
| `backend/app/api/v1/endpoints/profile.py` | Profile upload contract | Verified existing 280,000-char / 200,000-byte cap and raster MIME requirement; **no backend change** | Source inspected |
| `frontend/src/components/kite/ProfileMenu.tsx` | Overloaded Profile page; invalid early avatar selection persistence; costly eager icon manifest; global sign-out without confirmation | Profile/Appearance/Security/Sessions tabs, lazy-load icon explorer, deferred avatar preference persistence, confirm all-session revocation | Unit tests authored |
| `frontend/src/styles/globals.css` | Mobile avatar distortion and narrow modal tabs; inconsistent selection | Responsive circular avatar and accessible tabs; canonical KITE orange tokens | Source CSS inspected |
| `frontend/src/hooks/useModalLayer.ts` | Roving tab `tabindex=-1` entered modal boundary | Excludes non-tabbable roving controls | Source inspected |
| `frontend/src/components/WorkspaceChooser.tsx` | Modal diverged from user screenshot | White modal; orange Kite check, Echo radio, Space TV; directional arrows; preserve grant/visibility semantics | Unit/E2E tests authored |
| `frontend/src/pages/WorkspaceRouter.tsx` | Full-page chooser and modal need independent visual treatment | Modal-only screenshot design, hub preserved | Source inspected |
| `frontend/src/styles/workspace.css` | Green login focus; mismatched chooser layout | Restored orange focus border and redesigned modal desktop/mobile | E2E assertion authored |
| `frontend/src/components/icons8/Icons8Loader.tsx` | Render-time sessionStorage mutation, animated reduced-motion state, misleading unverified infrastructure progress text | Post-commit storage writes; static reduced-motion fallback; truthful loading copy | Unit test authored |
| `frontend/src/components/icons8/Icons8Illustration.tsx` | Motion, empty-state visuals | Existing reduced-motion CSS reviewed; no change in this PR | Static review |
| `frontend/src/services/icons8Audio.ts` | AudioContext failures, leaking oscillator nodes, ambient stop/restart race, sound continuing after global preference toggle | Guard device API, clean nodes, subscribe to settings, stop on mute | Browser audio verification pending |
| `frontend/src/store/useIcons8Experience.ts` | Preference persistence scope | Existing local persistence and normalization reviewed; no broker permission binding | Source reviewed |
| `frontend/public/vendor/line-awesome/NOTICE.md` | Missing bundled third-party attribution | Added upstream author, license and provenance; no paid entitlement claim | Source/public license review |
| `scripts/asset_check.py` | Asset audit ignored actual file/manifest integrity | Checks every bundled SVG/variant and vendor notice | Script execution pending |
| `frontend/src/components/kite/NavigationIcon.tsx`, `KiteLayout.tsx` | Disabled-icon fallback continuity | Existing geometry/fallback paths reviewed; no changes | Source only |
| `frontend/src/components/AccountMenu.tsx`, `SimpleTerminal.tsx`, `CustomizeLayoutModal.tsx` | Mixed icon availability and brand colors | Existing guarded paths and fallback mechanisms reviewed; no changes | Source only |
| `frontend/src/components/kite/MobileFooterToggle.tsx`, `MobileBottomBarSettings.tsx`, `TickerTile.tsx` | Icon-only mobile controls and touch targets | Existing aria-label/fallback code sampled; full device audit pending | Source sampled |
| `frontend/src/components/icons8/Icons8StateView.tsx`, `UnifiedBacktestPane.tsx` | Empty-state affordance and icon dependency | Existing fallback pathways sampled | Source sampled |

## Regression test artifacts authored / revised

- `frontend/src/components/icons8/__tests__/LineAwesome.test.tsx`: manifest/category coverage, exact variants, safe unknown keys, aria-hidden.
- `frontend/src/components/icons8/__tests__/Icons8Experience.test.tsx`: canvas PNG, avatar decoder errors, pending selection and sound states.
- `frontend/src/components/icons8/__tests__/Icons8Loader.test.tsx`: reduced-motion static state.
- `frontend/src/components/kite/__tests__/ProfileMenu.media.test.tsx`: save/close avatar behavior, all-session confirmation, existing modal shield.
- `frontend/src/components/__tests__/WorkspaceChooser.test.tsx`: exact screenshot icons, access rules, modal arrows.
- `frontend/e2e/management-redesign.spec.ts`: mobile row dimensions and switching path.
- `frontend/e2e/workspace-flow.spec.ts`: sign-in orange focus.

**Test source committed does not equal test execution.**

## Required release gates

1. Resolve GitHub Actions runner/check execution; confirm latest head SHA at every attempt.
2. Run `cd frontend && npm ci && npm run build` and targeted/full Vitest with a clean environment.
3. Run Playwright at 320, 390, 430, 768 and 1440 CSS pixels, checking chooser modal geometry, active Kite/Echo/Space, dismissal, permissions and Back.
4. Capture and compare real light/dark/Europe/Magic/Hallmark screenshots against provided user screenshot; verify circular avatar in portrait/landscape.
5. Exercise real local profile avatar save, remove, server-rejection, security change and all-session-revocation confirmation with test accounts only.
6. Verify icon URLs and load/error counts offline, reduced-motion operation, keyboard/screen-reader behavior, and audio play/mute/restart across supported devices.
7. Re-check trading safety guards (Live OFF, SHADOW only), latest backend/frontend compatibility and published assets. No automated broker execution.
8. Only after all checks pass and review is accepted: merge, publish frontend-only without restarting trading backend, verify released commit locally and via Cloudflare/mobile.

**Unresolved external blocker:** the CI job runner/service availability. Browser and physical-device validation cannot be inferred from source review.

## Continuation: stricter red-team verification and state invariants

Additional remediation after the initial draft:

1. **Async avatar cancellation:** `Icons8ProfileSection` now ignores image load completion after its picker unmounts and prevents rapid duplicate selection requests using a synchronous ref guard. Regression test exercises delayed `Image.onload` after unmount.
2. **Tab references:** `ProfileMenu` now keeps hidden panel elements for inactive sections so all four `aria-controls` IDs resolve. The selected panel remains the only mounted expensive subtree. Regression test checks the roles, IDs and selected/hidden state.
3. **Backend echo check:** The Profile save flow does not commit a curated-avatar preference until the server response's photo equals the submitted PNG. A legacy server silently ignoring that field is treated as a visible error and the submitted preference remains uncommitted. Regression test covers mismatched server response.
4. **Blocked audio devices:** Unit tests cover unavailable AudioContext and disabled feature/volume behavior. Web Audio still requires live browser testing.
5. **Copyright/license:** The Line Awesome attribution notice now points to a full locally bundled MIT permission and warranty text (`frontend/public/vendor/line-awesome/LICENSE-MIT.txt`). The asset audit fails if that file is missing. Source: Icons8 Line Awesome official README and Icons8's published license help article.
6. **Manifest static comparison:** GitHub's vendored SVG tree contains **1,544 SVG files**; the branch manifest enumerates **1,393 unique names** and matches all regular/solid variants with **0 incorrect or missing mappings**. This was checked independently against the GitHub tree; the Python asset-check script and UI build have **not** executed.
7. **Other pending evidence:** Browser-verified tab order, portrait vs landscape profile image geometry, real backend rejection path, old backend compatibility, audio mute on Android/Safari, screenshot comparison and frontend size/performance all remain unverified.

The above are source fixes and test definitions, **not** a passing executable test run. Do not merge or deploy from a red CI state. Re-evaluate the *current* PR head at every verification attempt.

## Media notification truth-in-UI correction

A repository usage search found that `icons8Audio.playChime` is called by
the Appearance preview control, not from a verified broker-order or
execution-fill event. The setting and accessible button are therefore
named **chime preview / test notification chime**, and code comments explicitly
state that synthesized audio is not broker ACK or order-fill evidence.
Do not add automated trading sounds until an authoritative event source and
separate acceptance tests are available.

The independent GitHub manifest integrity check remains:
1,544 SVG files -> 1,393 canonical names -> 0 missing/wrong resolved names.
All 85 declared `Icons8Glyph` values have render switch cases in the
inspected source; these source inspections do **not** replace browser tests.

## Release attempt and CI execution status (2026-11-03)

The user requested all gaps fixed, merged and published. The latest
release attempt was **not promoted** because CI has no execution evidence,
and this repository's Cloudflare endpoint is hosted by a laptop presentation
manager that is not controlled through the GitHub connector.

Further source regressions found during the attempted release:
- `ProfileMenu.media.test.tsx` contained a malformed insertion that split
  the ARIA test and duplicated the all-session test, making its source invalid.
  This block was reconstructed as two independent tests.
- `Icons8Experience.test.tsx` still queried an outdated accessible chime
  button label, preventing the intended interaction test from passing.
- The unknown Line Awesome glyph fallback pointed to non-existent
  `question-circle-solid.svg`. The correct vendored file is
  `question-circle.svg`, as confirmed by the generated manifest.
- The inline SVG path table could read inherited object properties instead
  of genuine icon-path strings. It now checks own keys explicitly.
- Saved avatar highlighting now follows the persisted selected value on
  reopen; base64 image size validation respects the server's 200,000
  **decoded-byte** limit, not just its 280,000-character request limit.

A manual retry was requested for GitHub Actions run `41673296305`.
Attempt 2 completed as `failure` without an assigned runner or step
records for Frontend Type Check, Vitest and mobile-checks; Playwright was
skipped. Therefore neither build nor tests are certified. The exact
provider-side runner/billing root cause remains **UNKNOWN**.

The secondary `.travis.yml` is explicitly restricted to backend safety
and data-lake tests and is configured for `main`/`dev` only. It does
not substitute for the missing PR frontend/Playwright acceptance gates.

**DO NOT** bypass branch checks, auto-merge this draft, restart the trading
backend or claim a Cloudflare publication from these source edits. Fix
the runner/billing condition or run an equivalent trusted, immutable-HEAD
validation against this exact PR commit before promotion.
