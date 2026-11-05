# Stellar theme — Sterling UI upgrade and acceptance record

Date: 2026-11-05
Branch: `feature/stellar-theme-20261105`
Status: **source implementation in review; browser acceptance and release unverified**

## Scope and ownership

Stellar is a new, original, opt-in design theme for **Sterling**. A third-party financial website was consulted for general UI/UX direction only. **No third-party logos, names, illustrations, screenshots, proprietary source, layout assets, brand marks, or downloaded SF Pro files have been introduced.** Sterling's own name, workspace icons, Icons8 attribution obligations, and control hierarchy remain.

Palette choices, layout refinements and CSS selectors are developed specifically for Sterling; they are not a port of another application's screen structures. Only existing Sterling typography/runtime font stacks are used. The already-integrated Inter face has the SIL Open Font License 1.1; existing third-party notices and Icons8 attribution must remain intact.

## Theme selection and isolation

- Two unique existing-gallery entries: `stellar` (Stellar) and `stellar-dark` (Stellar Dark), family **Sterling**.
- Available in the KITE theme popup, shared account menu, and Config → Experience appearance gallery; same persistence, saved favorites, search, preview, import/export and reset behavior.
- Old presets, Hallmark, Europe, Magic, Classic Light/Dark/Grey and user's font/motion/corner options are preserved.
- No default-theme migration, backend change, service-worker change, broker feature change, or forced preference write.
- Scoped selectors use `data-appearance="stellar"` / `"stellar-dark"`. Removing selection restores the prior theme's inline state.
- Desktop and mobile use existing Sterling navigation, touch and overlay mechanics. The theme changes presentation, not workflows.

## Artifact-by-artifact implementation mapping

| Artifact | Location | Stellar behavior | Forbidden side effect |
| --- | --- | --- | --- |
| Semantic dictionary | `frontend/src/styles/stellarTheme.ts` | Neutral canvas/surfaces, text hierarchy, bronze actions, radius/shadow/transition | Red/green price, P&L, order direction, alert status |
| Preset catalog | `frontend/src/appearance/catalog.ts` | Two new appearance IDs, platform font fallback | Missing/duplicate old presets |
| Preference validation + lifecycle | `frontend/src/appearance/store.ts` | Opt-in activation, app-wide selectors, cleanup | Broker, order, session, execution state |
| Style installation | `frontend/src/styles/installThemeStylesheet.ts` | Existing theme injection adds Stellar roles | Load from external website |
| Scoped visual treatment | `frontend/src/styles/stellar.css` | Navigation, workspace chooser, forms, overlays, account/profile, settings, tables and responsive presentation | Replace icons, media artwork or workflows |
| Entrypoint | `frontend/src/main.tsx` | Load Stellar CSS in existing cascade | Replace SDL or base theme definitions |
| KITE selector | `frontend/src/components/kite/ThemeToggle.tsx` | Keyboard-accessible checked options | Alter other selector semantics |
| Shared menu | `frontend/src/components/AccountMenu.tsx` | Both variants available across workspaces | Lose Icons8 attribution or profile avatar shape |
| Chart | `frontend/src/components/kite/InstrumentPane.tsx` | Override backgrounds, grid neutral borders/text only | Modify indicators, financial series or execution |
| Media iframe bridge | `frontend/src/components/media/useMediaMaterial.ts` | Allowlisted presentation-only material data | Media state, playback, playlist or network behavior |
| Media material receiver | `frontend/public/media/color-scheme.js` | Recognize Stellar IDs, bounded validation, clear on exit | Unverified iframe command paths |
| Media CSS | `frontend/public/media/color-scheme.css` | Match surrounding player surfaces; preserve artwork/video | Force all players to same transport/art color |
| Unit coverage | `frontend/src/styles/__tests__/stellarTheme.test.ts` | IDs, contrast, token parity, safety, isolation, media protocol | Claim visual acceptance based on jsdom alone |
| Menu tests | `frontend/src/components/kite/__tests__/ThemeToggle.menu.test.tsx` | Keyboard order, checked state, persistence | Break Europe/Magic selections |
| Browser matrix | `frontend/e2e/theme-contrast.spec.ts` | 5 routes × 2 Stellar modes × 2 widths | Treat mocked TV/Radio player as real media QA |

