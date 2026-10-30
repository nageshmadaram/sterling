# Sterling light/dark theme consistency audit — 2026-10-30

**Repository:** `nageshmadaram/sterling`  
**Original baseline:** main `5e66c7655affcc6ad54bbf9b3ab9c894f2ab149b`; rebased candidate must preserve newer mainline GPT-removal changes.  
**Fix branch:** `audit/theme-consistency-20261030`  
**Decision:** PARTIAL SOURCE REMEDIATION; COMPLETE VISUAL CERTIFICATION NOT ACHIEVED.

## Evidence standard

- **Confirmed** means an exact source rule or a mathematically computed WCAG contrast ratio was observed.
- **Addressed in source** means an implementation exists on the fix branch; it is NOT evidence of a successful browser or device test.
- **Pending** means no screenshot/contrast measurement has been executed for that state.
- **Unknown** is explicitly retained for raster artwork, gradients, canvas/chart rendering, image overlays and device-specific behavior.
- Literal hex values in a centralized token definition are intentional. The requirement is to remove unscoped theme-breaking literals from consumers, not delete the palette itself.

## Audited source and findings

| Component / route | Screenshot reference | Severity | Confirmed issue and root cause | Before → source change | Verification |
|---|---|---|---|---|---|
| Primary accent fills; KITE buttons / interactive controls | `theme-contrast/kite-light-390/1440.png` (pending) | High | Existing token test explicitly expected 7 light accent fills below 4.5:1 against white text | `--k-blue #4184f3`: 3.61:1 → `#245fdb`: 5.62:1; `--k-green #4caf50`: 2.78:1 → `#277d38`: 5.15:1. Also adjusted `blue-kite`, `brand`, `orange`, `warn`, `amber-3` | New no-allowlist token test added; not yet executed |
| Secondary/muted text; KITE panes, labels, cards | `theme-contrast/kite-light-390/1440.png` (pending) | High | 12 light text tokens fail 4.5:1 on the existing common light surfaces | `ink-5`, `ink-6`, `dim`, `dim-2`, `ink-slate-4`, `faint`, `faint-2..6`, `ink-7` moved to accessible greys; `ink-slate-3` further adjusted for hover | Token-level 4.5:1 checks on root/card/hover added |
| Other accent tokens (charts, badges, text) across `/kite` | Not captured | High (candidate) | 21 additional light-mode accent values have less than 4.5:1 contrast on white **if used as normal text**; usage differs between chart marks and text and must be classified before editing | Do not globally darken chart/brand fills. Audit each actual foreground/background pairing and add separate accessible text tokens where necessary | Unresolved; static ratio verified, runtime usage unknown |
| Shared workspace shell / `/`, `/kite`, `/administration`, `/tv`, `/radio` | `theme-contrast/{route}-{mode}-{width}.png` (pending) | Medium | `copilotPolish.css` duplicated light/dark hardcoded canvas, line, hover, modal-shadow rules | Replaced with central `--k-*` surface/border/ink roles and theme-responsive shadows | Static diff only |
| Retired GPT appearance; `/kite` | Not applicable | Closed / removed | The GPT-specific appearance was removed from newer main by user request | The audit branch preserves the deletion of `gpt.css`, its routing import and the obsolete polish override after reconciliation | Source-level verification only |
| TV/Radio header search and mobile portal; `/tv`, `/radio` | `theme-contrast/{tv,radio}-light-390/1440.png` (pending; shell fixture only) | High (prior regression) | Light product appearance must override player-skin dark search colors; old default search had been fixed separately in merged PR #326 | Retained existing light override, removed local light fallbacks and used `--k-ink-slate-3` for muted search text | Existing media search unit tests; no new actual-player screenshot yet |
| Embedded light-mode media palette; `/tv` and `/radio` | Actual player screenshot pending | Medium | Repeated inline colors for canvas, subdued text, borders, selected transport and playback foreground in `frontend/public/media/color-scheme.css` | Retained identical color values as centralized scoped `--media-*` CSS variables and reused existing `--text-primary`/`--border`; new static contract protects the change | Static diff complete; full media browser suite added to PR CI, still unexecuted |
| All native media skins, artwork, EPG, queue, timers, fullscreen/PiP | Not captured | High | Large legacy CSS still has hardcoded color rules; static inspection cannot distinguish intended native player color from theme-breaking color | No global replacement without rendered evidence | Unresolved |
| Embedded backend Telegram UI / `/tma` and operator HTML | Not captured | High | Independently embedded HTML/CSS must be tested separately from React theme tokens | Added source inventory coverage, not remediated | Unresolved |
| React Native mobile app (`mobile/`), all routes | Not captured | High | **Confirmed baseline:** all screens previously consumed a fixed dark palette although the store exposed `light` and `grey` | Converted shared native palette and root, tabs, market, settings (including accessible appearance selector), header, login, metric cards and order modal to reactive light/dark/grey colors; fixed contrast on native text/accents; source test added | Source fixed; Expo visual test and TypeScript CI pending |
| Charts/canvas, SVGs, video overlays, skeletons, imagery and animations | Not captured | High | Computed DOM text scans cannot measure rasterized/chart text or pixels over photographs | Dedicated manual/visual pixel inspection required | Unresolved |
| Dialogs, overlays, popovers, tooltips, focus, loading, disabled, error and permission states | Not captured | High | State transitions are not enumerated simply by visiting routes | Expand browser state matrix and accessible contrast checks | Unresolved |

