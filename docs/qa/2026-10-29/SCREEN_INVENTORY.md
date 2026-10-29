# Sterling screen inventory — 29 October 2026

Distinct user-task navigation views, forms, detail panes and major playback views. A pane counts on desktop even when it shares a page with other panes. Mobile presentation counts separately as a review target; the same functional ID counts once in the union. Theme, orientation, filter/category values, instruments, stations, users, loading/error states, menu popovers and implementation artifacts are not additional task screens.

Top-level screens: **6** on each platform. These are containers, not six additional rows in the task inventory. Basic and Pro currently resolve to the same supported Kite terminal.

| Scope | Count |
|---|---:|
| Mobile task views | 82 |
| Desktop task views | 82 |
| Mobile + desktop review targets | 164 |
| Distinct functional task views across both | 82 |

| Area | Mobile | Desktop |
|---|---:|---:|
| Shared | 5 | 5 |
| Kite pages | 10 | 10 |
| Kite settings | 18 | 18 |
| Kite Markets | 8 | 8 |
| Kite signal boards | 4 | 4 |
| Kite detail views | 6 | 6 |
| Kite task panels | 5 | 5 |
| Kite backtest results | 4 | 4 |
| Administration | 10 | 10 |
| Echo radio | 6 | 6 |
| Space TV | 6 | 6 |

## Detailed register

