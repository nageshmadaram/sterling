# KITE search focus, theme appearance, active navigation, profile/security — 2026-10-30

## Source-verified defects and remediation

| Defect | Root cause | Change |
| --- | --- | --- |
| Watchlist search highlighted on initial page open | `KiteSearchBar` used desktop `autoFocus` on every mount | Removed implicit focus. The input remains keyboard/pointer-focusable and explicit search actions continue working |
| Duplicate Europe button | PR #339 had mounted `showEuropeShortcut` separately beside the existing Light/Dark/Europe dropdown | Removed standalone shortcut; kept only the existing appearance popover containing Light, Dark and Europe |
| Light/Dark lack visible selection | `aria-checked` existed but visual style was a weak fill with no check icon | All three built-in theme entries display a check mark and a unified active border; the KITE mobile account menu likewise gets a visible checked treatment |
| Buy/Sell and financial blue change in Europe | `EUROPE_ALIASES` mapped `--k-blue` and `--k-blue-fill` to Europe navy while KITE Light had its own canonical blue/fill | Derive KITE financial blue/action fill and warning/brand aliases from the original Light `THEME_TOKENS` dictionary; preserve the original KITE orange via identity alias and leave red/green overrides absent |
| Dashboard/Orders/etc active tab becomes a pill | Both `europe.css` and the universal `copilotPolish.css` imposed filled background, radius and a 32px pill on active tabs | Restore transparent, full-height top navigation with an orange bottom underline; secondary and mobile pane tabs also use the underline, including Europe |
| Profile & Security dialog cramped/uneven or clipped | Multiple conflicting broad CSS rules governed max-height, controls and photo editor; action groups lacked clear hierarchy | Unified scrollable modal, mobile-safe width/padding, header and close position, field widths, grouped security sections and consistent button/focus treatment. No account API or permission changes |

## Safety and scope

- Strictly source/UI changes. No signal computation, strategy settings, broker routing, auth authority or user data mutation mechanism changed. Radio/TV theme logic unaffected.
- KITE original Light trading colors remain the single source of truth for Europe financial blue, orange, red and green; unrelated neutral Europe surfaces retain their independent styling.
- Added automated source/component regression tests for watchlist focus, theme selected markers, mobile appearance controls, KITE nav underlines, color alias identities and Profile & Security layout/security paths.
- The actual user screenshot, localhost build, real phone, performance and Cloudflare publication have **not** been verified as passed. GitHub merge is not host publication. Confirm the new commit at `http://127.0.0.1:5180/__sterling_web_health` before assessing UI.