## Palette: original Stellar design tokens

| Role | Light | Dark |
| --- | --- | --- |
| Canvas | `#f7f5f1` | `#0c0c0d` |
| Card | `#fffefa` | `#1c1b1d` |
| Inset | `#f0ece5` | `#29282a` |
| Primary text | `#201a16` | `#f4f2ef` |
| Secondary text | `#514a44` | `#d3cdc6` |
| Bronze action | `#92502b` | `#dea073` |
| Action inverse text | `#ffffff` | `#20140f` |
| Border | `#d6ccc0` | `#484144` |

These values are **not** a replacement for Sterling's canonical success/error/buy/sell, strategy indicator, signal, stop/exit or P&L colors. KITE's orange/blue identity remains. Echo and Space retain their original accent roles.

Typography uses system SF on installed Apple platforms through `-apple-system`; Inter is the fallback. No SF Pro distribution or new font download.

## Release / evidence gates

1. **Typecheck** and built bundle (must run).
2. **Unit tests**: Stellar, appearance package compatibility, Magic/Europe preservation, theme selector keyboard tests (must run).
3. **Playwright**: light/dark, 390px and 1440px, routes Home/KITE/Administration/Space/Echo; screenshot, contrast, page errors, switch/reset (must run).
4. **True media player QA**: both players with real playable fixtures and stalled-stream conditions; verify switching theme does not change transport, streaming state, channel/station delist, playback recovery or wind-down controls (not covered by mocked-theme e2e).
5. **Manual touch + accessibility**: focus handling, 320–412px widths, landscape, iOS/Android safe areas, 200% zoom and reduced motion.
6. **Security**: verify no impact on backend API, broker tokens, permission controls, order state and SHADOW-only/live-off gates.
7. **Deployment**: no automatic merge/deploy solely on design intent. Require green CI, published SHA confirmation, local & Cloudflare visual smoke, and ability to revert to Classic theme.

### Acceptance policy

A successful source change is **not** proof of complete end-to-end UI coverage or deployment. The branch remains in review until build, automated results and rendered-device evidence are actually observed.

## 2026-11-05 follow-up: source safety fixes

- **Financial accent isolation:** Stellar's semantic role aliases no longer remap the legacy `--accent`. Existing `globals.css` defines it as BUY/profit green, and `terminalUI.ts` uses it as the green fallback. Recoloring this role bronze would have violated financial semantics. The global `--k-on-accent` alias is also removed to keep canonical Kite filled-control inverse text unchanged.
- **Contrast correction:** light `text-disabled` is `#6d655d`, replacing `#736c65`, which measured only approximately 4.39:1 against the light inset background. The new pair exceeds 4.8:1.
- **Media isolation:** Stellar uses a dedicated allowlisted embedded-player material scope instead of inheriting all Hallmark-wide overrides. It avoids globally forcing image-overlay `.text-white` labels or native transport/control colors, while retaining neutral shell/panel matching. The material bridge continues clearing presentation variables on theme exit.
- **Regression tests:** Added complete text-role/surface AA comparisons, protected market token assertions, and iframe material propagation/reset tests. Added `frontend/scripts/verify-stellar-theme.mjs` for dependency-free static verification.
- **Source audit:** light/dark dictionaries have matching token roles, catalog IDs are unique, styling is scoped, no third-party brand assets or external font downloads are introduced.
- **CI evidence:** GitHub Actions workflows on the Stellar PR and the current `main` head both fail within seconds; inspected jobs do not expose executed test steps. The precise account/runner failure reason is **unverified**. Do not interpret these statuses as passing tests or as code-specific failures.

### Local verification commands (not yet executed in a working checkout)

