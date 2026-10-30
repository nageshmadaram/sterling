# KITE Europe theme: implementation and audit register

Date: 2026-10-30
Scope: KITE only. Radio/Echo and TV/Space UI and runtime are excluded.
Branch: feature/kite-europe-theme-20261030
Decision: IMPLEMENTED SOURCE INCREMENT; FULL AUDIT AND PRODUCTION ACCEPTANCE PENDING.

## A. Europe theme specification

A named Europe option is present in the existing KITE theme menu and Appearance gallery alongside Light and Dark. Legacy Grey is retained for backward compatibility. No routes, sidebar order, pane positions, workflows, chart/order engine semantics, font families or media code are changed. European visual treatment uses cool neutral canvas, white layered panels, restrained navy blue accents, subtle outlines, composited low-amplitude microinteractions and explicit focus rings. New colors are isolated to root data-workspace=kite AND data-appearance=europe. Choosing TV/Radio/Administration disables the Europe appearance without deleting the saved KITE preference; reentering KITE reapplies it.

## B. Theme token dictionary

Canonical implementation: frontend/src/styles/europeTheme.ts. Required semantic token families and representative values:

| Family | Tokens / values |
| --- | --- |
| Backgrounds | bg-base #f4f6f8, bg-elevated #ffffff, bg-subtle #edf1f5, bg-card, bg-panel, bg-overlay, bg-floating |
| Text | text-primary #17212f, text-secondary #425064, text-tertiary #596779, text-muted #586579, text-disabled #6b7785, text-inverse #ffffff |
| Borders | border-subtle #e2e8ef, border-default #cbd5e1, border-strong #9bacc1, border-focus #245a9b |
| Status | success #216949, warning #89520b, danger #b32d3b, info #245a9b |
| Accent | accent-primary #245a9b, accent-secondary #345f90, accent-hover #194a85, accent-active #123960, accent-soft #e7eff9 |
| Effects | shadow-xs, shadow-sm, shadow-md, shadow-lg, shadow-xl |
| Motion | duration-fast 110ms, duration-normal 190ms, duration-slow 280ms |
| Radius | radius-xs 3px, radius-sm 5px, radius-md 8px, radius-lg 12px, radius-xl 16px |

The dictionary maps KITE legacy aliases such as --k-bg, --k-text, --k-border, --k-brand, --k-ink-* to semantic roles. It does not override order/strategy buy and sell colors (--k-green, --k-red). Prefers-reduced-motion disables Europe animation and transitions.

## C. Component migration plan and inspected inventory

A targeted static sample of 20 KITE TSX files was scanned for literal-looking color tokens (hex/rgb/rgba/hsl). Source baseline: 141 matches; current source: 116 matches; 25 fewer. This is a raw heuristic match count, NOT a measured total of defects or proof that all remaining literals should change. Examples include chart palette constants and alpha overlays that need semantic/visual evaluation before replacement.

| Component / route | Initial matches | After | Status / severity | Cause and migration |
| --- | ---: | ---: | --- | --- |
| KiteLayout / KITE workspace | 23 | 4 | PARTIAL / medium | Replaced static dock, overlay, border and accent literals with KITE tokens; remaining shadows require review |
| ConnectPane / KITE settings | 8 | 2 | PARTIAL / medium | Settings card, warning, muted and selection colors tokenized; remaining shadow literals |
| InstrumentPane / instrument route | 38 | 38 | OPEN / high | Fixed light/dark chart palette and selection colors; requires chart palette verification to avoid corrupting buy/sell semantics |
| EngineTerminal / terminal | 5 | 5 | OPEN / medium | Independent local light/dark console palette and hardcodes; preserve its internal theme toggle |
| OrderWindow / ticket | 8 | 8 | OPEN / high | Alpha overlays and shadows; confirm foreground, error/disabled and ticket contrast before refactor |
| OrdersPane / orders | 9 | 9 | OPEN / medium | Selection/shadow literals; review in both themes |
| PositionsPane / positions | 8 | 8 | OPEN / medium | Muted states and fixed highlights; chart and P&L semantics require protection |
| PortfolioPane / portfolio | 8 | 8 | OPEN / medium | Position colors and fixed highlights; chart and P&L semantics require protection |
| SterlingWatchList / watchlist | 8 | 8 | OPEN / medium | Selection and chart colors; inspect contrast and trading semantics |
| Other 11 sampled files | 34 | 34 | PARTIAL / medium | Requires exhaustive component-level inspection |