| ID | Screen / task | Entry | Source |
|---|---|---|---|
| shared.sign-in | Sterling sign-in | Session missing/expired or ?sterling_login=1 | [LoginGate.tsx:100](../../../frontend/src/components/auth/LoginGate.tsx#L100) |
| shared.chooser | Workspace home / chooser | / or workspace chooser | [WorkspaceChooser.tsx:15](../../../frontend/src/components/WorkspaceChooser.tsx#L15) |
| shared.request-access | Workspace access request | Open a visible but ungranted workspace | [WorkspaceAccessRequest.tsx:5](../../../frontend/src/components/WorkspaceAccessRequest.tsx#L5) |
| shared.profile | Profile & account security | Account menu → Profile & security | [ProfileMenu.tsx:32](../../../frontend/src/components/kite/ProfileMenu.tsx#L32) |
| shared.photo-crop | Profile photo crop | Profile → Choose picture | [ProfilePhotoCropper.tsx:68](../../../frontend/src/components/kite/ProfilePhotoCropper.tsx#L68) |
| kite.dashboard | Dashboard | Kite navigation → Dashboard | [KiteTab.tsx:242](../../../frontend/src/components/kite/KiteTab.tsx#L242) |
| kite.astro | Astrology | Kite navigation → Astrology | [KiteTab.tsx:243](../../../frontend/src/components/kite/KiteTab.tsx#L243) |
| kite.pcr | PCR | Kite navigation → PCR | [KiteTab.tsx:244](../../../frontend/src/components/kite/KiteTab.tsx#L244) |
| kite.orders | Orders | Kite navigation → Orders | [KiteTab.tsx:245](../../../frontend/src/components/kite/KiteTab.tsx#L245) |
| kite.holdings | Holdings | Kite navigation → Holdings | [KiteTab.tsx:246](../../../frontend/src/components/kite/KiteTab.tsx#L246) |
| kite.positions | Positions | Kite navigation → Positions | [KiteTab.tsx:247](../../../frontend/src/components/kite/KiteTab.tsx#L247) |
| kite.journal | Journal | Kite navigation → Journal | [KiteTab.tsx:248](../../../frontend/src/components/kite/KiteTab.tsx#L248) |
| kite.data | Data | Kite navigation → Data | [KiteTab.tsx:250](../../../frontend/src/components/kite/KiteTab.tsx#L250) |
| kite.backtest | Backtest | Kite navigation → Backtest | [KiteTab.tsx:251](../../../frontend/src/components/kite/KiteTab.tsx#L251) |
| kite.help | Help | Kite navigation → Help | [KiteTab.tsx:253](../../../frontend/src/components/kite/KiteTab.tsx#L253) |
| kite.settings.account | Broker accounts | Kite → Settings → Broker accounts | [ConnectPane.tsx:1055](../../../frontend/src/components/kite/ConnectPane.tsx#L1055) |
| kite.settings.truedata | TrueData Feed | Kite → Settings → TrueData Feed | [ConnectPane.tsx:1057](../../../frontend/src/components/kite/ConnectPane.tsx#L1057) |
| kite.settings.diagnostics | Feed & API Checklist | Kite → Settings → Feed & API Checklist | [ConnectPane.tsx:1059](../../../frontend/src/components/kite/ConnectPane.tsx#L1059) |
| kite.settings.feedTest | Test data feeds | Kite → Settings → Test data feeds | [ConnectPane.tsx:1061](../../../frontend/src/components/kite/ConnectPane.tsx#L1061) |
| kite.settings.mode | Trading Config | Kite → Settings → Trading Config | [ConnectPane.tsx:1062](../../../frontend/src/components/kite/ConnectPane.tsx#L1062) |
| kite.settings.manualRules | Manual Trade | Kite → Settings → Manual Trade | [ConnectPane.tsx:1064](../../../frontend/src/components/kite/ConnectPane.tsx#L1064) |
| kite.settings.autoRules | Algo Trade | Kite → Settings → Algo Trade | [ConnectPane.tsx:1066](../../../frontend/src/components/kite/ConnectPane.tsx#L1066) |
| kite.settings.engine | SuperTrend | Kite → Settings → SuperTrend | [ConnectPane.tsx:1068](../../../frontend/src/components/kite/ConnectPane.tsx#L1068) |
| kite.settings.gammaMove | Gamma Unwind | Kite → Settings → Gamma Unwind | [ConnectPane.tsx:1070](../../../frontend/src/components/kite/ConnectPane.tsx#L1070) |
| kite.settings.snapback | Snapback | Kite → Settings → Snapback | [ConnectPane.tsx:1072](../../../frontend/src/components/kite/ConnectPane.tsx#L1072) |
| kite.settings.emaTrend | EMA Trend | Kite → Settings → EMA Trend | [ConnectPane.tsx:1074](../../../frontend/src/components/kite/ConnectPane.tsx#L1074) |
| kite.settings.priceRules | Price Rules | Kite → Settings → Price Rules | [ConnectPane.tsx:1075](../../../frontend/src/components/kite/ConnectPane.tsx#L1075) |
| kite.settings.archived | Archived | Kite → Settings → Archived | [ConnectPane.tsx:1077](../../../frontend/src/components/kite/ConnectPane.tsx#L1077) |
| kite.settings.markets | Markets & Tools | Kite → Settings → Markets & Tools | [ConnectPane.tsx:1079](../../../frontend/src/components/kite/ConnectPane.tsx#L1079) |
| kite.settings.notifications | Notifications | Kite → Settings → Notifications | [ConnectPane.tsx:1081](../../../frontend/src/components/kite/ConnectPane.tsx#L1081) |
| kite.settings.push | Push notifications | Kite → Settings → Push notifications | [ConnectPane.tsx:1083](../../../frontend/src/components/kite/ConnectPane.tsx#L1083) |
| kite.settings.experience | Experience | Kite → Settings → Experience | [ConnectPane.tsx:1084](../../../frontend/src/components/kite/ConnectPane.tsx#L1084) |
| kite.settings.dataLake | Offline Data | Kite → Settings → Offline Data | [ConnectPane.tsx:1086](../../../frontend/src/components/kite/ConnectPane.tsx#L1086) |
| kite.markets.bids | Bids | Kite → Markets → Bids | [KiteTab.tsx:69](../../../frontend/src/components/kite/KiteTab.tsx#L69) |
| kite.markets.funds | Funds | Kite → Markets → Funds | [KiteTab.tsx:70](../../../frontend/src/components/kite/KiteTab.tsx#L70) |
| kite.markets.mf | Mutual Funds | Kite → Markets → Mutual Funds | [KiteTab.tsx:71](../../../frontend/src/components/kite/KiteTab.tsx#L71) |
| kite.markets.alerts | Alerts | Kite → Markets → Alerts | [KiteTab.tsx:72](../../../frontend/src/components/kite/KiteTab.tsx#L72) |
| kite.markets.backtest | Backtest | Kite → Markets → Backtest | [KiteTab.tsx:73](../../../frontend/src/components/kite/KiteTab.tsx#L73) |
| kite.markets.data | Data | Kite → Markets → Data | [KiteTab.tsx:74](../../../frontend/src/components/kite/KiteTab.tsx#L74) |
| kite.markets.operations | Operations | Kite → Markets → Operations | [KiteTab.tsx:76](../../../frontend/src/components/kite/KiteTab.tsx#L76) |
| kite.markets.price-rules | Price Rules | Kite → Markets → Price Rules | [KiteTab.tsx:77](../../../frontend/src/components/kite/KiteTab.tsx#L77) |
| kite.signals.supertrend | SuperTrend | Kite → Signals → SuperTrend | [SignalBoard.tsx:1146](../../../frontend/src/components/kite/board/SignalBoard.tsx#L1146) |
| kite.signals.gamma-unwind | Gamma Unwind | Kite → Signals → Gamma Unwind | [GammaMoveBoard.tsx:17](../../../frontend/src/components/kite/board/GammaMoveBoard.tsx#L17) |
| kite.signals.snapback | Snapback | Kite → Signals → Snapback | [SnapbackBoard.tsx:3](../../../frontend/src/components/kite/board/SnapbackBoard.tsx#L3) |
| kite.signals.ema-trend | EMA Trend | Kite → Signals → EMA Trend | [EmaTrendBoard.tsx:2](../../../frontend/src/components/kite/board/EmaTrendBoard.tsx#L2) |
| kite.instrument.chart | Instrument chart | Open instrument → Instrument chart | [InstrumentPane.tsx:21](../../../frontend/src/components/kite/InstrumentPane.tsx#L21) |
| kite.instrument.option-chain | Option chain | Open instrument → Option chain | [InstrumentPane.tsx:21](../../../frontend/src/components/kite/InstrumentPane.tsx#L21) |
| kite.instrument.fundamentals | Fundamentals | Open instrument → Fundamentals | [InstrumentPane.tsx:21](../../../frontend/src/components/kite/InstrumentPane.tsx#L21) |
| kite.instrument.oi-change | OI change | Open instrument → OI change | [InstrumentPane.tsx:21](../../../frontend/src/components/kite/InstrumentPane.tsx#L21) |
| kite.instrument.open-interest | Open interest | Open instrument → Open interest | [InstrumentPane.tsx:21](../../../frontend/src/components/kite/InstrumentPane.tsx#L21) |
| kite.signal-detail | Signal detail / setup chart | Open a signal | [SignalDetailPane.tsx:322](../../../frontend/src/components/kite/SignalDetailPane.tsx#L322) |
| kite.watchlist | Watchlist | Kite → Watchlist | [SterlingWatchList.tsx:473](../../../frontend/src/components/kite/SterlingWatchList.tsx#L473) |
| kite.order-entry | Order entry / trading terminal | Kite → Order entry / trading terminal | [OrderWindow.tsx:14](../../../frontend/src/components/kite/OrderWindow.tsx#L14) |
| kite.basket | Order basket | Kite → Order basket | [BasketPane.tsx:19](../../../frontend/src/components/kite/BasketPane.tsx#L19) |
| kite.replay-signals | Replay signals | Kite → Replay signals | [ReplayDock.tsx:77](../../../frontend/src/components/kite/replay/ReplayDock.tsx#L77) |
| kite.replay-trades | Replay trades | Kite → Replay trades | [ReplayDock.tsx:81](../../../frontend/src/components/kite/replay/ReplayDock.tsx#L81) |
| kite.backtest.equity | Equity curve | Backtest results → Equity curve | [UnifiedBacktestPane.tsx:825](../../../frontend/src/components/backtest/UnifiedBacktestPane.tsx#L825) |
| kite.backtest.drawdown | Underwater drawdown | Backtest results → Underwater drawdown | [UnifiedBacktestPane.tsx:826](../../../frontend/src/components/backtest/UnifiedBacktestPane.tsx#L826) |
| kite.backtest.trades | Trade ledger | Backtest results → Trade ledger | [UnifiedBacktestPane.tsx:827](../../../frontend/src/components/backtest/UnifiedBacktestPane.tsx#L827) |
| kite.backtest.monte_carlo | Monte Carlo | Backtest results → Monte Carlo | [UnifiedBacktestPane.tsx:828](../../../frontend/src/components/backtest/UnifiedBacktestPane.tsx#L828) |
| admin.people | User directory | Administration → User directory | [Administration.tsx:20](../../../frontend/src/pages/Administration.tsx#L20) |
| admin.requests | Access requests | Administration → Access requests | [Administration.tsx:20](../../../frontend/src/pages/Administration.tsx#L20) |
| admin.brokers | Central broker connections | Administration → Central broker connections | [Administration.tsx:20](../../../frontend/src/pages/Administration.tsx#L20) |
| admin.accounts | Login accounts | Administration → Login accounts | [Administration.tsx:20](../../../frontend/src/pages/Administration.tsx#L20) |
| admin.user.overview | User overview | Select user → User overview | [Administration.tsx:92](../../../frontend/src/pages/Administration.tsx#L92) |
| admin.user.access | User access & permissions | Select user → User access & permissions | [Administration.tsx:98](../../../frontend/src/pages/Administration.tsx#L98) |
| admin.user.brokers | User broker assignments | Select user → User broker assignments | [Administration.tsx:99](../../../frontend/src/pages/Administration.tsx#L99) |
| admin.user.telegram | User Telegram destinations | Select user → User Telegram destinations | [Administration.tsx:100](../../../frontend/src/pages/Administration.tsx#L100) |
| admin.user.activity | User activity | Select user → User activity | [Administration.tsx:101](../../../frontend/src/pages/Administration.tsx#L101) |
| admin.create | Create user with initial permissions | Administration → Add user | [SterlingUsersPanel.tsx:151](../../../frontend/src/components/kite/SterlingUsersPanel.tsx#L151) |
| radio.home | Radio Home | Echo → Radio Home | [radio-home.js:60](../../../frontend/media/radio-home.js#L60) |
| radio.browse | Station / category results | Echo → Station / category results | [radio.html:2309](../../../backend/app/media_templates/radio.html#L2309) |
| radio.search | Radio search | Echo → Radio search | [spotify-shell.js:7](../../../frontend/media/spotify-shell.js#L7) |
| radio.library | Radio library | Echo → Radio library | [spotify-shell.js:29](../../../frontend/media/spotify-shell.js#L29) |
| radio.playing | Radio Now Playing | Mobile: expanded player / desktop: Now Playing rail | [radio.html:262](../../../backend/app/media_templates/radio.html#L262) |
| radio.receiver | Shortwave & AM receiver | Echo → Shortwave & AM receiver | [radio.html:2802](../../../backend/app/media_templates/radio.html#L2802) |
| tv.home | TV Home | Space → TV Home | [mobile.js:26](../../../frontend/tv-mobile/mobile.js#L26) |
| tv.browse | Channel / category results | Space → Channel / category results | [mobile.js:23](../../../frontend/tv-mobile/mobile.js#L23) |
| tv.search | TV search | Space → TV search | [mobile.js:24](../../../frontend/tv-mobile/mobile.js#L24) |
| tv.library | TV library | Space → TV library | [mobile.js:30](../../../frontend/tv-mobile/mobile.js#L30) |
| tv.playing | TV Now Playing | Mobile: expanded player / desktop: watch/player surface | [mobile.js:35](../../../frontend/tv-mobile/mobile.js#L35) |
| tv.multiview | Four-channel multiview | Space → Four-channel multiview | [mobile.js:190](../../../frontend/tv-mobile/mobile.js#L190) |

## Additional UI review inventory

This task-view count does not call every menu a screen. The granular redesign must also cover account navigation, workspace switching, confirmations, broker-login steps, order modification, chart/layout controls, source managers, default-channel/station settings, equalizers, quality/captions, queues, programme guides, Wind down, Extras, Delisted/stream health, install prompts, empty/error/offline/denied states and permission variants. The companion `UI_CONTROL_INVENTORY.json` records JSX control sites and static media overlays; dynamic media sheets are documented in the source-backed feature menus. Browser-owned fullscreen/PiP, Android notification settings and the external Zerodha sign-in page are external surfaces, not Sterling screens.

Historical 743 visual captures are repeated widths/themes/states, not 743 unique screens. This is a source-checked navigation/task inventory, not a new claim of full visual certification for every listed task.