```bash
cd ~/Sterling
git fetch origin feature/stellar-theme-20261105
# Use a separate clean worktree to avoid disrupting the running backend:
git worktree add --detach ../Sterling-stellar-QA origin/feature/stellar-theme-20261105
cd ../Sterling-stellar-QA
node frontend/scripts/verify-stellar-theme.mjs
cd frontend
npm ci
npm run build
npx vitest run src/styles/__tests__/stellarTheme.test.ts src/components/media/__tests__/useMediaMaterial.test.tsx src/components/kite/__tests__/ThemeToggle.menu.test.tsx
npx playwright test e2e/theme-contrast.spec.ts --project=chromium
```

Do not start or restart Sterling services from this worktree. Full acceptance requires actual native, TV/Radio playback, browser visual and release-gate evidence.

### Native appearance restoration

The native application now keeps the selected theme in device-local AsyncStorage through `mobile/src/services/themePreference.ts`, hydrates it in `mobile/app/_layout.tsx`, and saves selections from `mobile/src/components/ThemePicker.tsx`. Stored IDs are validated; corrupt or inaccessible storage safely falls back to the standard existing theme. Hydration does not overwrite a change made after initialization begins.

Only the appearance identifier is persisted. Broker credentials, trading mode, orders and backend preferences are never included. `mobile/tests/theme-preference.test.ts` covers allowed IDs, cold-start restoration, corrupt values, and storage failures. Native rendered-device validation remains outstanding.

### Native theme race and operational-color hardening

- Theme hydration now captures `themeRevision` before asynchronous device storage reads and applies the saved value only if that revision is unchanged. Reselecting the current visible mode still increments the revision, preventing a late storage read from undoing deliberate user input.
- Device-local writes are serialized so rapid user choices persist in click order. `mobile/tests/theme-preference.test.ts` covers a deferred prior write, while `mobile/tests/theme-selection.test.ts` covers revision semantics and the Classic Light/Dark/Grey cycle.
- Global `--sdl-text-on-accent` is not changed. The paired inverse text for the bronze action background is scoped to Stellar's Home/Administration chrome, while KITE, Echo and Space retain the same workspace-specific action/transport colors.
- Bronze CSS `accent-color` now applies only to appearance settings/account controls. Market- or risk-significant progress indicators, order inputs and playback range controls are not force-colored by the theme. `frontend/scripts/verify-stellar-theme.mjs` and unit assertions guard against regression.

**Static/source verification does not prove all rendered components satisfy contrast or safe focus/keyboard behavior.** Run compiled/unit/native/browser/media acceptance before merge; never treat the failing GitHub Actions status as a green CI result.

### Static follow-up audit — 2026-11-05

Source inspection of this feature branch confirmed:
- Light/dark token schemas match; **44 inherited neutral mappings** point to defined roles.
- **30** primary/secondary/tertiary/muted/disabled text × canvas/card/inset pairs achieve at least **4.68:1** static WCAG contrast.
- Catalog IDs are unique; the checked Stellar CSS has no external fonts/images/brand references.
- Financial/status roles are not remapped to bronze.
- Home/Administration's `--sdl-accent` uses the contrast-validated `--k-brand-fill`, and its foreground uses the same `--k-on-accent` passed to the fill algorithm. Custom dark grays near `#7c7c7c` are a counterexample to using a different warmer foreground.
- KITE/Echo/Space retain their native SDL accents (explicit Playwright assertions). Browser fixture no longer reseeds preferences on reload and waits for a server-acknowledged selected theme.
- Native theme preference hydration uses a selection revision, and concurrent local storage writes are serialized to avoid user-choice rollback.

**Evidence limitation:** these are source and mathematical checks. They are not proof that compiled, network-integrated, responsive or media-player test suites passed. Both this PR and the current main branch show GitHub Actions jobs failing without exposed execution steps; precise account/runner cause remains unknown.

### CI blockage and source-guard strengthening — 2026-11-05

