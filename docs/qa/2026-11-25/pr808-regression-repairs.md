# PR808 regression repairs — 25 November 2026

## Result and scope

All 58 previously reported frontend regressions are repaired. The full local frontend run passed **4,090 / 4,090 tests in 443 files**. The extra test verifies that a destination hidden while command selection executes cannot navigate. No test is skipped, removed, or marked expected-failure.

Input source: PR808 head `256a986972c32c57d9a8d95e157e754e74e4e030`, including media-export commit `cd22bea26f3e6525a31d87b4cb818aa2fd1023cf`. The source was obtained through authorized GitHub file reads because clone credentials were unavailable. 1,446 text files and 66 binary assets/fixtures were verified against their repository Git blob hashes. Locked dependencies were installed in the isolated frontend directory.

The initial run reproduced 58 known failures plus one missing downloaded media asset: 4,030 passed / 59 failed. The missing asset was recovered with its original blob hash; no application change or test relaxation was used for that environment failure.

## Repairs and root causes

- **Command visibility defect:** the palette called the route eligibility predicate but omitted the independent `navHidden` discovery preference. Apply both when displaying commands, and recheck the current settings immediately before executing a selected destination. Authorized deep links and backend authorization retain their existing meanings.
- **Design literal debt:** the current source exceeded all five checked-in SDL budgets. Migrate fixed values in globals.css and sterlingExperienceV3.css into the existing generated SDL token pipeline. Preserve every original declaration value when token references are expanded, all core scale keys, and literal fallbacks for existing CSS variables. No budget increased.
- **Stale assertions:** tests still named Sterling instead of SterlingHQ, KITE instead of Arc, GitHub delivery instead of Releases, or expected old account tabs and combined account/navigation ownership. Assert the actual named destinations, selected regions and domain events while retaining API, permission, unsaved-draft, avatar confirmation and session-revocation expectations.
- **Fixture defects:** the TV adapter test omitted the existing player stage and native-HLS helper, and the layout fixture leaked a configured PCR home after an aborted assertion. Reconstruct the actual stage and shared engine boundaries, reset per-test route preferences and exercise configured Home behavior.
- **Browser fixture corrections:** a fresh device has not opted into remembering a session. Toggle through the visible label and keyboard rather than forcing a pointer through a decorative span. Start a native drawer-close swipe on passive text rather than an interactive Pinned button. These changes preserve actual remember-device security defaults and gesture exclusion rules. PR802 explicitly introduced the product workspace introduction; its generic Kite/Echo/Space names are not account grants.

## Actual validation

- `CI=1 NO_COLOR=1 ./node_modules/.bin/vitest run --maxWorkers=4 --reporter=default --reporter=json`: **4,090 passed, zero failed, 443 files**.
- `npm run build`: TypeScript and Vite compilation passed. Existing chunk-size notices remain informational.
- Current media export/startup/security checks passed during the full suite; no new generated player source was edited by these repairs.
- CSS migration audit: **5,896 declarations equivalent** after expanding fixed aliases. 225 shared fixed tokens retained; 10 unused extracted aliases removed; 41 original literal fallbacks preserved.
- Offline Chromium 158.0.8127.0: navigation/account/gesture/PCR **10/10**, public login and information **5/5** at 320/390/768/1024/1440 px, including pointer and keyboard remember-choice interaction. The six-width navigation group includes 375/390/430/1280/1600/1920 px.
- The system Chromium launcher was broken; the initial browser launch failure is infrastructure evidence. Browser checks used a separately installed isolated headless runtime with normal web-security and site isolation settings. Do not interpret them as physical iPhone or real broker acceptance.
- Full controlled media browser acceptance is a separate running check; no result claimed here yet.

| Literal category | Before | After | Existing limit |
| --- | ---: | ---: | ---: |
| Hex colour | 1512 | 1295 | 1422 |
| RGB/HSL colour | 434 | 359 | 385 |
| Numeric font size | 1980 | 1861 | 1905 |
| Numeric z-index | 182 | 156 | 179 |
| Numeric radius | 1162 | 1024 | 1052 |

## Recorded failure coverage

This table counts the original application/test regressions; the separate missing asset transfer is excluded. All cases pass in the full final run.

