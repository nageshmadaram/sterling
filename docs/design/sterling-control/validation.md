# Sterling Control validation

Implementation source commit `28f2b80e1`. Local review candidate based on `212fb795b`, branch `feat/sterling-control`. No remote CI, PR, publication, deployment or real account acceptance is implied. The live operator tracker is unavailable; the durable record is `pending:sterling-control` in `docs/ai/pending-tracking-updates.md`.

| Check | Actual result | Scope |
|---|---|---|
| Production build (`npm run build`) | Pass | Media style generation, TypeScript and production Vite compilation. Existing Browserslist, Vite native-config and chunk-size warnings remain. |
| Targeted Vitest selection | 272 passed across 32 files | Control contract/navigation/formatting/media source validation; workbench; SDL; appearance and preference ownership; authentication restore/expiry; router permission/draft paths; profile; order handoff/paper restrictions/acknowledgement; mobile Back; release guidance. |
| Control browser suite | 26 passed | Light/Dark; Home and populated trading at 390/1440px; all top-level tools; search/theme persistence; collapsed labels; denied direct routes; phone sign-in; empty/partial/offline/failed data; administration/templates/drafts at 320/768/1440px; repeated profile Back; canonical research aliases/reload. |
| Final build browser smoke | 6 passed | Home/trading/contrast and search/theme/account cases repeated after the final sidebar/preference refinements. This is six repeated cases, not six additional unique workflows. |
| Real media material/continuity suite | 2 passed | Actual private Radio/TV documents in opaque sandboxes; Control Light/Dark and Stellar material changes; malformed material refusal; restoration; local muted playback continuity. External broadcasts not tested. |
| Audit parser tests | 9 passed | Source inventory and guideline rule regressions. |
| UI guidelines | Incremental pass against explicit `GUIDELINES_BASE_REF=HEAD` | No critical findings, shell invariant failures or newly introduced regressions. Historical heuristic findings remain; this is not a complete accessibility certificate. |
| UI inventory | Generated | 535 production UI artifacts, 957 button sites, 23 forms, 382 inputs, 30 static dialog sites. Source counts are not screen or runtime coverage counts. |
| Architecture inventory | Generated; no Python parse errors | 3,059 tracked artifacts, 1,584 Python files parsed, 418 application route declarations. No application imports or broker access required. |
| SDL generator and literal budget | Pass in the Vitest foundations suite | Token CSS equals generator. No budget relaxation: numeric font literals reduced from baseline 2,361 to 2,287; numeric radius literals from 1,157 to 1,111. Both are below the committed caps. |
| Whitespace validation | Pass | `git diff --check`. |
| Isolated review server | Verified | GET session/fixture reads work; preview preference writes are echoed only in-memory; business POST returned 423. Loopback only; no proxy to real services. |

The first audit invocation could not resolve absent `origin/main`; the successful incremental check explicitly uses this checkout's baseline HEAD. Early default-theme tests exposed Classic-specific fixtures that assumed the old default; those fixtures now select Classic explicitly, and the complete 272-case selection passed. Initial phone Axe checks exposed a keyboard-inaccessible holdings scroller; it is now labelled/focusable and the browser cases pass. No failing test was disabled and no literal budget was increased.

The jsdom runs emit existing canvas and navigation-not-implemented messages; they pass assertions but do not validate bitmap rendering or full browser history by themselves. Real Chromium checks cover representative rendered charts, header/sidebar geometry, contrast, history and account behavior. Test data is synthetic and mutations are mocked or blocked.

## Rendered evidence

Screenshots below come from the running isolated synthetic preview, not a production account. The review notice stays visible. They were visually inspected along with phone trading screenshots from the browser suite.

- `screenshots/control-home-light.png`
- `screenshots/control-home-dark.png`
- `screenshots/control-trading-dark.png`
- `screenshots/control-phone-dark.png`
- `screenshots/control-phone-navigation.png`

The source inventory CSV records all production UI artifact paths and source hashes at inventory time. It explicitly does not mark them all runtime-verified. `browser-validation.txt` and `media-validation.txt` retain actual complete suite output. Full regenerable local logs remain under `work/`; browser traces/results remain under `frontend/test-results/`.

## Remaining acceptance and delivery status

The requested full all-screen/all-state completion bar is **not met**. See the feature-preservation ledger for the exact status. Outstanding work includes confirmed MFA/recovery UI contracts and implementation, full per-feature interaction/state/zoom/narrow-pane matrices, complete bespoke-overlay migration, real broker/integration/release acceptance, live owner preference migration verification and native/physical-device testing. Responsive web styling does not implement the separate native app. No synthetic green result certifies live trading, release compatibility or recovery readiness.

The candidate is prepared for local review. The original checkout is unchanged; source is in the isolated worktree. No remote PR or merge was performed. Live tracker reconciliation and published release-log verification remain pending until those systems and an actual publication are available. No user approval to deploy is requested by this candidate.