- Refined `frontend/scripts/verify-stellar-theme.mjs` to reject any CSS `@import`, `@font-face` or `url(...)`, not only remote HTTP URL constructs. This closes a regular-expression blind spot in the font/asset source safeguard.
- Confirmed the current Stellar code imports no Investology branding or remote fonts in its theme source; it continues using Sterling-owned interface assets and installed font stacks.
- GitHub Actions workflows remain unsuccessful without reliable executed-job evidence. Source inspections and contrast checks **do not** establish build or browser pass status. Leave PR #522 in draft and retain independent broker safety authorization and rollout gates.

### Media and validation follow-up — 2026-11-05

- Added `frontend/e2e/media/stellar-material.spec.ts`: loads both canonical private TV/Radio player documents through the existing loopback preview and opaque-origin iframe harness. Tests Stellar light/dark material propagation, rendered player-shell colors, restoration to default material, and fail-closed rejection of malformed media CSS token input. External streams are blocked, so this is **not proof of playback continuity**.
- Fixed `frontend/public/media/color-scheme.css`: the former global material-input rule also forced style onto volume and seek range sliders. Stellar now excludes range, checkbox, radio, color, file, image, submit, button, reset and hidden inputs from neutral text-field styling. Hallmark rules remain untouched.
- Fixed `frontend/src/styles/stellar.css` and embedded-player CSS: removed blanket input border-color assignment to preserve existing `aria-invalid`/broker/replay validation error borders.
- Expanded the theme workflow's PR file triggers to include appearance catalog/storage, AccountMenu, Kite ThemeToggle and InstrumentPane, WorkspaceRouter, SDL tokens, main entrypoint, and the core base-theme store. The existing media e2e job discovers the new actual-player spec.
- Strengthened `frontend/scripts/verify-stellar-theme.mjs` to assert all 44 shared neutral alias mappings resolve to Stellar roles, and that non-text native action controls cannot be swept into generic form styling.

**Static recheck (source inspection, not a test runner):** 21 hex colour roles per variant; 44 shared neutral aliases matched, 30 text/surface contrast pairs at >=4.68:1, six additional native action types excluded from both styling layers. All inspected assertions passed. GitHub Actions still has no passing executed evidence. No merge, deployment, publication, or live execution authorization is asserted.

To execute actual-player UI tests in a fully provisioned isolated checkout (without starting Sterling trading services):

```bash
cd frontend
npm ci
npm run e2e:media -- --grep 'Stellar material variants'
```

Run the full `npm run e2e:media` before release, not only the Stellar-specific subset. The media preview must be able to read `../backend/app/media_templates/` and the frontend media build dependencies.

### Native mobile theme persistence closure — 2026-11-05

**Defect:** Device-local persistence was previously wired to `ThemePicker` only. Store-level `toggleTheme()` and alternative appearance controls updated the in-memory palette but did not save their new value. After app restart, the previous stored palette could return.

**Fix:** `watchNativeThemeSelections()` now subscribes to `themeRevision` from the native store. The root app installs/removes this observer over its lifecycle; ThemePicker no longer performs a second write. Both `setTheme` and `toggleTheme` are now persisted using the existing serial-write queue. The native store uses `NativeThemeName` from the canonical palette to avoid union-type drift.

**Hydration safety:** `restoreNativeThemeIfUntouched(saved, initialRevision)` is fail-closed. It refuses invalid or null values and ignores asynchronous storage reads once a newer selection occurred. Even reselecting the same visible theme increments `themeRevision` and defeats stale hydration. Native unit tests cover same-theme reselection, delayed initial read, observer unsubscribe, toggles, unrelated state changes and rapid serialized writes.

**Evidence:** Source review and numerical native palette audit found at least **5.49:1** in the nine web-equivalent primary/secondary/muted text × canvas/card/header contrast combinations for Stellar light, and **5.72:1** for Stellar dark. These are static calculations, not a passed Expo build or device screenshot. The GitHub Actions jobs remain failing without test steps, so this is NOT merge/release approval.