| Test file | Before failed | After failed |
| --- | ---: | ---: |
| `tests/sdl.test.ts` | 1 | 0 |
| `src/components/__tests__/SterlingFooter.test.tsx` | 1 | 0 |
| `src/components/admin/BrokerAccountsStudio.test.tsx` | 1 | 0 |
| `src/components/admin/TelegramAccessHub.test.tsx` | 8 | 0 |
| `src/control/__tests__/control.test.tsx` | 1 | 0 |
| `src/styles/__tests__/magicTheme.test.ts` | 1 | 0 |
| `src/styles/__tests__/stellarTheme.test.ts` | 1 | 0 |
| `src/components/auth/__tests__/PreferenceGate.notice.test.tsx` | 1 | 0 |
| `src/components/auth/__tests__/SterlingPublicFrame.test.tsx` | 2 | 0 |
| `src/components/icons8/__tests__/SterlingGlyphIcons.test.tsx` | 2 | 0 |
| `src/components/stellar/__tests__/StellarAppShell.test.tsx` | 1 | 0 |
| `src/components/stellar/__tests__/StellarHome.test.tsx` | 1 | 0 |
| `src/components/stellar/__tests__/StellarRail.test.tsx` | 2 | 0 |
| `src/components/stellar/__tests__/stellarPreferences.test.ts` | 1 | 0 |
| `src/components/kite/__tests__/ConnectPane.settings-hub.test.tsx` | 1 | 0 |
| `src/components/kite/__tests__/ExperienceFeatures.test.tsx` | 5 | 0 |
| `src/components/kite/__tests__/KiteChromeRegression.test.ts` | 1 | 0 |
| `src/components/kite/__tests__/KiteCommandPalette.test.tsx` | 1 | 0 |
| `src/components/kite/__tests__/KiteLayout.workspace.test.tsx` | 7 | 0 |
| `src/components/kite/__tests__/KiteLoginModal.test.tsx` | 1 | 0 |
| `src/components/kite/__tests__/MobileExperienceMenu.test.tsx` | 1 | 0 |
| `src/components/kite/__tests__/MyTelegramCard.test.tsx` | 1 | 0 |
| `src/components/kite/__tests__/ProfileMenu.media.test.tsx` | 9 | 0 |
| `src/components/kite/__tests__/PushSettings.display.test.tsx` | 1 | 0 |
| `src/components/tv/__tests__/MobileThemes.test.ts` | 6 | 0 |

## Evidence checksums

Log paths below are relative to the isolated repair workspace, not production. These hashes identify the retained local evidence and are not deployment receipts.

- `baseline-regression.json`: SHA256 `57fde0c334c6650b6ac2d03930a560138fb878df5665703893795cfa518e96b0` (1868977 bytes).
- `final-regression.json`: SHA256 `76dbdbdb67f6f7358eb50739f7b62ce704e1405d0259a65ef62fc2fff879bc2d` (1401658 bytes).
- `build-repaired-final.log`: SHA256 `656983590e9a0ec8cb0924d1653bf24f5f350e23b0f80a9a585e6617299eba45` (24275 bytes).
- `browser-acceptance-final.log`: SHA256 `893f0c5c61a53e8234983ec956e27faef4ab74b0b26fa9aeadf9cb6c3c5e9701` (20865 bytes).
- `browser-login-final.log`: SHA256 `4f03e8af0ef03026079365d0ca026e9ca48cfcf98d74228252bcc2a2e5df6a68` (960 bytes).

## Release boundary and next operator action

Last supplied host identities remain frontend `c8c30e39cdf85073c0dc7a14f2ff610e9bec1111` on local/dev/public and backend `da35478086d324173b2033c01e79681c234f8845`. Backend PID 2803 and web PID 506884 were active in that receipt. SAFE_MODE and the kill switch remain engaged with latched STORAGE_UNAVAILABLE.

The operator preserved the TV template (SHA256 `eda70599166f63c11c989f2617239e8377eabdd5de1ddc76fc12cb8ef212d5ea`, Git blob `b0b1d6f60afc69cf0dde5bab9fc2e5d594d30e6c`) and generated manager in `.runtime/maintenance-evidence/release-preserve-20261124-_xzkcvpb`. The local TV source matches the published c8c30e39 version. Do not overwrite it or run an older main deployment wrapper.

This session changed no production source, credentials, grants, safety controls, services, orders or positions. No hosted-CI or independent certification is claimed. The compile-only local bundle has no backend source fingerprint because the backend Python tree was not materialized; it must **not** be used as a promotion artifact. Build the exact reviewed commit in the full Git repository on the encrypted SD, complete media/private-template reconciliation, and use the existing guarded publisher with signed local/dev/public readback. Keep PR808 distinct from deployment until that receipt exists.

Live KITE tracking is unavailable; reconcile `pending:pr808-regression-repairs-20261125` from the saved pending record when the configured runtime is accessible.