## Dynamic test matrix added

`frontend/e2e/theme-contrast.spec.ts` defines **5 top-level paths × 2 themes × 2 viewport widths = 20** chromium-visible test cases per browser project, generating PNG screenshot and JSON contrast attachments. It checks rendered shell text/placeholder contrast, records unknown backgrounds, and rejects computed values below 4.5:1. Widths: **390 px mobile; 1440 px desktop**. It also collects uncaught page errors.

**Critical boundary:** for TV/Radio the new spec stubs the embedded media HTML. Thus TV/Radio screenshots measure the host shell, **not** actual native media players. The real-player `frontend/e2e/media/spotify.spec.ts` and physical device snapshots remain mandatory.

The dedicated media-player CI job executes the existing actual TV/Radio browser suite. No executable runner results are available as of this update.

The theme literal inventory script `frontend/scripts/audit-theme-colors.mjs` scans React, CSS, public media, native mobile and selected embedded backend UIs. It creates `theme-audit-output/theme-literals.json` and `.md` with file, line and candidate literal. Counts are unknown until execution, and not all hardcoded literals are bugs.

## Acceptance criteria — outstanding

- [ ] Frontend TypeScript/build and targeted Vitest finish successfully with logs.
- [ ] Actual rendered desktop/mobile dark/light screenshot matrix has been executed and inspected.
- [ ] Full actual-player TV/Radio visual/interaction matrix has passed.
- [ ] Every route, modal and interactive state enumerated; screenshots referenced in a manifest.
- [ ] Runtime foreground/background contrast violations are zero on all sampled states, with no unreviewed unknowns.
- [ ] Source literal inventory triaged; theme-breaking consumers migrated to tokens with documented exceptions for assets and palette definitions.
- [ ] Native Expo visual verification on real devices (reactive native source fixes committed; typecheck/contrast tests queued), and independent embedded HTML fully examined.
- [ ] Cross-browser and physical-device review completed.
- [ ] Only then consider merging and independently verifying published SHA/Cloudflare/mobile. No merge/deployment implied by this report.

**Root failure modes to guard:** (1) unscoped hardcoded text colors on dynamic dark surfaces; (2) independent `data-theme` vs embedded `data-color-scheme` channels; (3) translucent/gradient foregrounds escaping static contrast tests; (4) treating token checks or mock iframe screenshots as end-to-end evidence.
