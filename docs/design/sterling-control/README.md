# Sterling Control implementation and review

Branch: `feat/sterling-control`. The original implementation at `28f2b80e1` was reconciled with current main `86ebbaa56` (PR #669), preserving mandatory MFA, Meridian, the saved startup chooser, Options Intelligence opt-in, payoff research and current release controls. The user authorized source publication, merge and deployment. Deployment status and actual checks are recorded in `validation.md`.

## Runtime and design decisions

The runtime is `main.tsx → App → LoginGate → WorkspaceRouter → KiteRuntime → Dashboard → SimpleTerminal → KiteTab`. Control uses the domain-owned workbench composition (`StellarAppShell` and `StellarKiteLayout`), with a separate palette, Home, navigation and page headers. It does not activate the old terminal dock tree or the similarly named retired rail. Existing page components receive the new neutral contract through `useStellarTheme`'s shared workbench predicate. This deliberately retains their data subscriptions, draft state, permission checks and order handlers.

The audited baseline contains hundreds of UI artifacts. A shared theme adoption is distinct from redesigning every field and testing every conditional workflow. The preservation ledger below and the source inventory retain that distinction. Unverified states must not be described as complete.

SDL remains the token authority. `src/sdl/tokens.ts` generates `tokens.css`; `controlTheme.ts` maps legacy neutral namespaces to SDL. `control.css` supplies Control composition and geometry. Existing Stellar/Magic/Europe choices remain available and saved appearance packages are not rewritten. Fresh appearance profiles default to Control; explicit saved appearances are retained. Select **Sterling Control** or **Sterling Control Dark** in Account → Appearance; existing people retain their explicit theme choice. No fonts or artwork are downloaded by this theme.

Kumo was evaluated as a reference rather than a new dependency: this React 19 application already has SDL controls, native elements and shared dialog/draft infrastructure. Adding another component provider, token authority and overlay manager would duplicate these responsibilities. Control adopts restrained surfaces, resource navigation and progressive disclosure using SDL. A future Kumo adoption would require a separate primitive-by-primitive replacement with focus, layering and theme compatibility tests.

## Navigation and route mapping

`src/control/navigation.ts` defines Control destinations and filters the same list for the sidebar and command palette. Workspace grants plus visibility gate Trading, Echo and Space. Verified Integration viewing gates GitHub independently of Kite; administrator authority gates People & access. Account tiers create no authority. `WorkspaceRouter` still enforces direct routes and backend APIs remain authoritative.

| Group | Destination | Canonical route / existing owner |
|---|---|---|
| Home | Home | `/hub` → `ControlHome`; `/` retains the established administrator landing |
| Trading | Overview | `/kite?page=dashboard` → account/market overview |
| Trading | Positions, Orders, Holdings | `/kite?page=positions`, `orders`, `holdings` → existing ledgers and details |
| Trading | Account tools | `/kite?page=more` → Bids, Funds, Mutual funds, Alerts, Operations, Price rules |
| Trading | Settings, Help | `/kite?page=connect`, `help` → existing configuration registry and help |
| Research | Options Intelligence | `/kite?page=options-intelligence` → existing research owner, only after Extended opt-in |
| Research | PCR, Astrology | `/kite?page=pcr`, `astro` → existing analytical owners |
| Research | Backtest | `/kite?page=backtest` → Strategy research / Historical runs local tabs |
| Research | Data | `/kite?page=data` → Historical storage / Market data local tabs |
| Echo | Echo | `/radio` → authorized persistent Radio player |
| Space | Space | `/tv` → authorized persistent TV player |
| Work & Delivery | To-do, Release notes | `/kite?page=todo`, `changelog` → existing work/release owners |
| Work & Delivery | GitHub delivery | `/github` → scoped report, without mounting Kite |
| Administration | People & access | `/administration` → directory, user detail, access, broker/GitHub/Telegram connections |
| Personal account | Profile, Security & sessions, Appearance | Account dialog; separate from resource/workspace navigation |

Backtest/Data are not removed tools: the old `More → Backtest` and `More → Data` selections become aliases to the corresponding local resource tab. Direct links `?page=more&tab=backtest` and `?page=more&tab=data` resolve to `backtest&tab=legacy` and `data&tab=market`. Legacy `pr-report` selections remain functional; Control's navigation links use the independently authorized `/github` destination.

Navigation has native links for copy/open-new-tab, current-page markers, labelled collapse controls, a text filter and a keyboard command palette (`Ctrl/⌘ K`, arrows, Enter, Escape). Phones use the existing trapped drawer and Back layer. Page selection is written to history after domain acceptance; canceled draft navigation does not advance selection. Account settings remain in the account menu. Local tabs and resource details retain their existing owners.

## Preference migration

The migration is additive and idempotent. Existing appearance, experience options, chart studies and legacy layout records are preserved. Portable workbench layout now travels inside the existing owner-scoped `sterling_appearance_v1` package: sidebar/group expansion, density and research/terminal visibility. Legacy device-local layout is claimed once by its original authenticated owner (or the first owner of an unclaimed legacy layout); another account starts with defaults and restores only its own hydrated package. Replay selection, drafts, orders and account data are never transported. Old packages without `workbench` remain valid. The legacy key is retained for rollback.

Control derives its shortcuts and hidden tools from the existing experience model. A custom cross-group order appears in a single Your shortcuts section, preserving its sequence without duplicate destinations. It reuses existing collapse/density preferences. Its saved group expansion map is added within the existing local workbench preference record, deriving Trading/Research from their prior groups and Work & Delivery from System when no Control value exists. Original expansion keys remain intact. This local workbench record follows the existing device-local persistence policy; it is not newly claimed to synchronize across devices.

More/Data and More/Backtest migrate to canonical module/local-tab selections. The original tools are retained. Other themes keep their established composition and legacy links. Chart appearance and saved studies are untouched. The media bridge sends only validated neutral colors, local font names and bounded radius values; player state, queue and transport semantics are not part of the material message.

Component contracts are documented in [components.md](components.md); the complete SDL export is [tokens.json](tokens.json).

## Shared components and behavior

New pages use `PageHeader`, `PageTemplate`, SDL `Button`, `Tabs` and existing SDL controls. The page template supports overview, resource list/detail, analysis, trading, settings, setup, directory, media, activity and recovery composition; a variant is a layout contract, not proof that a workflow has been manually redesigned.

Existing shared workbench components provide the resource toolbar, summary, observed snapshot/freshness, data states, row actions, detail dialogs and account panels. Control raises supporting/operational text to at least its 12px token, uses a 14px/20px base and 24px/32px page headings, 36px controls and 44px phone/touch navigation. Financial figures use tabular numerals; missing observations use an em dash rather than a measured zero. Data scrolling remains inside named, keyboard-focusable regions. Phone workspace controls wrap rather than shrink the whole application.

Buttons expose disabled/pending state. Tabs use roving focus, arrows and Home/End; search uses the existing combobox/listbox contract. Links retain native modified-click behavior. Shared fields link labels/help/errors. Dialogs and drawers now use the same `useModalLayer` stack as profile, commands and workbench details: topmost Escape, trapping, scroll lock, lower-layer inertness and opener restoration. The existing mobile Back manager remains the sole Back owner. Native account menus retain browser dialog behavior.

SDL provides named layers above retained ticket layers (`popover 100110`, `overlay 210000`, `toast 220000`, `banner 230000`). The shared stack assigns each nested portalled dialog a layer above its parent and restores the owner's style on exit. Appearance previews and confirmations join the existing profile/details stack, with topmost Escape/Back, lower-panel inertness and opener restoration. Legacy domain overlays retain their domain handlers and named layer aliases; the shared manager does not replace order execution semantics.

## Trading and operational boundaries

No broker API, backend authorization, risk, admission, execution, protection, release compatibility or simulation grant was changed. Existing Broker/Simulation book labels and prominent broker/feed/routing state remain visible. Manual ticket handoffs and practice-only engine restrictions retain their original handlers. Existing acknowledgement/reconciliation, unknown outcome, protection and safe-fetch/deployed semantics are covered by targeted regression suites; synthetic tests do not establish live account truth.

The new presentation tokens distinguish success, warning, danger, information, unknown, stale, partial, blocked, halted and reconciling. Tokens do not synthesize those states or turn an HTTP acceptance into a fill. No `--accent`, BUY/SELL, P&L, Kite orange/blue or study/candle palette is mapped to the violet utility action. Only chart neutrals are passed to the existing chart adapter. Real broker, release, authenticator/provider and media acceptance requires the actual authenticated environment.

## Native mobile adaptation plan

The separate native app is not changed by responsive CSS. Export SDL semantic colors/spacing/type roles to a versioned native token object, map them to the app's existing theme provider, and preserve native navigation/Back and permission owners. Use a single root workspace drawer/tab model, local resource navigation and a separate account stack. Preserve queue/player ownership and lifecycle on app pause/resume, one active touch player, 44px-equivalent targets, Dynamic Type, VoiceOver/TalkBack, reduced motion and safe-area handling. Test grant revocation, deep links, MFA/broker handoff and drafts on physical iOS/Android devices before release. No native binary or deployment is included here.

## Review and verification

Build with `npm --prefix frontend run build`. Start the isolated, read-only synthetic review with `npm --prefix frontend run preview:control`; open `http://localhost:5186/hub`. The server binds only loopback and never proxies to live services. Its on-screen review notice identifies synthetic records; all business mutations return 423. Review preference changes are isolated in-memory. Unsupported services deliberately report unavailable rather than fake successful operations. To inspect the real authenticated environment, use its normal server with this candidate build after the usual compatibility process.

1. Open Home in the isolated review. Check available workspaces, then open Trading. Expect observed synthetic balances, current book and “Live routing off”.
2. Use sidebar links or `Ctrl/⌘ K`; open Positions, Orders, Backtest and Data. Check URL/history, local tabs, filters and missing/empty/error labels. No business mutation is available in the isolated preview.
3. In Account → Appearance, switch Control Light/Dark, reload and inspect account/security panels. Verify theme persistence and retained explicit preferences.
4. At 320/390/768px, open/close the drawer using keyboard and Back. Check visible labels, touch targets, wrapped controls and contained table scrolling. Check zoom and reduced motion.
5. Review People & access with synthetic fixtures; edit an unsaved account template and cancel dismissal. Expect the draft to remain. Grant visibility and direct-route denial are tested independently.
6. Run the real media fixture suite to verify actual protected template material, source validation and playback continuity. The isolated review server does not simulate complete live media or provider integrations.

Actual results and remaining gaps are recorded in `validation.md` and `feature-preservation.md`. Source publication and deployment evidence are recorded separately in the validation report.

## Representative rendering

![Control Home, light](screenshots/control-home-light.png)

![Control trading, dark](screenshots/control-trading-dark.png)

![Control phone navigation](screenshots/control-phone-navigation.png)