Out-of-sample KITE components, nested modules, terminal CSS and global CSS have NOT been exhaustively inspected. Do not report 100% hardcoded color removal.

## D. Accessibility report

New unit tests assert normal-text WCAG AA contrast for primary, secondary, tertiary and muted text, plus semantic status colors, against Europe base, panel and card backgrounds; inverse text is checked against the primary accent. The stylesheet includes explicit keyboard focus treatment and reduced-motion handling. A Playwright theme matrix is extended with Europe on both 390px and 1440px viewports and checks workspace leakage outside KITE. Actual test execution, screenshot inspection, contrast on real DOM text, keyboard navigation, and assistive-technology verification: NOT YET VERIFIED.

## E. Design consistency register

| Artifact | Before | New intended state | Evidence status |
| --- | --- | --- | --- |
| KITE theme picker | Light/Dark with favourites | Named Europe selection plus existing themes | Source change; browser screenshot pending |
| Appearance gallery | Stock presets | Europe with same preview/apply flow | Source change; browser screenshot pending |
| KITE dock, panel, tabs | Varying hardcoded accents/surface levels | Token-backed quiet depth, selection and focus | Source change; screenshots pending |
| Radio, TV, Administration | Existing chosen theme | Unchanged when Europe selected in KITE | Scoped selector + unit tests added; live route verification pending |
| Broker order notifications | Basic status and short expiry | Broker status, order ID, timestamp, Open Orders action, persistent error/rejection | Source change; workflow smoke test pending |
| KITE media/artwork | Existing behavior | No new media logic or artwork changes | Not modified |

Screenshot references when Playwright executes: theme-kite-europe-390.png and theme-kite-europe-1440.png, attached by the existing theme-contrast.spec.ts test runner. These are TARGET OUTPUT NAMES, not completed screenshots.

## F. Technical refactoring plan

1. Run TypeScript/Vite production build and focused Vitest; fix all failures.
2. Execute full Playwright route/theme/viewport matrix and manually inspect attached screenshots.
3. Audit all remaining KITE modules, modal portals and nested styles using computed CSS, not just source grep; migrate only presentation literals, preserving trading semantics.
4. Inspect independent EngineTerminal dark/light palette, charts, popovers, selections, toasts, errors, empty/loading/disabled states and high-density mobile KITE interactions.
5. Run KITE navigation, strategy, order ticket safety and role/access tests, then deploy only after review and accepted CI.
6. Verify published release identity via the actual publisher/health endpoint and device screenshots before claiming availability.

## G. Hardcoded color elimination report

Status: INCOMPLETE. Sample residual 116 literal-like matches across 20 selected KITE component files. Some matches are intentional chart colors, and neither source count nor successful token substitution proves actual computed style correctness. Frontend/styles/globals.css and several large settings modules remain to be audited. 100% elimination and full visual consistency cannot be claimed.

## H. Theme coverage matrix

| Path/workspace | Light | Dark | Europe | Live verification |
| --- | --- | --- | --- | --- |
| /kite desktop 1440px | Existing | Existing | New | Pending |
| /kite mobile 390px | Existing | Existing | New | Pending |
| / home | Existing | Existing | Should fall back to light | Pending |
| /administration | Existing | Existing | Should fall back to light | Pending |
| /tv | Existing | Existing | Should fall back to light; media unaffected | Pending |
| /radio | Existing | Existing | Should fall back to light; media unaffected | Pending |

## Phase 9: performance

The new theme CSS requires no network assets, image downloads, new font families or additional React render loops; CSS variables switch synchronously. Transitions operate on paint properties, with reduced-motion support. Actual 60fps, memory, startup, loading, bundle and idle CPU targets are NOT MEASURED, and no production performance improvement is asserted. Virtualization and media optimizations remain outside this isolated visual increment.

## Phase 10: notifications

Only KITE broker order toasts are upgraded. The notification shows broker-provided status, order reference when available and time, provides Open Orders navigation, and persists rejected/uncertain order notices for acknowledgement. Do not offer a one-click resubmit: transport errors do not establish lack of broker execution. Other app notification families are not modified.

## Release and safety boundary

No broker order routing, strategy logic, execution authority, market data, radio, TV, media transport, EPG, login permissions or runtime publishing configuration changed. Unit tests and E2E tests were authored but are not claimed to have passed. No production deployment or full-device certification is evidenced by this register. All open items require independently observed validation.
