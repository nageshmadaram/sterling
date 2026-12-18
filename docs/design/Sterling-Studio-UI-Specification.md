# Sterling • Interface edition 2
## Engineering specification for review | ARC / Space / Echo

18 December 2026 · Revision 1 · **Design proposal only. Implementation requires owner approval.**

Source baseline `nageshmadaram/sterling@0f097cd541d72ac340cee9fc380b96e62441b013`. Paths without a leading slash in the component schedules are relative to `frontend/src/`. A leading slash denotes the repository root. CSS dimensions are CSS pixels. Times are milliseconds unless specified. All target values below are design decisions. They are not measurements claimed to have been extracted from a recording.

**Reading order** — 1 architecture and version switching · 2 boundaries and exclusions · 3 tokens and primitives · 4 interaction state machine · 5 screen schedules · 6 integration contracts · 7 delivery and verification · appendices for exact source anchors. Treat each screen as the composition of its named layout, control recipes, data contract and state matrix. More specific rules override general ones. Existing permissions, order safeguards and accessible settings override presentation.

**Evidence boundary.** The recursive Git tree returned 6,879 entries including 6,470 blobs. This is a path census. The source schedules use static inspection of production modules. No authenticated tenant, running browser session, granted feature snapshot or approved target screenshots were supplied. The document does not certify every runtime permutation, pixel parity or review of every line of all repository files. No video is needed to implement the specified target. Before declaring full coverage, close the evidence gaps in §7. Never infer entitlement from a component filename.

## 1 · Architecture and decisions

|Reference|Visual decision|Functional reason|
|---|---|---|
|1000284180.mp4|Warm canvas, large ink numbers, lime summary, blue and apricot secondary panels, pastel icon tiles, compact floating navigation|Give the primary quantity one dominant position. Reserve saturated P&L colors for signed values.|
|1000284266.mp4|Thin progress indicators, blue selection, horizontal date chips, centered decision dialogs, rising sheets|Keep filtering and inspecting reversible. Mutations need explicit review.|
|1000284268.mp4|Edge-to-edge artwork, lower contrast scrim, overlapping detail panel, gallery rails|Keep browsing context while moving from a poster or cover into a player.|

ARC allocates width to the current task. A fixed signals column reduces the usable price history and forces unrelated forms into narrow space. Replace it with a primary board and a user-pinned inspector. Space prioritizes the video surface and a time-sensitive guide. Echo preserves listening while the user changes discovery context. Share shape, type, focus, feedback and input grammar. Do not share a single three-column template between these tasks.

### 1.1 Appearance → UI version

Retain the current `sterling_appearance_v1` value, its `interfaceMode: 'classic' | 'new'`, preset, workbench preferences, font, density, favorites, custom colors and start screen. The existing value 'new' is a legacy mode. Never rename it to represent this proposal. **Current** is the default for existing, first-time and unknown users. **Studio** is the proposed opt-in label for edition 2. Display both options in Appearance above Theme, reachable from account settings in all three workspaces and from ARC Experience. Keep the original Classic/New selector available in Current. Studio never overwrites it.

- Version row uses a fieldset with legend “UI version”, two radio cards in a 1fr 1fr grid, gap 12, each padding 12, radius 18, min-height 144. Stack at container width <340. Each shows a 96×58 miniature, name, one line of supporting text, top-right checked radio. Current miniature uses the saved theme's surface and three rectangles at x=4/26/68, widths 18/38/24, y=8, height 42. Studio miniature uses a lime 88×22 block at (4,4), blue and peach 42×22 blocks at (4,30) and (50,30), radius 6. No data in previews.
- Radio change previews only the miniature. “Apply version” enabled only for a different value. Cancel restores selection. On Apply, resolve an open order or unsaved draft through its existing guard before changing anything. A pending irreversible action blocks Apply with “Finish the current action first”. Never silently discard, submit or cancel. Snapshot focus by stable action ID, active route, instrument, board selection, panel scroll anchors, open detail and media state. Leave protected providers mounted. Change scoped presentation in one commit. Return focus to the selected version. Announce “Studio applied” or “Current restored” in a polite status region. Undo for 8 seconds uses the identical guarded path.
- Persist a separate local record `sterling.ui.edition.v1:<encoded tenant>:<encoded user>` after successful commit. No identifiers available means memory only. JSON shape in §6. Store no broker tokens, URL grants or order data. Read synchronously once identity is established, before showing personalized content. Invalid schema falls back to Current without deleting data. Storage denial keeps the session selection and displays “Saved for this session only”. Other tabs receive a nonmodal Apply prompt on storage change. Do not force a tab out of a trade. Logout clears memory before identity changes. No new remote preference API.
- Version owns layout. Studio palette defaults to light for light base and dark for dark or grey. Studio has independent Light/Dark/System and comfortable/compact controls. Respect system motion reduction, user motion off and text enlargement in both. Keep version-specific widths, scroll and pins separate. Returning restores the exact previous preset, classic/new mode, saved layout and toolbar order. No migration writes into old keys. Apply the same rule when returning to Studio. Initial signed-out screens use Current until an explicit session-only preview is selected on the public frame. Never reveal another user's preference before authentication.
- Keep one instance of QueryClient, LoginGate, WorkspaceRouter, MediaDeck, feed providers, error boundaries, session guards and order watchers. No edition-based React key on ancestors. Place `data-edition="studio"` on owned surface roots and a dedicated portal host, never globally on html/body. Use CSS Modules for new primitives and scoped variables prefixed --su-. Current code path retains existing markup except the version selector. Archived subtrees stay outside Studio roots and portals. No universal reset, global theme rewrite, CSS zoom or document-wide mutation observer for styling. Isolate existing viewport scaling from Studio only. On an edition render exception revert to Current, retain the route, display a retryable inline alert. Do not reload.

## 2 · Scope and exclusion manifest

Apply this precedence before rendering any Studio destination, menu entry, shortcut, count, saved deep link, chart layer, search result, notification action or detail. First exclude archived IDs, then require a valid session and workspace visibility/grant, existing role and capability checks, existing route availability, then an explicit current enabled signal for strategy surfaces. Unknown, failed or cross-tenant cached configuration never establishes enablement. Personal hidden navigation is distinct from authorization. Maintain original access-request behavior. Never change a toggle to generate coverage.

|Excluded identity|Surfaces kept outside Studio|
|---|---|
|adaptive_edge / Adaptive Edge|Scanner, controls, calculator specific to the retired engine, detail, guides, charts, backtests and saved links. The shared AdaptiveEdgeRightSidebar is a host for other engines, so exclude by child identity.|
|intraday / Intraday Pack|Pivot Break, MA Ribbon, VWAP SuperTrend and their dedicated views. The word intraday in another strategy's horizon is not this ID.|
|opening_volume_leaders|Opening Volume Leaders, Opening Leaders, openingLeaders destinations and all strategy-specific descendants|
|navigator|Value-Flow Navigator, NavigatorEvidencePanel, related evidence and configuration|
|archived|ConnectPane archived section, ArchivedStrategiesPanel and archive opt-in controls. Leave current implementation intact even if a user restored a scanner.|
|journal|Retired Trade Journal / JournalTab, including activity rail, palette and saved-nav aliases|
|Retired PCR and removed terminal|No reinstatement of frontend/retired-tests/pcr-legacy destinations, AllFuturesBoard or removed Pro terminal. No new route from an import alias.|
|VECTOR|Hold outside Studio per prior archive direction even if VectorBoard or a settings entry is imported. Require explicit reclassification before inclusion.|

Canonical archive evidence — `/backend/app/services/archived_strategies.py` CATALOG, `components/kite/__tests__/retiredNavigation.test.ts`, `retiredJournal.test.ts` in that directory. Production origination policy in `/backend/app/core/release_scope.py` is separate. A historical data export or active account deactivation command does not imply a retired screen. Preserve reconciliation, open exposure, protection and exits in shared portfolio flows regardless of origin. Never create a new launch path to excluded UI.

### 2.1 Conditional inclusion

|Surface|Eligibility evidence to preserve|Never infer|
|---|---|---|
|SuperTrend|useReleaseEngineEnabled().supertrend, engine_enabled strictly true|Permission to start automation|
|Gamma-Unwind|gamma_move config.enabled strictly true|Execution permission from a zone|
|Snapback|snapback config.enabled strictly true|A promoted version from research results|
|EMA Trend|ema_trend config.enabled true, no query error and permitted research context|Live execution from simulated positions|
|Price Rules|usePriceRulesSwitch(useIsSimulation()).enabled for selected book|An armed rule from a visible form|
|StepUp|Existing board availability plus permitted account. Successful useStepUpSignals without reason is readiness only.|Origination permission, parity, or enablement from row count|
|APEX|Existing owner/view capabilities and configuration. Adaptive preview additionally needs adaptive_preview_enabled true.|Permission from the presence of the ApexBoard tab|
|GTI-Approx|Only if currently enabled as research, connected account, broker book and date for data|An execution path or automatic capture|
|PCR|Existing PCR route, default or extended preference and existing feature gates per tool|Permission to launch an independent options-intelligence destination|

For boards without a dedicated power switch require existing product availability and a verified enabled workspace fixture. Record the actual account-level result in the QA matrix. If unresolved, keep its existing view untouched. Never add a switch or a server endpoint to fill a gap. Distinguish temporary unavailability on an already permitted screen from unverified eligibility.

## 3 · Presentation contract

### 3.1 Token sheet

```css
[data-edition="studio"] {
  --su-canvas:#F5F6F2; --su-paper:#FFFFFF; --su-well:#EDF0EB;
  --su-ink:#161A18; --su-secondary:#47524E; --su-muted:#5C6863;
  --su-edge:#DBE1DB; --su-control:#77847E; --su-action:#171B19; --su-on-action:#FFFFFF;
  --su-lime:#D7F877; --su-sky:#BDD9FF; --su-peach:#FFCAA1; --su-lilac:#DED4FF;
  --su-on-tint:#17201C; --su-link:#174EC9; --su-focus:#164DCA;
  --su-up:#007451; --su-down:#B52640; --su-warn:#8E5100; --su-info:#1A53AB;
  --su-up-bg:#DDF7EC; --su-down-bg:#FFE5E9; --su-warn-bg:#FFF0D1; --su-info-bg:#E3EFFF;
  --su-scrim:rgb(8 13 17 / .48); --su-grid:rgb(35 51 49 / .095);
  --su-hover:rgb(25 39 35 / .055); --su-press:rgb(25 39 35 / .105);
  --su-card:0 2px 5px rgb(17 27 22 / .045);
  --su-float:0 8px 28px rgb(17 27 22 / .14),0 1px 4px rgb(17 27 22 / .06);
  --su-dialog:0 24px 72px rgb(5 12 17 / .23);
  --su-font:Inter,ui-sans-serif,system-ui,"Segoe UI",sans-serif;
  --su-mono:"SFMono-Regular",Consolas,"Liberation Mono",monospace;
  --su-s1:4px; --su-s2:8px; --su-s3:12px; --su-s4:16px; --su-s5:20px;
  --su-s6:24px; --su-s8:32px; --su-s10:40px; --su-s12:48px; --su-s16:64px;
  --su-r1:8px; --su-r2:12px; --su-r3:18px; --su-r4:24px; --su-r5:32px; --su-pill:999px;
  --su-glass:blur(18px) saturate(130%); --su-backdrop:blur(6px);
  --su-sticky:10; --su-rail:20; --su-dock:30; --su-pop:40; --su-mask:50;
  --su-modal:60; --su-tip:70; --su-toast:80; --su-block:90;
  --su-enter:cubic-bezier(.2,.8,.2,1); --su-leave:cubic-bezier(.4,0,1,1);
  color:var(--su-ink); background:var(--su-canvas); font:400 1rem/1.5 var(--su-font);
  font-synthesis:none; isolation:isolate;
}
[data-edition="studio"][data-tone="dark"] {
  --su-canvas:#101416; --su-paper:#191F22; --su-well:#232B2E;
  --su-ink:#F5F8F6; --su-secondary:#CAD3CF; --su-muted:#A7B6B0;
  --su-edge:#343E41; --su-control:#879892; --su-action:#F4F7F5; --su-on-action:#111815;
  --su-link:#94BDFF; --su-focus:#9BC5FF; --su-up:#6CE0B2; --su-down:#FF94A6;
  --su-warn:#FFCE7B; --su-info:#9AC6FF; --su-up-bg:#103E33; --su-down-bg:#4C2530;
  --su-warn-bg:#462F14; --su-info-bg:#19375E; --su-grid:rgb(225 242 240 / .11);
  --su-hover:rgb(255 255 255 / .075); --su-press:rgb(255 255 255 / .13);
  --su-scrim:rgb(0 0 0 / .66);
}
```

Default Space surface uses dark tokens with canvas #0B0E15, paper #171C27 and selection #BDD9FF. Echo dark uses #101414, #1B2120 and #D7F877. Explicit Light selects the light sheet in both. Video HUD remains white on black 76% regardless of tone. Tinted cards always use on-tint, including icons. No red/green decor near numbers. Use up/down with explicit plus/minus and text. CE and PE are contract types, not profit signs. CE uses info, PE uses #7142A8 on #EFE5FF in both tones. Keep original source terminology.

|Role|Desktop size / line|Phone size / line|Weight|Tracking|
|---|---|---|---|---|
|Display / summary|40/46|32/38|750|−.04em|
|H1|32/38|26/32|700|−.035em|
|H2|22/28|20/26|700|−.025em|
|H3|17/24|17/24|650|−.015em|
|Body / editable|16/24|16/24|400|0|
|Button / filter|14/20|14/20|600|−.01em|
|Table|14/20|14/20|500|0|
|Caption / badge|12/16|12/16|550|.005em|
|Overline|11/16|11/16|700|.065em|

Use rem = size/16, line-height = line/size. Ship locally licensed Inter variable Latin 400–800 at `/frontend/public/fonts/inter-latin-var.woff2` with font-display swap after approval. Verify licensing and glyph coverage before baseline capture. Use system fallback for local scripts. Numbers, time, axes, bid/ask, balances and signed changes use lining-nums tabular-nums, tracking 0, right-aligned except hero values. IDs/logs use mono 13/20. Use existing quantity, exchange precision, locale and time-zone formatters. Never round data before a comparison. Missing = em dash with accessible “Unavailable”. Zero is a value. Long labels wrap to two lines then expose full value on focus/tap. Critical price, side, quantity, warning and confirmation values never truncate.

### 3.2 Component recipes

All dimensions include border. Minimums grow for wrapping. Every interactive element has an accessible name. No nested buttons. Default surfaces are opaque paper, primary text ink, supporting text secondary and metadata muted. Borders 1px edge unless specified.

|Code|Construction|Action and state|
|---|---|---|
|H|Header grid auto minmax(0,1fr) auto, center, gap 12, padding 0 20, height ≥64 desktop / 56 phone, sticky top 0|Workspace switch, heading or search, account. Overflow into More before title gets <120.|
|C|Card radius 24, padding 20 / 16, gap 12, card shadow, H3 then Body then footer flex end gap 8|Only named link or explicit full-card button navigates. Do not attach click to a div containing controls.|
|K|Tinted summary radius 28, padding 24 / 18, gap 8. Caption then Display then 12px gap to inset white 68% strip radius 16 padding 12|Inset uses two equal tracks with labels above values. Move illustration below values at width <360.|
|B|Primary inline-flex center, gap 8, min-height 44, padding 12 18, pill, action/on-action. Secondary paper, control border, ink. Destructive #AC1736/white.|Submit only explicit form actions. Busy keeps width, 16px spinner before verb, aria-busy and repeat guard.|
|I|44×44 square target, radius 14, centered 20 glyph, transparent|Tooltip after 450 hover or immediate focus. Touch shows accessible label in overflow menu.|
|F|Label Button, gap 6, field h≥46, padding 10 12, radius 12, control border, paper. Help Caption below gap 4.|aria-describedby connects hint and error. Invalid down border and text. Never validate unfinished numeric input by coercing to 0.|
|S|Segment rail flex nowrap gap 4, well padding 4 pill. Items min-height 36 desktop, 44 touch, padding-inline 14. Selected paper with card shadow and ink.|Tabs use roving focus, arrows/Home/End then Enter or Space. Filters use aria-pressed. Scroll nearest horizontally without shifting page.|
|L|List item grid 44px minmax(0,1fr) auto gap 12, padding 10 12, min-height 64. Icon square 44 radius 14, title Button and Caption.|Selected info-bg with 3px inset link leading bar. Trailing independent actions stop row activation.|
|T|Table width 100%, sticky well header h40, left first column sticky opaque, numeric cells right, padding 10 12, row min 48, separators edge. Compact 36 with 6 10 only for fine pointer.|Header sort announces direction. Preserve stable ID as tie-breaker. Small screens show label/value cards unless matrix specified. Matrix scrolls locally and pins key.|
|G|Badge inline-flex gap 4, padding 4 8, radius 8, Caption. Neutral well or matching status-bg and status text.|Static badges have no hover. Removable tags use a separate 44 target.|
|P|Progress height 6, radius pill, well track, link fill. Ring 32×32 stroke 3 from 12 o’clock.|Clamp drawing only to 0–100, announce actual value. Missing total uses indeterminate label, never a fake percentage.|
|X|Checkbox square 20 radius 6 or switch 44×26 knob 20 inset 3, control border, checked link and white check or knob.|Native input plus 44px label hit area. Server-backed value follows acknowledged state.|
|R|Media rail grid-auto-flow column, snap x proximity, gap 16 / 12, scroll padding matching gutter, heading H2 with previous and next I|Arrow controls scroll one visible rail width minus one item, disable at ends. Keep ordinary vertical scroll.|
|D|Disclosure header min 52, H3 left and chevron right, body padding 0 16 16|aria-expanded and aria-controls. Collapse moves focus to trigger before hiding children.|

Graphics use existing Sterling Glyph and media masks under art/glyphs/sets. ViewBox 24, stroke 1.75, round joins/caps, currentColor, sizes 16 inline, 20 controls, 24 navigation, 32 empty. Use exact keys dashboard, signals, watchlist, terminal, replay, orders, positions, holdings, pcr, astro, backtest, data, settings, help, tv, radio, workspace-switch, search, filter, sliders, sort, pin/unpin, chart, candlestick, option-chain, eye/eye-off, bell, user, menu, kebab, close, check, chevron-left, chevron-down, refresh, alert-circle, info, trash, play/pause, skip-previous/skip-next, volume/volume-off, captions, theatre, pip, fullscreen/exit-fullscreen, heart/heart-filled, star/star-filled, queue, equalizer, sleep-timer. Preserve current glyph key on actions without a remap. Inactive muted, hover ink, selected link, disabled 48% opacity. Decorative SVG aria-hidden. Hero artwork uses 96 square SVG, rotate −10deg about center, two rounded rectangles x14 y15 w68 h58 rx14 fill #A3C944 and x10 y25 w76 h58 rx14 fill #202824, clasp x56 y43 w34 h23 rx9 fill #FFFFFF, dot (68,54) r4 #202824. Secondary cards use chart and target glyphs at 40 on 56px white 48% tiles. No invented market trend graphics.

## 4 · Interaction and motion

```css
@keyframes su-in { from {opacity:0;transform:translateY(8px)} to {opacity:1;transform:none} }
@keyframes su-dialog { from {opacity:0;transform:translateY(8px) scale(.975)} to {opacity:1;transform:none} }
@keyframes su-sheet { from {transform:translateY(100%)} to {transform:translateY(0)} }
@keyframes su-side { from {transform:translateX(100%)} to {transform:translateX(0)} }
@keyframes su-fade { from {opacity:0} to {opacity:1} }
@keyframes su-load { from {background-position:200% 0} to {background-position:-200% 0} }
@keyframes su-spin { to {transform:rotate(360deg)} }
[data-edition="studio"] .su-control {
  transition:background-color 140ms var(--su-enter),color 140ms var(--su-enter),
    box-shadow 140ms var(--su-enter),transform 90ms var(--su-enter);
}
@media (hover:hover) and (pointer:fine) {
  [data-edition="studio"] .su-control:enabled:hover {box-shadow:inset 0 0 0 100vmax var(--su-hover)}
}
[data-edition="studio"] .su-control:enabled:active {
  transform:scale(.98); box-shadow:inset 0 0 0 100vmax var(--su-press);
}
[data-edition="studio"] :focus-visible {outline:3px solid var(--su-focus);outline-offset:3px}
[data-edition="studio"] .su-control:is(:disabled,[aria-disabled="true"]) {
  cursor:not-allowed;opacity:.48;transform:none;box-shadow:none;
}
[data-edition="studio"] .su-skeleton {
  background:linear-gradient(100deg,var(--su-well) 30%,var(--su-paper) 50%,var(--su-well) 70%);
  background-size:200% 100%;animation:su-load 1400ms linear infinite;border-radius:8px;
}
@media (prefers-reduced-motion:reduce) {
  [data-edition="studio"] :is(.su-control,.su-motion,.su-skeleton) {
    animation:none!important;transition:none!important;scroll-behavior:auto!important;
  }
}
```

Motion off sets the identical reduced rules at runtime and disables JS tweening. Calm halves durations, expressive uses listed durations. New page su-in 180, menu su-in 140, scrim su-fade 160, center su-dialog 200, right inspector su-side 240, bottom su-sheet 280. All enter with --su-enter and fill both. Exit plays reverse keyframes with --su-leave at 120/100/140/140/180/200 respectively. Start scrim and content simultaneously. On close immediately block further submits, retain inert background through exit, unmount on animationend or duration+32 timeout, restore focus exactly once. Reduced motion closes synchronously. Do not animate chart scales, ticks, risk changes, order status or live row sorting. Spinner su-spin 800 linear infinite with text. No bouncing prices.

### 4.1 Overlay protocol

|Type|Trigger|Geometry and internal order|Dismissal|
|---|---|---|---|
|Menu|Account, kebab, terminal filters, quality, subtitle, equalizer|Anchor bottom-end +8, width 248 max viewport−24, radius 16, padding 6, max-height min(420, available), floating shadow. Flip above then clamp 12.|Outside, Escape or successful selection. Arrow keys, Home/End, typeahead.|
|Hint|Info, disabled reason, abbreviated label|Max 280, ink background on-action text in light, inverse in dark, padding 8 12, radius 8, above center gap 8|Escape, focusout or pointer leave. Interactive help uses menu.|
|Decision|Delete, revoke, discard, destructive change, confirmation|Centered max 420, width viewport−32, radius 24, padding 24, gap 16. Icon, H2, subject, consequences, Cancel then action. Scrim and dialog shadow.|Initial focus Cancel. No backdrop commit. Escape cancels unless mutation pending.|
|Editor|Create/edit alert, GTT, modify order, credentials, crop, settings dialog|Center width min(560,100vw−40), max-height 88dvh, header 64, scroll body, footer ≥72. Phone sheet.|Escape/back through dirty guard. Outside only for clean nontransactional forms.|
|Inspector|Signal, depth, basket, notifications, guide, queue, workspace information|Right 400 max viewport−24, 100dvh, padding 20, header 60, scroll body, sticky action group. Pinned variant occupies layout track without scrim.|Close I, back or Escape. Pin only when sufficient space.|
|Sheet|Phone editor, filter, inspector, mobile player|Width 100%, max-height 92dvh, radius 28 28 0 0, padding 0 16 safe-bottom, handle 36×4 centered margin 10, header ≥48, minmax(0,1fr) scroll body and sticky footer.|Down on handle only, >96px or >.65px/ms after 32px, else reset 160. No gesture dismissal for trade, destructive or dirty form.|
|Palette|Existing command shortcut or search trigger|Top 12dvh centered 640 max viewport−24, search h56, list max 56dvh with group headings; phone full-screen.|Enter on selected item, Escape, back. Keep disabled actions inert.|
|Status|Copy, saved, retry, player failure|Toast width ≤360, right 24 bottom 24 or 12 above phone dock, two lines plus action, radius 16, maximum 3 stacked gap 8.|Success 4s, Undo 8s, pause timer on focus/hover. Errors needing action persist inline.|
|Blocker|Session revoked, protected login required, fatal initialization|Full viewport paper, centered card max 440, no underlying focusable content|Only authorized retry, sign-in or return actions.|

All blocking layers use one dialog stack per document, named heading, aria-modal, focus trap, inert siblings and scroll lock with scrollbar compensation. For nonblocking popovers avoid modal semantics. Escape goes to the top layer, then detail, never two transitions. Browser/mobile Back consumes the top existing back layer before route navigation. Return focus to original ID or page heading if removed. Keyboard appearance uses visual viewport height and scrollIntoView nearest on focused field. For player fullscreen, render controls in the fullscreen subtree. Preserve native fullscreen escape precedence.

### 4.2 Mandatory state machine for each data region

Initial pending under 150ms reserves geometry. After 150ms show title bar 42%×20 and three 100%×48 rows gap 8, or exact media aspect-ratio placeholders. Announce loading once. During refetch keep valid same-scope data with updating indicator. On successful zero rows show 32 icon, H3 “No [noun]”, one explanatory Body and only an existing recovery action. Filtered zero offers Clear filters and preserves source data. Transport failure without data shows alert-circle, “Couldn’t load [noun]” and Retry using the original read handler. Stale results show last successful time and source health. Never label cached data live. Unknown never looks positive. Partial results mark missing cells and display loaded/expected if known. Revocation immediately removes sensitive content and cancels stale work. Offline mode exposes only already-permitted reads. Mutation errors retain input and server error, focus first invalid field, prohibit automatic resubmission. A timed-out trade requires reconciliation before retry. Reserve alert role for actionable failures. No per-tick screen reader announcements.

## 5 · Screen construction

### 5.1 Geometry matrix

|Band|Outer frame|ARC|Space|Echo|
|---|---|---|---|---|
|Wide ≥1440|32 gutters, 24 gap, max content 1760 centered|224 rail + flexible task + optional 384 inspector|208 library + stage + 344 guide|224 library + discovery + 304 queue|
|Desktop 1200–1439|24 gutters, 20 gap|76 rail + task + optional 352 inspector|76 rail + stage + 312 guide|76 rail + discovery + 288 queue|
|Tablet 768–1199|20 gutters, 16 gap|76 rail + task, overlay inspector|stage, guide below and drawer categories|76 rail + discovery, overlay queue|
|Phone ≤767|16 gutters, 12 gap; 12 gutters below 360|one task and floating bottom bar|one stage and segmented catalog|one discovery feed, mini-player over dock|

Use display grid, tracks above in listed order with fluid track minmax(0,1fr). Outer height 100dvh, rows auto minmax(0,1fr) auto, only designated content scrolls, minimum block size 0. Inner grid repeat(12,minmax(0,1fr)) desktop, 8 tablet, 4 phone, same gaps as frame. Drop sidecar into overlay if residual task width <640 (Space <560). User pin width clamp 320–480, arrow adjustment 8, Shift 32, Enter resets. Never mount a duplicate board for responsive layouts. Apply safe-area-inset on all exposed edges. Phone dock inset 12, bottom max(12px,env(safe-area-inset-bottom)), height 64, radius 32, padding 6, paper 94%, glass and floating shadow. Reserve 88 + safe-bottom in content, plus 72 for Echo mini-player. At <360 show 3 actions + More, otherwise maximum 5 equal columns, icon 20 above Caption. For ≤500 landscape height collapse header to 48, use left 56 rail in place of dock except immersive player. Use scroll-padding for sticky header and controls. Never hide a focused element behind a fixed region.

### 5.2 Shell and account journeys

|ID / entry|Desktop construction in render order|Phone change and completion test|
|---|---|---|
|G01 App → StartupCurtain → LoginGate|Centered max 432 C, mark 48, H1, session restore status, existing authentication fields F, primary B and existing recovery links. Waiting state P.|Full width with 20 gutters, form vertically scrollable. Expired session returns to intended safe route only after login.|
|G02 PreferenceGate / first visit|Centered max 640, H1, workspace and preference choices S+C, selected check, Continue B.|Stack cards. Back restores choices. Continue cannot bypass required setup.|
|G03 / and /hub|H then 8/4 K plus recent L, row of three workspace C with ARC lime chart, Space sky film, Echo peach headphones. Keep authorized utility destinations below. Tablet 8 then 4+4. |One hero then three L. Hidden workspaces absent, denied-but-visible shows Request access. Return restores scroll.|
|G04 WorkspaceChooser / WorkspaceDialog|Switch icon opens center 560 with H2 and three L, check on current workspace, links to allowed utilities.|Sheet. Switching rejects unsaved departure when user cancels. No double player.|
|G05 WorkspaceAccessRequest / policy failure|C max 480, lock, workspace title, permitted request form, pending or decision status and Back.|One column. Duplicate request disabled. Denied content never flashes.|
|G06 /about and /help|H, article max 760, sticky contents 224, H1, H2 sections with anchor links and footer.|Contents disclosure. Anchor scroll offset H+16, Back restores reading position.|
|G07 AccountMenu / ProfileMenu|Avatar I → Menu with identity, profile, broker/session, Appearance, workspace and sign-out actions when authorized. Crop editor square 280 with labeled zoom and cancel.|Sheet with L. Cancel preserves original photo. Protected logout retains guards.|
|G08 /administration|People & access H1, summary K, Users/Requests and permitted connection tabs S. Directory 320 with search, tier S and bulk selection. Detail flexible with Overview, access, brokers and allowed role controls.|Directory then full detail with Back. Show target identity on each mutation. Bulk summary lists count and exceptions. Self and primary-account restrictions survive.|
|G09 /github|H1, PRs / Tracker / Control / Setup S per capability, status C, sortable T, detail inspector, deployment logs mono and confirmations.|Tabs scroll. PR list L opens detail. Validate permission loss disables write controls and removes protected output. Legacy pr-report/release-tracker keep redirects.|
|G10 Recovery / release watcher|Notice below H with version and existing refresh action. Route errors scoped to failed pane, full fatal fallback only for root.|Retry cannot clear unrelated drafts, duplicate an order or reload an active editor.|

### 5.3 ARC · /kite

Entry chain Dashboard → SimpleTerminal → KiteTab → StellarKiteLayout or KiteLayout. Preserve original routing and saved navigation while adapting visible children to Studio. Desktop H contains workspace, instrument search, book and feed status, notifications, account. Below H reserve an optional 40 ticker and existing simulation banner. Rail groups Trading, Research and System with pinned shortcuts first and one active marker. Phone default Home / Signals / Watchlist / More with existing user pins respected. More opens a sheet grouped by the same destinations. Use existing replay, terminal and notification actions. Do not expose new URL paths.

|ID / screen|Desktop slots and action|Phone and acceptance|
|---|---|---|
|A01 Dashboard|K balance 7 cols with available/used strip, 5 cols two C for positions and holdings. Second row market ticker and portfolio trend 8, alerts 4. Click metric to corresponding filtered list.|K then two equal summary cards then trend and alerts. Validate broker-disconnected versus zero balance.|
|A02 Watchlist|H search, saved list S, reorderable T symbol / exchange / LTP / change / action. Inspector depth or instrument. Reorder has move-up/down alternatives.|L with price right, tap instrument, kebab actions. Preserve holdings sync and active list after returning.|
|A03 Signals|Full task toolbar, enabled engine S, date and filter group, scan progress, board T, footer counters. One inspector via pin. See §5.4.|Sticky strategy S and filters sheet, single-column cards. Return restores same ID and offset even after a tick.|
|A04 Instrument|Symbol switch F, quote and timestamp, Chart / Option chain / Fundamentals / OI Change / Open Interest S. Toolbar then flexible plot, depth drawer and source actions.|Toolbar overflow, chart height clamp(260px,45dvh,480px). Back returns to originating signal without clearing its filters.|
|A05 Chain / OI|Expiry S, strike range and metrics F. Mirrored calls and puts matrix, center strike sticky, ATM labeled. OI change diverges from zero, OI level starts at zero. Fundamentals use 3 C per row.|Calls/puts selector with pinned strike and mirrored scroll position. One fundamental C per row. Never carry prior expiry data as current.|
|A06 Orders|Existing tabs, search, status chips, T time / instrument / side / product / filled / quantity / average / status / actions. History D, modify editor, cancel Decision.|L shows symbol, side, fill ratio and status. Expand reveals order ID and history. Partial fills survive live refresh.|
|A07 OrderWindow / basket|Right 440 editor with account, contract, side, type, product, quantity, permitted price/trigger, impact and review footer. Basket T with each leg, aggregate eligibility and validation.|Full-height transactional sheet, summary stays visible. No swipe or backdrop dismissal. Duplicate tap sends at most one existing operation in mocked test.|
|A08 GTT / alerts|Type S, instrument F, trigger, existing linked order fields, validity, preview and confirmation. Edit preserves values and revision.|Sheet keyboard-safe. Invalid tick or missing symbol keeps submit disabled per source validator.|
|A09 Positions|Net and day metrics K, protection G, T contract / quantity / average / LTP / P&L / protection / actions. Inspector opens selected instrument or existing exit flow.|L with signed P&L and protection label always visible. Never remove exit for an existing position because its origin is archived.|
|A10 Holdings / analytics|Portfolio summary K, allocation and performance C 6+6, holdings T, analytics dialog 880. Filter by current existing portfolio scopes.|Stack plots, holdings L. Verify missing quotes and real zero return differ.|
|A11 Markets / more|Visible bids, funds, MF, alerts, backtest, data, operations and price-rules tabs only where exposed by MorePane. Each preserves its own tab state.|Horizontal S, route-specific content below. Back consumes detail before tab.|
|A12 Bids, funds, mutual funds|Bids T instrument/date/status and source action. Funds K available/utilized then segment D. MF L fund, amount, holding and source details.|Single column with same captions. No new funding, bidding or investment capability.|
|A13 Live operations|Safety status before broker exposure, operator actions, external positions T and deployment status. Unknown status visibly blocks unsafe actions.|Status remains above fold, mutations require existing review. HALT and safe-mode status never collapse into color alone.|
|A14 Terminal / diagnostics|Resizable lower pane 280 default, min 160 max 60dvh. Activity/server log filters, mono time/level/message rows, pause/follow and redacted copy where present.|Full task. New events do not steal scroll while reviewing history. No polling opt-in changes.|
|A15 Replay / simulation|Persistent simulation label, session selector, timeline, transport, speed, metrics strip then signals/trades T, summary dialog and shortcuts popover.|Pinned play/pause/time, secondary actions sheet. Verify seek, exit, denial, effective clock and no live writes.|
|A16 Backtest|Configuration 320 plus results flex. Enabled strategy and range, existing parameters, run, progress, metrics, equity/drawdown, trade and attribution details.|Form then result summary, charts and L. Changing parameters marks prior run, never silently relabel results.|
|A17 Data / market data|Coverage K, instrument/date/source F, resource cards, availability T, storage and download progress. Existing ResearchResourcePage branch retains kind.|Cards and folder picker sheet. Missing and incomplete intervals stay visible.|
|A18 Astrology|Preserve existing date controls, research sections and annotations, calendar C beside detail at 5/7.|Date strip then selected detail. No inferred execution signal.|
|A19 Help / changelog / to-do|Help searchable article with D. Release notes grouped by version and date. Tasks use status S then L with existing actions.|One section at a time, preserve expanded ID and search on Back.|
|A20 Notifications / information|Bell count I → inspector with unread state, source/time, action, scoped mark-read. Information window retains today and permitted strategy guides.|Sheet. Missing or revoked destination gives status, no privileged fallback.|

### 5.4 ARC board and research schedule

Signal list grid columns minmax(168px,1fr) 100px 104px 104px 104px 116px 48px for instrument, time, LTP, entry, stop, status, more. Below 840px **container** width use C with padding 14, radius 18. Row 1 underlying H3 and signed quote right. Row 2 contract, expiry, direction G, time Caption. Row 3 level strip grid repeat(3,minmax(0,1fr)) entry / stop / target. Show actual exit separately from rule progress. Expand D for trail, source time, eligibility, quote age, sizing, reason and source-specific data. Footer Chart B, Detail B and authorized actions. Use a distinct button for each, never place an order on a card tap. Preserve existing row identity and sort. During pointer press keep identity stable through release. Group updates using existing store scheduling. No automatic jump to a new top row.

|ID|Panel contract|Acceptance fixture|
|---|---|---|
|S01 SuperTrend|Existing horizon/interval S, scan status P, setup versus held state G, direction, levels, trail and exit-rule progress. SetupChart opens selected token. Preserve expiry controls and rule explanations.|A numeric exit counter never appears as realized price. Missing target stays missing.|
|S02 Gamma-Unwind|Source zone, E2/E1 and gate detail in D, quote and risk levels above, chart and evidence actions below.|Change zone while selected. Keep original signal identity, reason and timestamp.|
|S03 Snapback|Mode and horizon, eligibility, entry/stop/trailing data, setup reason and available history. Settings separate shared and scalp fields. Only render versions actually exposed.|Compare adapter row and visible prices after trail revision. No new research version or changed thresholds.|
|S04 EMA Trend|Simulation banner, setup/campaign S, paper state, revision, readiness, operations and replay, instrument picker and chart. Dedicated ticket only.|Pending campaign prevents duplicate commands. No generic live ticket from simulated row.|
|S05 APEX|Session and account scope first. Compact symbol, price, contract, expiry, timestamp. D reveals entry highlighted in sky, SL/T1/T2 where supplied, source status, adaptive preview when authorized, history pagination and paper research.|Changing day resets page offset. Late prior day response cannot replace selected day. Unknown session shows source reason.|
|S06 StepUp PHP|S StepUp PHP / StepUp Next / PHP + Maddy-style exits. PHP uses equal BUY and SELL tables when container ≥1120, otherwise separate side tabs. Rank, index/stock, LTP and change, signal and time, entry level and value, exit level and value, stoploss, last signal and status. BUY blue #174EC9, SELL #B52640 on paper light. Dark uses link/down.|Preserve raw level text, null direction and settlement observation. Do not derive signal time from settlement or upgrade parity status.|
|S07 StepUp Next|Keep settings, universe research, live, unified history, paper and legacy-history only where current UI exposes an active recorded-data view. Unified/Sectoral S, Live/Single/Range S, date F, ALL/CE/PE chips. Qualified rows lead to observed, minute and qualification details.|Reject from > to, respect source min and today. Explicit empty day. Out-of-window data labeled recorded. History never creates orders.|
|S08 Hybrid|Bind php_maddy_hybrid, source blocker above side rows, label entry source and exit method separately.|No PHP fallback under a hybrid heading on missing data.|
|S09 Price Rules|Enabled book G, symbol/condition/threshold row, one-shot state and current validation. Inspect rule before available edit/disable confirmation.|Already-triggered rule never rearms via navigation.|
|S10 GTI-Approx|Unofficial research caption, account/date/interval filters, confirmed candles, refresh, allowed capture, fees and slippage F, separate evaluation B and result T.|No automatic evaluation. Capture unavailable outside today. Invalid cost fields suppress results.|
|S11 Default PCR|Version S, source, underlying, expiry, timestamp, OI/volume/change selector, headline ratio K, time comparison T and strike distribution.|Changing metric updates units, tooltip and timestamp together. Zero denominator follows existing unavailable state.|
|S12 Extended PCR|Version S, signals/analysis workspaces, scoped summary, current lifecycle, saved opportunities and six evidence C in 3×2 desktop, 2×3 tablet, 1×6 phone. Sequence price_oi, fresh_oi, oi_dynamics, pcr_iv, max_pain, price_action.|Show limitations and qualified status. No call-to-trade inferred from descriptive evidence. Preserve null IV, absent settlement prediction and multiple minimizing strikes.|
|S13 PCR tools|Existing automatic scan, recorder, stream, batch, frozen study, stage progress, job metadata, replay, operational readiness, coverage, export, scalp observation and strike comparison use an expandable tools region. Keep separate configuration and result scopes.|Historical data operations only if active tools. No promotion of an archived UI. Preserve source snapshot IDs, gaps, provider, scope, units and replay clock.|

Settings uses a 264px category list plus form max-width 820. Sticky footer shows dirty count, Cancel and existing Save only on draft-based forms. Immediate fields keep current semantics and show pending state. Phone opens a category list then one detail with Back and unsaved guard. Never duplicate defaults or rescan policy from `components/kite/config/registry.ts`.

|Group|Section IDs and contents|Completion check|
|---|---|---|
|Connections|account → identities, login, programmatic/manual fallback, app code, protected logout. github → repository setup. truedata → connection status and credentials. diagnostics → checklist. feedTest → search, source and quote results.|No stored secret rendered in full. Switching account invalidates stale quote results.|
|Trading|mode → execution book and safety. manualRules and autoRules → field groups by owner, daily limits and risk. engine, gammaMove, snapback, emaTrend, apex, stepup, priceRules → only eligible settings.|One accepted edit yields unchanged request and rescan behavior. Invalid input survives server rejection.|
|Notifications|notifications → existing Telegram flow. alertChannels → permitted destinations. push → browser permission and status.|Denied permission remains visible without a repeat prompt. Test-send requires an explicit action.|
|Platform|markets, experience, featureVersions and dataLake. Appearance first shows version then theme, typography, density, motion, navigation, pins, default section, scaling, icons, loaders and mobile bar where supported. PCR selector retains default/extended.|Current → Studio → Current restores original values and layout. Changing version never changes strategy version.|

### 5.5 Chart contract

Keep lightweight-charts v5 for existing canvas owners, original SVG for custom plots. Never convert an exchange-time series to local browser time. Preserve existing chart data, indicator parameters, markers, drawings, series types, pane ratios and user overrides. Apply defaults only to Studio. Resolve CSS colors from the owning surface with getComputedStyle before passing to canvas. Example typed options, using the library imports ColorType, CrosshairMode, LineStyle and DeepPartial<ChartOptions>.

```ts
const options: DeepPartial<ChartOptions> = {
  autoSize: false,
  layout: { background: { type: ColorType.Solid, color: paper }, textColor: muted,
    fontSize: 12, fontFamily: 'Inter, system-ui, sans-serif' },
  grid: { vertLines: { color: grid, style: LineStyle.Dotted },
          horzLines: { color: grid, style: LineStyle.Solid } },
  rightPriceScale: { visible: true, borderColor: edge, minimumWidth: 72,
    scaleMargins: { top: .10, bottom: .14 } },
  leftPriceScale: { visible: false },
  timeScale: { borderColor: edge, rightOffset: 4, barSpacing: 8,
    minBarSpacing: 2, timeVisible: intraday, secondsVisible: false },
  crosshair: { mode: CrosshairMode.Normal,
    vertLine: { color: muted, width: 1, style: LineStyle.Dashed, labelBackgroundColor: '#303C46' },
    horzLine: { color: muted, width: 1, style: LineStyle.Dashed, labelBackgroundColor: '#303C46' } },
  handleScroll: { mouseWheel: false, pressedMouseMove: true,
    horzTouchDrag: true, vertTouchDrag: false },
  handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true }
}
```

Existing multi-axis plots retain necessary axes. Chart resize via one ResizeObserver per host, floor content box, skip zero dimensions, coalesce per animation frame, cancel and disconnect on unmount. Recompute options after edition, tone and font change. Preserve logical range across resize, never fit on every tick. First load with no saved view shows latest 100 bars desktop or 48 phone bounded by available data. Keep historic scroll when new bars arrive. Crosshair tooltip paper radius 12, border edge, padding 12, max width 260, pointer offset 12 flip and clamp 8, pointer-events none. Show time, symbol, O/H/L/C, volume and available overlays in series order. Long press 350ms with ≤8px motion engages inspection, release clears transient tooltip. Provide keyboard-accessible data table and text summary. Keep source drawing gestures higher priority while a tool is active.

|Plot|Geometry desktop / phone|Rendering|
|---|---|---|
|Instrument, TradingViewKiteChart, SetupChart, EMA|flex ≥420 / ≥260, volume 18% when present|Up/down bodies, wick and border same token, volume 35% alpha. Entry link solid 2, stop down dashed 1, trail warn dotted 1, target up dashed 1, realized exit labeled. Collision stack labels 18px apart with leader lines.|
|MiniGridPane and ticker|2×2 at ≥900, 1 column below, cell 220/180. Spark 96×32.|No crosshair on sparkline, last-value dot r2, stroke 1.75, no area suggesting missing history.|
|Portfolio, backtest and replay|280/208, padding 16, axis outside plot|Equity link 2 with 12% area, drawdown down 2 below zero. No smoothing. Replay cursor 2px vertical line.|
|OI, strike, PCR, positioning|300/232, left 52 right 16 top 16 bottom 36|CE/PE paired bars gap 2 group gap 6. Signed change shows zero rule. PCR line link 2, ratio 1 line labeled where relevant. Null values break paths.|
|Market depth and exposure|5 existing levels or provider count, row 36/44|Bid up and ask down at 14% fill relative to shared visible maximum, exact quantities in foreground. All-zero book draws no fill.|
|History, heat map and progress|Day cells ≥32, local horizontal scroll. Timeline 64/56. Ring P.|Positive/negative fill opacity .10+.55×abs(value)/maxAbs, neutral if maxAbs zero. Null hatched and labeled. Never infer missing sessions.|

### 5.6 Space · /tv

MediaDeck → MediaWorkspace → TvWorkspace → protected tv.html. H lives in the host. Inside the frame use the available viewport once, no second account bar. Browse navigation Home / Live TV / Guide / Favorites / More uses existing catalog, EPG and favorites data. Each navigation action selects a view without creating a new player. Preserve existing drawer and category shortcuts.

|ID|Desktop|Phone and behavior|
|---|---|---|
|V01 Browse|Hero spans stage, aspect 2.4, height clamp(280px,30vw,460px), real artwork cover centered, scrim linear-gradient(0deg,#090E16F2,transparent 85%). H1, current metadata, Watch B and Favorite I bottom-left 24. Catalog paper radius 28 overlaps by 20.|Hero 16:10 min 200. Padding 16. No autoplay on hover. Missing poster uses #1D3048 and centered film glyph.|
|V02 Catalog|Sticky category S plus language and genre F, result count, Indian regional subbar when present. R cards width 224 aspect 16:9 radius 16, title and source below. Grid repeat(auto-fill,minmax(196px,1fr)).|Cards 156 rail, grid 2 columns, filters sheet, load-more B and existing auto-scroll preference. Preserve cursor and focus after pagination.|
|V03 Search|Search F clear I, results Menu width min(520,available), group labels, count and L with channel poster.|Full screen with cancel. Enter selects highlighted channel, Escape clears overlay. Late response cannot replace newer query.|
|V04 Watch|Single black 16:9 video object-fit contain, metadata poster 56, title, server, like and theater. Right guide S Suggestions / Same language / EPG / Recently played / Indian when present.|Sticky 16:9 stage, tap-to-play and unmute when blocked. Up next D below metadata. Player remains mounted when browsing.|
|V05 Guide|Channel column 180 sticky, program blocks at 3px/min on horizontal grid when schedule timestamps exist. Row 72, half-hour markers and current-time rule. Otherwise chronological L.|Day S then time and program L. Missing EPG shows “Schedule unavailable”. No synthetic show, progress or catch-up action.|
|V06 HUD|Overlay bottom gradient transparent to black 85%, 12 padding. Play, volume, supplied timeline, fit, EQ, captions, quality, theatre, fullscreen. Hide after 3s while playing only, retain during keyboard focus, paused, menu open or buffering.|Center play 56, mute and fullscreen 44, secondary controls sheet. No unsupported seek for live content. Captions above controls with 16px gap.|
|V07 Mini / multiview|Existing scroll dock 320×180 bottom end 20 above host controls. Drag grip and bounded resize. Multiview existing quad grid 2×2 gap 8, labeled audio focus.|Mini 160×90 if supported, otherwise inline player. Avoid simultaneous duplicate audio and maintain existing stream limits.|
|V08 Sources / startup|Editor for all/selected sources, list, name, URL, edit, cancel, save. Startup search and custom name/URL. Existing hover preview, timer, stats, quality and subtitle options separate popovers.|Sheet forms. Mask sensitive URLs in notices. Preserve selection on failure. Retry failed player only. No new external calls for artwork.|

### 5.7 Echo · /radio

MediaDeck → MediaWorkspace → RadioWorkspace → protected radio.html. Preserve audio-engine identity. Discovery and listening can change independently. Desktop persistent transport h88 spans bottom with grid minmax(200px,1fr) minmax(300px,1.5fr) minmax(160px,1fr). Mobile Home / Search / Library / More with mini-player immediately above. No duplicate playback on expansion.

|ID|Desktop|Phone and behavior|
|---|---|---|
|E01 Home|H1, source chips, quick grid 3 columns h64 album tiles, Recently played, Suggested, Most played and full directory. R covers 164 square radius 18, title and station metadata.|Quick grid 2 columns, covers 136. Hide genuinely empty history rails, retain discovery. Cover fallback initials in lilac tile.|
|E02 Search and Library|Search F, clear I. Library L by recents, most played, liked and available bands. Current item has equalizer glyph and text.|Full tab, filter S sticky. Liked heart updates all instances, roll back rejected write. Removing from favorites never stops playback.|
|E03 Playback|56 cover, title, metadata, heart. Center previous/play/next, progress where supported. End queue, mute, volume and EQ. Play 48 round. Buffering shows status without replacing selection.|Mini h64 radius 18, cover 44, title, play and like. Tap title opens full sheet, controls do not propagate. Player failure offers original retry.|
|E04 Now playing|Queue panel contains art, metadata, programme, similar stations, up next and About. Cover square min(100%,320px).|Full sheet 100dvh, safe top, 48 handle header, cover min(78vw,40dvh), H2, subtitle, heart, range and transport play 64. Scroll details. Down-handle dismiss retains audio.|
|E05 Podcasts|Cover 128, show and author H2/Caption, episode L, duration and supplied resume action.|Cover 96. Episode progress only for seekable media. Live radio shows Live and no fake duration.|
|E06 Shortwave|Band G, frequency display, nearest station, expandable ruler and slider. Use source min/max/step and existing tuning callback.|Large 44 thumb hit zone, left/right keys one native step. Do not retune merely from opening tuner.|
|E07 DSP / quality|Editor with HiFi, Balanced, Data saver S and flat, bass, vocal, spatial, shortwave clean, classical presets. Bass/mid/treble native ranges show numeric values.|Sheet. Preserve engine ranges and actual availability. No new AudioContext on theme switch.|
|E08 Startup / extras|Resume, custom station or quiet choice, channel picker, M3U import, sleep timer, source and discovery tools per availability.|Radio groups with B. If autoplay denied show a single user-initiated resume. Timer remains based on existing deadline across view changes.|

## 6 · Engineering contracts

### 6.1 File plan

Create under `frontend/src/studio/` only after approval. One named export per listed primitive unless grouped below. Do not delete files or create a second router. Keep existing application components at the indexed paths. A path in the inspection index is a conditional edit site, not permission to change dormant code.

|New path|Responsibility and dependencies|
|---|---|
|contracts.ts, editionStore.ts|Types below, scoped Zustand preference adapter, storage validation, transition lock and last-good edition|
|StudioBoundary.tsx, EditionPicker.tsx|Guarded presentation context, keyed focus restoration, preview cards and apply/undo|
|tokens.css, motion.css, primitives.module.css|§3 and §4 scoped sheets, loaded only through the boundary|
|primitives.tsx|Surface, Action, Field, Segments, Toggle, Badge, Meter, DataRegion, ListRow, DataTable, Disclosure, Rail|
|LayerHost.tsx, Layer.tsx|Focus stack, overlay placement, dismiss policy and portal ownership|
|Frame.tsx, frame.module.css|H and responsive grid, rail, content, inspector and mobile dock slots|
|arc/ArcFrame.tsx, arc/SignalCard.tsx, arc/arc.module.css|Task layout and read-only view over existing board data. Preserve engine adapters.|
|arc/chartOptions.ts, arc/ChartFrame.tsx|Resolved chart tokens, measurement, range retention and accessible data alternative|
|media/editionBridge.ts|Validated appearance extension to existing protected players|
|/frontend/media/studio.css|TV and radio scoped selectors inside their own documents. Add to build-media-styles.mjs copy list, serve under existing media asset policy.|
|/frontend/e2e/studio.spec.ts, /frontend/e2e/studio-media.spec.ts|Proposed route and playback tests with mocked network and deterministic time|

Modify `App.tsx` to wrap presentation under existing providers. `pages/WorkspaceRouter.tsx` resolves identity and capability. `components/kite/AppearanceSettings.tsx`, `components/media/MediaAccountSettings.tsx` and account menu expose the same picker. Preserve `appearance/store.ts` schema. Attach Frame to active shell branches, including ControlHome, StellarAppShell, SimpleTerminal and KiteTab. Keep views mounted at stable positions, change grid areas using CSS. Modify only the Studio presentation branches for scheduled descendants. Maintain detached Current portal for unchanged subtrees. Do not rewrite the old style sheets to achieve parity.

Modify `/backend/app/media_templates/tv.html`, `/backend/app/media_templates/radio.html` for scoped player structure and edition hydration. Retain IDs and existing event delegation. Reuse frontend/media/{library-shell,discovery,tv-discovery,nav-stack,sheet-swipe,radio-home,radio-tv-layout,keyboard}.js where those modules own dynamic nodes. Preserve protected delivery, script nonce, release stamping and sandbox flags. No editing generated public/media or dist. No backend business logic migrations.

### 6.2 Exact presentation interfaces

These declarations are specifications, not application edits. Existing feature exports keep their pinned signatures unchanged. Use `React.ComponentProps<typeof ExistingExport>` for each wrapped component including callback optionality and discriminated unions. Preserve generics by retaining the original generic declaration and rendering Studio inside the original function. Never flatten feature props to an untyped object. For children referenced as slots use the already-bound React element. The source index identifies the module to import. No new API DTO is authorized.

```ts
import type { ReactNode, Key, RefObject, ComponentProps } from 'react'
import type { BoardSignal } from '../components/kite/board/boardTypes'
import type { StepUpRow } from '../hooks/useStepUp'
import type { Glyph } from '../art/glyphs/Glyph'
type Icon = ComponentProps<typeof Glyph>['name']
type Edition = 'current' | 'studio'
type Domain = 'shell' | 'kite' | 'tv' | 'radio'
type Tone = 'light' | 'dark' | 'system'
type State = 'neutral' | 'up' | 'down' | 'warn' | 'info'
type Pref = Readonly<{schema:1; edition:Edition; tone:Tone; density:'comfortable'|'compact';
  inspectorWidth:number; pinned:boolean; revision:number}>
type ApplyResult = 'applied' | 'session-only' | 'cancelled' | 'blocked' | 'failed'
interface EditionPickerProps {value:Pref; apply:(next:Pref)=>Promise<ApplyResult>; onCancel:()=>void}
interface StudioBoundaryProps {domain:Domain; identity:readonly [string,string]|null;
  children:ReactNode; fallback:ReactNode}
interface SurfaceProps {id:string; title:string; children:ReactNode; actions?:ReactNode;
  tint?:'lime'|'sky'|'peach'|'lilac'; description?:string}
interface ActionProps {id:string; label:string; glyph?:Icon; kind:'primary'|'secondary'|'danger'|'icon';
  busy?:boolean; disabledReason?:string; pressed?:boolean; onPress:()=>void}
interface FieldProps {id:string; label:string; hint?:string; error?:string; control:ReactNode}
interface ToggleProps {id:string; label:string; value:boolean; pending:boolean;
  disabledReason?:string; onChange:(value:boolean)=>void}
interface SegmentsProps<K extends string> {label:string; mode:'tabs'|'filter'; value:K;
  items:readonly {id:K;label:string;disabled?:boolean}[]; onChange:(id:K)=>void}
interface BadgeProps {text:string; state:State}
interface MeterProps {label:string; value:number|null; max:number|null; ring?:boolean}
interface ListRowProps {id:string; title:string; detail?:ReactNode; leading?:ReactNode;
  trailing?:ReactNode; selected?:boolean; onOpen?:()=>void}
interface DisclosureProps {id:string; title:string; open:boolean; onChange:(open:boolean)=>void; children:ReactNode}
interface RailProps {id:string; title:string; kind:'channel'|'album'; children:ReactNode}
interface DataTableProps<T> {label:string; rows:readonly T[]; rowKey:(row:T)=>Key;
  columns:readonly {id:string;title:string;numeric?:boolean;cell:(row:T)=>ReactNode}[];
  sort?:{id:string;dir:'asc'|'desc'}; onSort?:(id:string)=>void; mobileRow:(row:T)=>ReactNode}
type Region<T> = {kind:'loading'|'denied'} | {kind:'empty'; filtered:boolean}
  | {kind:'error'; message:string} | {kind:'ready'|'stale'|'refreshing'|'partial'; data:T; asOf:number|null}
interface DataRegionProps<T> {noun:string; state:Region<T>; retry?:()=>void; clear?:()=>void;
  children:(data:T)=>ReactNode}
interface LayerProps {id:string; title:string; open:boolean; trigger:RefObject<HTMLElement|null>;
  kind:'menu'|'hint'|'decision'|'editor'|'inspector'|'sheet'|'palette'|'status'|'blocker';
  dirty:boolean; pending:boolean; onDismiss:(why:'escape'|'back'|'outside'|'close'|'swipe')=>void;
  children:ReactNode; footer?:ReactNode}
interface LayerHostProps {children:ReactNode; domain:Domain}
interface FrameProps {domain:Domain; header:ReactNode; rail:ReactNode; main:ReactNode;
  dock:ReactNode; notices?:ReactNode; inspector?:ReactNode; footer?:ReactNode}
type ArcFrameProps = FrameProps & {domain:'kite'; pinned:boolean; width:number; onWidth:(px:number)=>void}
type SignalCardProps = ({kind:'board'; row:BoardSignal}|{kind:'stepup'; row:StepUpRow}) &
  {expanded:boolean; onExpand:(open:boolean)=>void; onChart?:()=>void; actions?:ReactNode}
interface ChartFrameProps {id:string; title:string; plot:ReactNode; dataTable:ReactNode;
  onSize:(width:number,height:number)=>void; tools?:ReactNode}
type MediaEdition = Readonly<{edition:Edition; tone:'light'|'dark'; reducedMotion:boolean; revision:number}>
```

Default record schema 1, edition current, tone derived from saved base, density comfortable, inspectorWidth 384, pinned false, revision 0. Only a successful explicit save increments revision. Validate finite integer bounds and enums before applying. Never store route-grant data in this record. Keep local ephemeral state for focused control, expanded IDs, pending dialog, rail position and pointer gesture. Retain existing Zustand ownership for account, view, chart, basket, workspace settings and replay. Retain TanStack Query ownership for server data. Preserve existing URLs, query/hash and saved-selection handlers, including workspace.nav and workspace.engine. Do not write edition into a shared URL. A pushed navigation is user initiated, redirect replaces, Back consumes one layer. Never intercept text editing shortcuts.

### 6.3 Wire and update invariants

1. All existing reads and writes use the current hook, query key, request method, route, payload, abort signal, authorization, view header, response parser, invalidation and retry rules. `utils/api.ts` remains the write-settlement owner. Compare pre/post traces against fixtures at the transport boundary. A pure edition change must produce zero mutation calls, zero extra subscriptions and zero new media grants. Never call a service from a visual primitive. Keep broker/account, simulated view, session date, expiry and instrument scope intact. Ignore obsolete responses via current query identities.
2. `hooks/useKiteLiveTicks.ts` is the singleton. Keep `withViewQuery(resolveKiteStreamWsUrl())` and `/api/v1/stream/ws`. Auth frame `{"action":"auth","token":"<memory-only>"}`. Only after auth_ok with verified user_id subscribe using `{"action":"subscribe","channel":"kite_ticks:<userId>"}`, then kite_orders and notifications with the same suffix. No token in URL, screenshots or diagnostics. Retain existing auth_error, authentication_required, unauthorized_channel, reconnect and heartbeat boot_id behavior.
3. Dispatch kite_stream_status using started, connected, last_tick_ms and last_error. notification carries notification, kite_order_update carries order, kite_ticks carries ticks[]. Each tick has numeric instrument_token, optional last_price, change, ohlc with optional open/high/low/close, oi and unknown depth. Subscribe only via existing selectors. A missing field is not zero. Do not reorder broker events, synthesize fills or mutate cache while rendering. Clear stale scope before showing new identity.
4. BoardSignal uses id, engine, underlying, instrument, direction, status, atMs, levels.{ltp,entry,stop,trail,target,exit}, sizing, score, reason and optional quoteAgeS, dayMove, historical, sourceTimestampMs. Source adapter owns values. Never compare unlike engine scores. StepUpRow keeps rank, side_table, symbol, exchange, tradingsymbol, instrument_type, ltp, chg, pct_chg, open/high/low, direction, signal_time, signal_time_note, entry, entry_level, exit, exit_level, stoploss, last_signal, active, unavailable_reason, settlement_observation and parity fields. Do not calculate an absent value from another field.
5. Protected POST `/api/v1/media/{tv|radio}/access` with {} returns document_url via useProtectedMediaDocument. Never persist, log or reuse the grant across identities. Keep opaque frame origin checks (source must equal that frame’s contentWindow and origin must equal 'null'). Retain existing ready/hydrate/painted/state/nav/player-state/suggestions/focus-search/save/activate/command handlers under sterling.tv and sterling.radio, including radio ack. Extend hydrate with optional studio:MediaEdition. For in-place changes define `{type:'sterling.tv.edition'|'sterling.radio.edition',studio:MediaEdition}` from validated parent only. Validate finite nonnegative integer revision and exact enums. Ignore older revisions. Missing extension on initial hydration selects Current. Apply data attributes without replacing media elements. Do not relay secrets. Preserve allowlisted preference keys and command queue ordering.
6. Keep MediaDeck's current desktop retention and touch boundary (max-width 1023px or coarse pointer). Phones mount only the active authorized player. On departure save only already-allowed station/channel and preferences. On reentry hydrate from valid preferences, respect autoplay and user activation. No promise of uninterrupted phone playback across an iframe teardown. No hidden second decoder. Verify play/pause, volume, mute, selected stream, queue and elapsed position for seekable content survive an edition switch within an active workspace.

## 7 · Build order and verification

**Gate 0 — approval required.** No implementation, activation, orders, production publishing or alteration of a strategy is authorized by this document. Use fixtures with safe mode and HALT preserved. All mutation tests use intercepted mocks.

|Phase|Work in dependency order|Exit evidence|
|---|---|---|
|1|Freeze pinned baseline. Enumerate signed-out, denied, permitted, admin, simulation and broker fixtures. Compare enabled registry with manifest. Record routes and application-specific layers in each frame.|Every visible destination has a screen ID and a condition. Unknowns explicitly blocked. Archive snapshot and file checksums recorded.|
|2|Implement isolated edition store, selector, fallback, guards and portal boundary.|Current unchanged except picker. Round trips across Classic/New, each installed preset, storage denied, two users, cross-tab and failed render.|
|3|Install tokens, glyphs, primitives and motion. Test keyboard, touch, focus, zoom and reduced motion.|No inherited Studio tokens in Current or archive. All recipes cover states and text wrapping.|
|4|Host frame, auth, chooser, access, utilities, administration, release tools.|Pass G01–G10 including denied and dirty routes. No hidden grant preload.|
|5|ARC frame, navigation, quotes, chart, orders, positions, portfolio and settings.|Pass A01–A20 with mock traces matching method, path, payload and event count.|
|6|Integrate eligible board adapters, PCR, recorded history and replay.|Pass eligible S01–S13. Each excluded ID absent from Studio menus, search, tooltips, counts, deep links and lazy mounts.|
|7|Implement protected bridge then Space, then Echo.|Pass V01–V08 and E01–E08, denied session, frame teardown, reload and version change.|
|8|Complete control ledger, cold/warm browser runs, accessibility and performance review.|All gates below evidenced. No snapshot regeneration to conceal drift.|

### 7.1 Per-screen acceptance protocol

For **each** ID in §5 and each eligible appendix owner create a result row with revision, screen, role, edition, preset, workspace, view, strategy, state, viewport, browser, input, expected, actual, screenshot, trace, result. Allowed results PASS, FAIL, BLOCKED, EXCLUDED with reason. A missing row is BLOCKED. Compare baseline accessible actions and visible functions to the new surface. Enumerate buttons, links, tabs, menus, dialogs, switches, listboxes, textboxes, sliders, canvas, SVG and media controls from the rendered accessibility tree and DOM including opened portals and each frame. Repeat after every distinct menu, expansion, nested layer and route transition. Terminate traversal by stable route + layer stack + selected tab + capability set. Dynamic repeated records require first/middle/last, empty and long-label fixtures. Never navigate a destructive action outside mocks.

- Test 320×568, 360×800, 390×844, 430×932, 768×1024, 1024×768, 1280×800, 1440×900 and 1920×1080. Probe widths 359/360, 767/768, 1023/1024, 1199/1200 and 1439/1440. Include 844×390 landscape, DPR 1 and 2, browser zoom 200%, text scale 200%, light, dark, reduced motion, keyboard, coarse pointer and mouse. Desktop Chromium, Firefox, WebKit and actual Android Chrome/iOS Safari for media and safe areas.
- For every screen run loading, ready, empty, filtered empty, stale, partial, network error, retry, permission change and restoration where applicable. Each interactive control needs default, hover when available, focus-visible, press, selected/toggled where applicable, disabled, pending, success and rejection. Record explicit reasons for inapplicable states. Open and close each layer by all allowed paths. Assert single focus restoration and retained scroll anchor.
- Freeze clock, fixture data, source order, fonts, device scale and animations for visual tests. Wait for document.fonts.ready and two stable animation frames. Use fixed local media fixtures. Verify no page overflow >1px, no clipped focus/price/CTA, control target ≥44 on touch, text contrast ≥4.5:1 normal and ≥3:1 large, controls ≥3:1. Compare geometry to §5 within 1 CSS px at default text size. Require reviewed first screenshots before treating them as goldens. Subsequent same-environment regressions require zero unreviewed changed pixels. Do not mask whole charts, text or player controls.
- Stream stress fixture: 100 visible symbols, 20 updates/s per symbol for 60s, then disconnect/reconnect and switch account. Confirm no stale cross-account paint, stable selected ID, correct last tick, no extra socket. Mock duplicate submit, lost acknowledgement and delayed rejection. No real order request may leave interception. Check memory after 20 edition round trips for orphaned frames, ResizeObservers, key listeners and timers.
- Run from frontend after approval and dependency setup: `npm run ui:inventory`, `npm run ui:architecture`, `npm run ui:guidelines`, `npm run build`, `npm run test -- --run`, `npm run check:media-tests`, `npm run e2e`, `npm run e2e:media`, `npm run e2e:stellar`, `npm run e2e:control`. Configure isolated fixtures before browser runs. Record actual exit status. These are future checks, unexecuted in this design review.
- Close only when every confirmed active owner and observed interactive state is mapped and passing, archive changes are zero, permission checks pass and the owner approves target screens. Unknown availability cannot be counted as a pass.

## Appendix A · Component, prop and control schedule

A static sweep read 808 nonempty production source files across frontend/src, frontend/media and backend/app/api/v1/endpoints, plus the two protected player templates and selected registries. The relative-import walk starts at main.tsx and follows static import, re-export and quoted lazy-import paths. Of 383 TSX files, 26 have no resolved path, 4 are explicitly quarantined here, and 353 have a candidate import path. Import reachability includes type-only edges and conditional branches. It cannot certify runtime enablement. The empty endpoints/__init__.py has no UI content in this scan.

**Do not mount or redesign** — `components/kite/ArchivedStrategiesPanel.tsx`, `components/kite/NavigatorEvidencePanel.tsx`, `components/kite/board/VectorBoard.tsx`, `components/kite/board/VectorSignalCard.tsx`.

**Hold unless independently shown to be active and nonarchived** — `components/admin/UserCombobox.tsx`, `components/charts/LiveChart.tsx`, `components/charts/overlays/PositionOverlay.tsx`, `components/kite/KiteLoginCredentials.tsx`, `components/kite/SavedKiteCredentials.tsx`, `components/kite/board/KiteSessionBar.tsx`, `components/kite/board/StrategyIntro.tsx`, `components/kite/config/ModeAvailability.tsx`, `components/sim/ViewSwitch.tsx`, `components/stellar/StellarHome.tsx`, `components/stellar/StellarRail.tsx`, `features/brokers/BrokerConnections.tsx`, `features/brokers/ContractHistory.tsx`, `features/brokers/NativeResearchWorkspace.tsx`, `features/brokers/ResearchSourceShell.tsx`, `features/options-intelligence/FlowQuadrantChart.tsx`, `features/options-intelligence/PcrCurrentLifecycle.tsx`, `features/options-intelligence/PcrForegroundScan.tsx`, `features/options-intelligence/PcrTransientScalp.tsx`, `features/options-intelligence/VolatilitySmilePane.tsx`, `features/research-workspace/ChainStudies.tsx`, `features/research-workspace/ExposureStudies.tsx`, `features/research-workspace/HistoricalStudies.tsx`, `features/research-workspace/ParticipantPositioning.tsx`, `features/research-workspace/ResearchWorkspace.tsx`, `features/research-workspace/SavedScreener.tsx`.

**Reading the schedule.** Each row gives the exact file, the directly importing TSX owners (base names), exported component symbols whose props must remain unchanged, and native element source lines at the pinned revision. An entry B42 means apply recipe B to the button at line 42. I takes precedence for icon-only controls, S for tabs, X for switches/checkboxes, F for fields, T for tables, D for disclosure. O denotes a dialog or overlay subject to §4, V denotes SVG or canvas to classify as icon, illustration or §5.5 plot. A line may contain multiple elements. Map repeated dynamic items by data ID. An em dash means no static match. JSX wrappers, custom widgets and runtime-created elements require the §7 rendered pass. Reuse original labels, accessible names, validation, handlers and conditional availability at each anchor. Do not apply recipes to excluded child branches. Preserve the shared calculator when rendered for an eligible board.

|Source owner|Imported by|Export contracts|Element anchors|
|---|---|---|---|
|App.tsx|main|App|—|
|art/clay/ClayMedia.tsx|Icons8Loader, LoaderPreferences|ClayMedia|—|
|art/clay/ClayView.tsx|ClayMedia, WorkspaceModel|ClayView|V60|
|art/glyphs/Glyph.tsx|AccountMenu, InterfaceModeButton, WorkspaceChooser, TradingViewKiteChart, FolderPicker, SterlingIconBrowser, AdaptiveEdgeRightSidebar, AlertsPane, AppearanceSettings, BidsPane, ClassicMobileNavigation, ConfirmDialog, ConnectPane, CustomizeLayoutModal, InstrumentPane, KiteDashboard, KiteExpandableSheet, KiteLayout, KiteSessionGuard, KiteSidebarNavigation, KiteTicker, MobileBottomBarSettings, MobileFooterToggle, NavigationIcon, OrderWindow, PcrPane, PortfolioPane, ProfileMenu, SignalDetailPane, SterlingKiteEnginePane, SterlingUsersPanel, SterlingWatchList, TerminalFilterMenu, ThemeToggle, BoardFilters, SignalBoard, StepUpBoard, OptionContractsPicker, optionContractsMachinery, ReplayIcons, TickerTile, MediaHeaderControls, RouteBreadcrumbs, MobileWorkspaceNavigation, StellarActionMenu, StellarAppShell, StellarCommandPalette, StellarDashboard, StellarHub, StellarKiteLayout, StellarTicker, StellarUI, StellarWorkspaceUI, WorkspaceModel, ControlHome, ControlNavigation, Overlay, Toast, kiteUI|Glyph|V22|
|components/AccountMenu.tsx|MobileExperienceMenu, StellarAppShell, SimpleTerminal, WorkspaceRouter|AccountMenu|B15,96,118,119,129,136,137,161,173,174 · O113 · D133 · X161|
|components/EmaTrendSettings.tsx|ConnectPane|EmaTrendSettings|B66,78,89,113 · D102,124 · F127|
|components/ErrorBoundary.tsx|App|ErrorBoundary|B47,58|
|components/GammaMoveSettings.tsx|GammaMoveSettingsPanel|GammaMoveSettings|F27|
|components/InterfaceGuidelinesToggle.tsx|AccountMenu, AppearanceSettings|InterfaceGuidelinesToggle|X12|
|components/InterfaceModeButton.tsx|KiteLayout, MobileWorkspaceNavigation|InterfaceModeButton|B10|
|components/PublishedReleaseWatcher.tsx|App|PublishedReleaseWatcher|B55|
|components/SimpleSettings.tsx|SimpleTerminal|SimpleStatusDots, SimpleSettingsDrawer|B39 · F81|
|components/SkipToContent.tsx|App|SkipToContent|B25|
|components/SnapbackScalpSettings.tsx|SnapbackSettings|SnapbackScalpSettings|F81 · B117,120,123|
|components/SnapbackSettings.tsx|ConnectPane|SnapbackSettings|—|
|components/StartupCurtain.tsx|App, LoginGate, SessionRestoreCard, ChangelogPane, KiteTab, RadioWorkspace, TvWorkspace, Administration, MediaDeck, WorkspaceRouter|StartupPending, StartupOrLoader, StartupCurtain|—|
|components/SterlingFooter.tsx|StellarAppShell|SterlingFooter|B16,17,18,19,22,23,24,25,28,29,31|
|components/SterlingLogo.tsx|SterlingFooter, StellarAppShell, SterlingInformationPage, WorkspaceRouter|SterlingLogo|V14|
|components/SwitchWorkspaceButton.tsx|SimpleSettings, KiteSettingsPopover, MediaHeaderControls|SwitchWorkspaceButton|B5|
|components/WorkspaceAccessRequest.tsx|WorkspaceRouter|WorkspaceAccessRequest|B16|
|components/WorkspaceChooser.tsx|WorkspaceAccessRequest, AccessRequests, MobileWorkspaceNavigation, StellarAppShell, StellarHub, WorkspaceRouter|WorkspaceChooser, WorkspaceDialog|V18 · B58,61,173 · O176|
|components/admin/AccessEditor.tsx|Administration|AccessEditor|X30,31,76,187,190 · B33,36,83,87,152,153,154,155,158,206,209,211 · F79,141,144,148,194|
|components/admin/AccessRequests.tsx|Administration|AccessRequests|B14|
|components/admin/CentralConnections.tsx|Administration|BrokerCard, CentralConnections|B50,53,54,56,57,60,66,125,130 · D55,60 · F60,62,63,64,116,117,118,126,127,128 · X129|
|components/admin/CentralIntegrations.tsx|TelegramAccessHub, Administration|BotLink, SystemTelegramBot, UserTelegram, UserMfaSetupInvite, TelegramRecipients|B30,31,45,46,47,53,76,84,97,112,132,143,159,199,201,202,203 · F51,52,94,95,111,139,140,141 · D137 · T176|
|components/admin/GitHubConnections.tsx|Administration|AssignedGitHub, GitHubConnections, GitHubAccessSummary|B9,21|
|components/admin/InitialAccess.tsx|SterlingUsersPanel|InitialAccessFields|X74,75,82,83|
|components/admin/ReleaseAccessSummary.tsx|Administration|ReleaseAccessSummary|B19|
|components/admin/TelegramAccessHub.tsx|Administration|TelegramUserAccessCard, TelegramAccessHub|D48 · B52,66,70,77,132,137,146,155,157,159,168,202,203 · F61,153,211,212 · X142|
|components/auth/BrokerLoginEntry.tsx|KiteRuntime|BrokerLoginEntry|B37|
|components/auth/LoginGate.tsx|App|LoginGate|V32,507,551,553 · B469,477,482,506,516,519,520,524,526,527,528,537,539,548,550,553 · F499,505,547,549 · X551|
|components/auth/PreferenceGate.tsx|WorkspaceRouter|PreferenceGate|B14|
|components/auth/SessionRestoreCard.tsx|LoginGate, PreferenceGate|SessionRestoreCard|—|
|components/auth/SterlingPublicFrame.tsx|LoginGate|SterlingPublicFrame|V7,10,57 · B18,19,28,37,60|
|components/backtest/EmaTrendBacktestPanel.tsx|UnifiedBacktestPane|EmaTrendBacktestPanel|B17,19,20,37 · F33,34,35,36|
|components/backtest/EmaTrendReport.tsx|EmaTrendBacktestPanel, EmaTrendReplay|EmaTrendReport|T20,24 · D36,38|
|components/backtest/ExecutionAttributionDashboard.tsx|UnifiedBacktestPane, ResearchResourcePage|ExecutionAttributionDashboard|T52 · D74,75,87,90,95,110,118,160,161 · B140,192,193 · F188,190,191|
|components/backtest/UnifiedBacktestPane.tsx|KiteTab, ResearchResourcePage|BacktestModelNotes, BacktestOpenPositions, UnifiedBacktestPane|B93,94,95,96,306,350,371,401,421,474,807,923,948,961 · F449,503,546,586,623,640,664,683,700,712,741,752,762,782,792 · V989,1052 · T1080|
|components/charts/ChartIcons.tsx|TradingViewKiteChartLegacy|IconCrosshair, IconHLine, IconTrendline, IconRay, IconFib, IconFibExt, IconFibFan, IconRect, IconPitchfork, IconText, IconPencil, IconFullscreen, IconClose, IconMore, IconGear|V17,29,39,49,58,69,81,93,101,112,121,130,141,150,163|
|components/charts/EmaTrendChart.tsx|InstrumentPane|EmaTrendChart|—|
|components/charts/MiniGridPane.tsx|TradingViewKiteChartLegacy|MiniGridPane|—|
|components/charts/TradingViewKiteChart.tsx|InstrumentPane|TradingViewKiteChart|B83,301,312,323,369,370,374,375,376,377|
|components/charts/TradingViewKiteChartLegacy.tsx|TradingViewKiteChart|TradingViewKiteChart|B2461,2527,2583,2596,2626,2631,2640,2641,2642,2645,2646,2647,2651,2652,2653,2671,2677,2678,2679,2680,2681,2682,2683,2689,2911,2935,2940,2945,3020,3044,3057,3059,3136,3200,3201,3202,3203,3221,3226,3236,3256,3263,3264,3273,3288,3291,3294,3295,3296,3312,3313,3325,3336,3337,3346,3353 · F2554,2615,2654,2663,2904,2929,2932,3023,3089,3105,3110,3115,3174,3184,3189,3193,3225,3251,3255,3276,3290,3299,3327,3330,3349,3350 · V2765,2768 · X3120,3198,3249,3278,3279|
|components/datalake/DataLakeSettingsPanel.tsx|ConnectPane|DataLakeSettingsPanel|B86,187,190,213,227 · F259,267,271,275,283 · T306|
|components/datalake/FolderPicker.tsx|DataLakeSettingsPanel, DataLakePane|FolderPicker|O135 · B184,195,207,230,324,358,394,417,477,480 · F348,440,461|
|components/diagnostics/SystemDiagnosticsChecklistPanel.tsx|ConnectPane|SystemDiagnosticsChecklistPanel|V554 · B584,641,737,801,807,813|
|components/github/GitHubSetupHelp.tsx|DeliveryFlowView|GitHubSetupHelp|B16,17,21 · D19|
|components/icons8/Icons8Icon.tsx|UnifiedBacktestPane, TradingViewKiteChart, FolderPicker, Icons8ProfileSection, CustomizeLayoutModal, KiteLayout, NavigationIcon, ProfileMenu, TickerTile, SimpleTerminal|Icons8Icon|V99|
|components/icons8/Icons8Illustration.tsx|UnifiedBacktestPane, OrdersPane|Icons8Illustration|V61,86,116,140,160,183,214,234|
|components/icons8/Icons8Loader.tsx|UnifiedBacktestPane, LoaderPreferences, AdaptiveEdgeRightSidebar, KiteTab, RadioWorkspace, TvWorkspace, WorkspaceRouter|Icons8Loader|—|
|components/icons8/Icons8ProfileSection.tsx|ProfileMenu|Icons8ProfileSection|B164,256,307,365,392 · X166 · F223,421|
|components/icons8/LoaderPreferences.tsx|Icons8ProfileSection|LoaderPreferences|B38,52,55,68,73 · S68|
|components/icons8/SterlingIconBrowser.tsx|Icons8ProfileSection|SterlingIconBrowser|B47,111 · F72|
|components/kite/AdaptiveEdgePositionCalculator.tsx|SignalDetailPane, SterlingKiteEnginePane, BoardDetailPane, BoardTicket|AdaptiveEdgePositionCalculator|B284,331,374,565,606 · F351,402,431,461,491|
|components/kite/AdaptiveEdgeRightSidebar.tsx|KiteTab|AdaptiveEdgeRightSidebar|B265,294,299,305,308,312 · S267,294,299,305,308 · V334|
|components/kite/AlertsPane.tsx|KiteTab, OrdersPane|AlertsPane|F69,100 · B70,75,78,81,94 · T74,105 · X107,129|
|components/kite/AppearanceSettings.tsx|ConnectPane, ProfileMenu|AppearanceSettings|B45,74,76,80,91,108,112 · X64 · F87,88,89,90,91,97,98,99,100,101,107 · D107 · O112 · V112|
|components/kite/AstroPane.tsx|KiteTab|AstroPane|B871,874,883,886,892,896,907,910,913,921,974 · O890 · S907,910,913,924 · T1059|
|components/kite/BacktestPane.tsx|UnifiedBacktestPane, KiteTab, ResearchResourcePage|BacktestPane|F62,205,209,213,220,225,233 · V86 · B190,250|
|components/kite/BasketPane.tsx|KiteTab|BasketPane|B82,108,119,120 · F97,101|
|components/kite/BidsPane.tsx|KiteTab|BidsPane|V26 · F66,146 · T68,114,150,210 · B73,111,175,186,196,207,242,257|
|components/kite/BrokerReadStatus.tsx|OrdersPane, PortfolioPane, PositionsPane|BrokerReadStatus|B17|
|components/kite/ChangelogPane.tsx|KiteTab|ChangelogPane|D54 · B59,60,128,136,152,154,156 · F133,139|
|components/kite/ChartRenderBoundary.tsx|InstrumentPane|ChartRenderBoundary|B38|
|components/kite/ClassicMobileNavigation.tsx|MobileExperienceMenu, SimpleTerminal, WorkspaceRouter|ClassicMobileNavigation|B186,192,206,216,226,248,275,283,295,308,317 · O239 · F263|
|components/kite/CombinedPcrTimeTable.tsx|PcrPane|CombinedPcrTimeTable|B56 · T61 · D107|
|components/kite/ConfirmDialog.tsx|App, CentralConnections, ConnectPane, GitHubMergePanel, GammaMoveBoard, Administration|ConfirmDialog, ConfirmProvider|O67 · B91,99|
|components/kite/ConnectPane.tsx|KiteTab|AccountCard, ConnectPane|B107,141,169,269,344,356,406,415,418,640,644,667,679,693,696,721,731,732,751,785,804,808,824,849,875,882,889,898,907,953,994,997,1032,1048,1103,1108,1365,1399,1405,1513 · F355,715,720,727,779,820,839,842,845,960,970,982,1037,1089,1099,1340 · D694,748,763,773,799 · X1045|
|components/kite/CreateAlertModal.tsx|AlertsPane|CreateAlertModal|F33,57 · B48,66,67|
|components/kite/CreateGttModal.tsx|GttPane|CreateGttModal|F37 · B52,72,73 · X60,61,62,63|
|components/kite/CustomizeLayoutModal.tsx|KiteLayout|CustomizeLayoutModal|O74 · B118,155,162,190,218,225,253,285,309,336,371,391|
|components/kite/DailyLossLimitPanel.tsx|ConnectPane|DailyLossLimitPanel|F87,98 · B130|
|components/kite/DataLakePane.tsx|KiteTab, ResearchResourcePage|DataLakePane|V156 · B266,267,291,356 · F333|
|components/kite/DefaultSectionSettings.tsx|ConnectPane|DefaultSectionSettings|B92,134,149 · F196|
|components/kite/DelegatedTelegramPanel.tsx|ConnectPane|DelegatedTelegramPanel|F24,25 · X26 · B28,29|
|components/kite/DeliveryFlowView.tsx|GitHubConnections, ConnectPane, DeploymentConsole, PullRequestReportPane, ReleaseControlSection, ReleaseTrackerPane, ReleasesWorkspace|GitHubConnection, DeliveryFlowView|V65 · B123,143,146,179,183,199,215,222 · F133,134,196 · D206,219|
|components/kite/DeploymentConsole.tsx|PullRequestReportPane|DeploymentConsole|F73,79,84,88,98,104,114,122 · B109,147|
|components/kite/DesktopBookmarksSettings.tsx|NavigationSettings|DesktopBookmarksSettings|B31,33,35,50 · F41|
|components/kite/DirectionalModePanel.tsx|TradeRulesPanels|DirectionalModePanel|B246,269,352,425 · F331,387,410,472,483,492|
|components/kite/DisplayScaleSettings.tsx|ConnectPane|DisplayScaleSettings|F110 · B120|
|components/kite/EditAlertModal.tsx|AlertsPane|EditAlertModal|B30,46,47 · F34|
|components/kite/EgressAddressRow.tsx|KiteSessionGuard|EgressAddressRow|B37,168,171 · D151|
|components/kite/EnginePositionsPane.tsx|PortfolioPane, PositionsPane|EnginePositionsPane|B176,182,190 · T244|
|components/kite/EngineTerminal.tsx|KiteTab|EngineTerminal|B188,202,349,394,402,404,408|
|components/kite/FeatureVersionSettings.tsx|ConnectPane, KiteTab, OptionsIntelligencePane|PcrVersionSelector, FeatureVersionSettings|F11|
|components/kite/FeedTestSettings.tsx|ConnectPane|FeedTestSettings|F9 · B9,10|
|components/kite/FundsPane.tsx|KiteTab|FundsPane|B74,75|
|components/kite/GammaMoveSettingsPanel.tsx|ConnectPane|GammaMoveSettingsPanel|—|
|components/kite/GitHubMergePanel.tsx|DeliveryFlowView|GitHubMergePanel|B35,44 · X41 · F43|
|components/kite/GttOptionsModal.tsx|GttPane|GttOptionsModal|B63,79,80 · F72|
|components/kite/GttPane.tsx|OrdersPane|GttPane|B51,53,55,61,78,80 · T55,84 · V65|
|components/kite/HelpPane.tsx|KiteTab|HelpPane|—|
|components/kite/InfoTooltip.tsx|SterlingKiteEnginePane, EngineToolbar, EntryDecision, SignalBoard, StatCard|Tip|—|
|components/kite/InstrumentLabel.tsx|TradingViewKiteChartLegacy, BasketPane, BidsPane, GttOptionsModal, GttPane, KiteTicker, ModifyOrderModal, OrderWindow, OrdersPane, PortfolioPane, PositionsPane, SignalDetailPane, SignalImpactCalculator, SterlingKiteEnginePane, SterlingWatchList, BoardTicket, SignalBoard, ReplaySignalsTable, ReplaySummaryModal, ReplayTradesTable|InstrumentLabel|—|
|components/kite/InstrumentPane.tsx|KiteTab, PositionsPane|InstrumentPane|B113,1193,1194,1195,1196,1212,1213,1214,1215,1239,1240,1241,1242,1252,1253,1254,1255 · F1082|
|components/kite/KiteActionButtons.tsx|InstrumentPane, PortfolioPane, SignalDetailPane, SterlingKiteEnginePane, SterlingWatchList, SuperTrendSharedBoard, GammaMoveBoard, SnapbackBoard, useBoardRowActions|MobileBuyLabel, KiteActionButtons|B91,104,115,120,125,130,135,139,142|
|components/kite/KiteActivityRail.tsx|KiteLayout|KiteActivityRail|B46,70,77,127,151|
|components/kite/KiteAssistedLogin.tsx|ConnectPane, KiteSessionGuard|KiteAssistedLogin|B275,281,289,299,300,310,313,314,331,336,342,367,383,384,402 · F283,380 · D351|
|components/kite/KiteCommandPalette.tsx|KiteLayout|KiteCommandPalette|O140 · F185 · B219,252|
|components/kite/KiteDashboard.tsx|KiteTab|MarginCard, KiteDashboard|V92 · B97,109,195,243,311,339,340,349|
|components/kite/KiteExchangeSettingsCard.tsx|ConnectPane|KiteExchangeSettingsCard|B67,75,113 · F99|
|components/kite/KiteExpandableSheet.tsx|KiteSessionGuard, MobileBottomBarSettings, NotificationCentre, WorkspaceInformationWindow|KiteSheetGrip, KiteSheetFrame|B44,102 · O93|
|components/kite/KiteFooterPnl.tsx|KiteLayout|KiteFooterPnl|B70,84|
|components/kite/KiteFooterStatus.tsx|KiteLayout|KiteFooterStatus|B57,98|
|components/kite/KiteInteractionMotion.tsx|KiteTab|KiteInteractionMotion|O140|
|components/kite/KiteLayout.tsx|SimpleSettings, ClassicMobileNavigation, DefaultSectionSettings, KiteActivityRail, KiteCommandPalette, KiteSidebarNavigation, KiteTab, MobileExperienceMenu, StellarAppShell, StellarKiteLayout, SimpleTerminal|KiteLayout|B221,263,952,983,1022,1039,1045,1057,1063,1080,1090,1102,1117,1121,1122,1123,1160 · S938,953 · O1087,1159|
|components/kite/KiteLoader.tsx|ConnectPane, InstrumentPane, KiteSessionGuard, KiteTab, MacLoadingSurface, MotionStyleSettings, SterlingKiteEnginePane|KiteLoaderStyles, KiteLoader, ButtonLoader, KiteAuthOverlay|V94,204|
|components/kite/KiteLoginLinkFallback.tsx|ConnectPane, KiteLoginModal, KiteSessionGuard|KiteLoginLinkFallback|B18,20 · F23|
|components/kite/KiteLoginModal.tsx|ConnectPane|KiteLoginModal|O63 · B122,134|
|components/kite/KiteMobileAppCodeHandoff.tsx|KiteAssistedLogin, KiteLoginModal|KiteMobileAppCodeHandoff|B44|
|components/kite/KiteNotifications.tsx|KiteTab|KiteNotifications|—|
|components/kite/KitePaneErrorBoundary.tsx|AdaptiveEdgeRightSidebar, KiteTab|KitePaneErrorBoundary|B36,50|
|components/kite/KitePortfolioAnalyticsModal.tsx|PortfolioPane, PositionsPane|KitePortfolioAnalyticsModal|B31|
|components/kite/KiteProtectedLogout.tsx|KiteSessionGuard|KiteProtectedLogout|B46,56,62,65,69 · X52|
|components/kite/KiteRejectedCredentialsEditor.tsx|KiteAssistedLogin|KiteRejectedCredentialsEditor|B82,103,104 · F91,95,99|
|components/kite/KiteSessionGuard.tsx|KiteTab|KiteSessionGuard|O241 · B260,264,274,276,280,292,298,330,331,342,345,346,353 · D335,339,349 · F352|
|components/kite/KiteSettingsPopover.tsx|PortfolioPane, PositionsPane|KiteSettingsPopover|B62,73,74,87 · X80,94|
|components/kite/KiteSidebarNavigation.tsx|KiteLayout|KiteSidebarNavigation|D28 · B58,70,81,85,88|
|components/kite/KiteStartupSurfaces.tsx|KiteTab|KiteStartupCoordinator, WatchlistStartupBoundary, EngineStartupBoundary, TickerStartupBoundary|—|
|components/kite/KiteTab.tsx|SimpleTerminal|KiteTab|B107 · S111|
|components/kite/KiteTelegramPanel.tsx|ConnectPane|BrandIconPicker, KiteTelegramPanel|B69,111,180,278,281,328,331,332,360,388,407,411,443 · F250,254,266 · X275,326,426|
|components/kite/KiteTicker.tsx|KiteTab|KiteTicker|V99 · B179|
|components/kite/LiveOperationsPanel.tsx|KiteTab|LiveOperationsPanel|—|
|components/kite/MacLoadingSurface.tsx|KiteDashboard, KiteSessionGuard, KiteStartupSurfaces|MacLoadingStyles, MacSkeleton, MacReveal, MacBootOverlay|—|
|components/kite/MarketDataPane.tsx|KiteTab, ResearchResourcePage|MarketDataPane|T99,135,211 · F180,184,190,194,255 · X197,200 · B202,295,303,304,305|
|components/kite/MarketDepthPanel.tsx|BoardDetailPane|DepthLadder, QuoteStats|—|
|components/kite/MobileBottomBarSettings.tsx|KiteLayout, ProfileMenu|MobileBottomBarSettings, MobileBottomBarSettingsButton|B43,79,82,103 · X57,74|
|components/kite/MobileExperienceMenu.tsx|SimpleTerminal|MobileExperienceMenu|B33|
|components/kite/MobileFooterToggle.tsx|KiteLayout|MobileFooterToggle|B87|
|components/kite/MobilePullToRefresh.tsx|KiteLayout|MobilePullToRefresh|O14|
|components/kite/ModeToggle.tsx|TradeRulesPanels, TradingModeControls|ModeToggle|B76,88|
|components/kite/ModifyOrderModal.tsx|OrdersPane|ModifyOrderModal|B53,73,77,78 · F57,63,69|
|components/kite/MotionStyleSettings.tsx|ConnectPane|MotionStyleSettings|X56|
|components/kite/MutualFundsPane.tsx|KiteTab|MutualFundsPane|F31,78,80,84,85,170,172,176 · B88,179 · T108,137,200|
|components/kite/MyTelegramCard.tsx|ConnectPane|MyTelegramCard|B49,78,95,103,105,116 · D110 · F113|
|components/kite/NavigationIcon.tsx|ClassicMobileNavigation, DesktopBookmarksSettings, KiteActivityRail, KiteCommandPalette, KiteLayout, KiteSidebarNavigation, NavigationSettings, PinnedNavigationSettings, MobileWorkspaceNavigation, Administration|NavigationIcon|—|
|components/kite/NavigationSettings.tsx|ConnectPane, ProfileMenu|NavigationSettings|F38 · B55,59,67|
|components/kite/NotificationCentre.tsx|KiteLayout, KiteTab, StellarKiteLayout|AlertBody, NotificationCentre, NotificationBell|B83,109,122,124|
|components/kite/NotificationChannelsSettings.tsx|ConnectPane|NotificationChannelsSettings|X76 · F79,171,176,180 · B84,85,86,87,184|
|components/kite/OIView.tsx|InstrumentPane|OIView|B210|
|components/kite/OrderHistoryRow.tsx|OrdersPane|OrderHistoryRow|—|
|components/kite/OrderWindow.tsx|KiteTab|OrderWindow|F373,390,485,490,521,680,765 · B378,379,381,394,395,406,421,426,428,444,478,550,578,579,585,586,587,639,695 · X455,515,568,659,678 · O614 · V665|
|components/kite/OrdersPane.tsx|KiteTab|OrdersPane|B81,89,109,135,144,159,160,189,202,209,259,300 · V97,194 · F124 · T128,238 · S301|
|components/kite/PaneHeaderActions.tsx|AdaptiveEdgeRightSidebar, KiteLayout, SterlingKiteEnginePane|PaneHeaderActions|—|
|components/kite/PcrPane.tsx|KiteTab|PcrPane|B382,386,393,398,399,403,405,415,418,421,440,645 · S382 · O390 · X410,446,457 · F427 · T497,584,656 · D717|
|components/kite/PendingGttProtectionWatcher.tsx|KiteTab|PendingGttProtectionWatcher|—|
|components/kite/PinnedNavigationSettings.tsx|NavigationSettings|PinnedNavigationSettings|B31,33,35,50 · F41|
|components/kite/PortfolioPane.tsx|KiteTab|ConvertControl, PortfolioPane|B74,118,145,196,483,526,534,546,587 · F105,115,487,567 · T167,498,576 · X501,517 · D550|
|components/kite/PositionsPane.tsx|KiteTab|PositionsPane|F61,62,246,256 · B65,66,88,245,247,248,249,255,257,258,259,271,281,292,300,301,302,304,305,306,308,309,310 · T268 · X270,275 · D295|
|components/kite/PriceCell.tsx|SterlingWatchList|PriceCell|—|
|components/kite/PriceRulesPanel.tsx|ConnectPane, KiteTab, PriceRulesBoard|PriceRulesPanel|B116,139,140,152,153,154,166,173,175,176,177,178,179 · F124,127,130,131,132,133,134,143,146,147,148,149,150,155 · D137 · T137,158|
|components/kite/ProductionSettingsPanel.tsx|ConnectPane|ProductionSettingsPanel|B124,204,212,228 · F160,165,175,180,183,186 · X171,211|
|components/kite/ProfileMenu.tsx|AccountMenu, StellarHub, SimpleTerminal, WorkspaceRouter|ProfileMenu|B250,319,320,328,334,372,377,396,400,403,407,411,450,478,487,547,570,581 · O283 · F441,462,529,533,537,541|
|components/kite/ProfilePhotoCropper.tsx|ProfileMenu|ProfilePhotoCropper|F208 · B213,214,215|
|components/kite/PullRequestReportPane.tsx|DeploymentConsole, ReleaseControlSection, ReleasesWorkspace|PullRequestReportPane|B139,164,186,192 · F150,179,184 · T189 · D194|
|components/kite/PushSettings.tsx|AccountMenu, ConnectPane, KiteSessionGuard, ProfileMenu|PushSettings|B23,25 · F23 · X24,25|
|components/kite/ReleaseControlPanel.tsx|ChangelogPane, ReleasesWorkspace|ReleaseControlPanel|B42,84,112,114|
|components/kite/ReleaseControlSection.tsx|PullRequestReportPane|ReleaseControlSection|B25,114,115,180,192 · F108,113 · D145,157,161 · T175 · X188|
|components/kite/ReleaseTrackerPane.tsx|ReleasesWorkspace|ReleaseTrackerPane|B171,190,198,211,250,254,257,263 · F197 · D252,260 · T269 · X295|
|components/kite/ReleasesWorkspace.tsx|GitHubWorkspace|ReleasesWorkspace|B62,69,70,76,91|
|components/kite/SetupChart.tsx|KiteTab|SetupChart|B85,92|
|components/kite/SharedRiskSettings.tsx|ConnectPane|SharedRiskSettings|B30 · X39 · F40|
|components/kite/SignalDetailPane.tsx|KiteTab|SignalDetailPane|B488,514,515|
|components/kite/SignalEngineOrderSettings.tsx|ConnectPane|SignalEngineOrderSettings|B153,196,211,299,387,396|
|components/kite/SignalImpactCalculator.tsx|SignalDetailPane|SignalImpactCalculator, PremiumBreakdown|B188,300,321 · F201,210 · T221,391|
|components/kite/SignalMarker.tsx|SterlingWatchList|SignalMarker|—|
|components/kite/SpectrumSettings.tsx|SimpleSettings, ConnectPane|SpectrumSettings|F45,53,88,97 · X69 · B75,77,103,104,105|
|components/kite/SterlingKiteEnginePane.tsx|AdaptiveEdgeRightSidebar, SterlingKiteEngineWithExpiry|Arrow, SortHeaderDiv, SignalTableSettingsPanel, SterlingKiteEnginePane|V131,132 · B317,333,352,443,458,522,590,619,1130,1327,1459,1475 · X317,484 · F503|
|components/kite/SterlingKiteEngineWithExpiry.tsx|AdaptiveEdgeRightSidebar|SterlingKiteEngineWithExpiry|—|
|components/kite/SterlingUsersPanel.tsx|CentralConnections, ProfileMenu, Administration|SterlingUsersPanel|B138,144,150,164,168,173,185,307,371,396,411,414 · F142,355,367,380 · X386|
|components/kite/SterlingWatchList.tsx|SignalDetailPane, SterlingKiteEnginePane, SterlingWatchListWithHoldingsSync, BoardTicket|QuoteDetail, KiteSearchBar, SterlingWatchList|B90,92,321,351,410,429,751,923,1136,1137,1138,1142,1153,1154 · F307 · X375,381,400|
|components/kite/SterlingWatchListWithHoldingsSync.tsx|KiteTab|SterlingWatchListWithHoldingsSync|—|
|components/kite/SuperTrendEnginePanel.tsx|ConnectPane|SuperTrendEnginePanel|—|
|components/kite/SuperTrendSharedBoard.tsx|SterlingKiteEnginePane|SuperTrendSharedBoard|—|
|components/kite/TerminalFilterMenu.tsx|EngineTerminal|TerminalFilterMenu|B48,74|
|components/kite/ThemeToggle.tsx|SimpleTerminal|ThemeToggle|B59,64,65,66,67,68,69,70,71,72,73,74|
|components/kite/TodoPane.tsx|KiteTab|TodoPane|F187,189,245,247,250,256,289,290,291,313 · B197,258,283,300,317,318|
|components/kite/TradeRulesPanels.tsx|ConnectPane|ManualRulesPanel, AutomaticRulesPanel|B26 · F102,115,285,396,430,484,510|
|components/kite/TradingModeControls.tsx|TradingModePanel|TradingModeControls|B247,343,353,361,505,509 · F416 · X425 · O501|
|components/kite/TradingModePanel.tsx|ConnectPane|RunningRow, TradingModePanel|B161,204,234,266,298,332,382 · F421|
|components/kite/WorkspaceInformationWindow.tsx|AdaptiveEdgeRightSidebar, KiteLayout|WorkspaceInformationWindow|B119,146 · S119|
|components/kite/astro/KiteOrderCell.tsx|AstroPane|KiteOrderCell, AstroTrailWatcher|—|
|components/kite/astro/MonthHeat.tsx|AstroPane|MonthHeat|B51|
|components/kite/astro/NowBoard.tsx|AstroPane|NowBoard|B157,175,181|
|components/kite/astro/OrderCell.tsx|KiteOrderCell|OrderCell|O131 · B144,176,186,211|
|components/kite/astro/PlaybookBoard.tsx|AstroPane|PlaybookStrip, PlaybookNotes, PlaybookBoard|B156,176,200 · T234,284,315|
|components/kite/astro/SessionStrip.tsx|AstroPane|SessionStrip|V150|
|components/kite/astro/SimBoard.tsx|AstroPane|SimBoard|T64|
|components/kite/board/ApexAdaptivePreview.tsx|ApexBoard|ApexAdaptivePreview|D39,70 · B86,87|
|components/kite/board/ApexBoard.tsx|AdaptiveEdgeRightSidebar, ConnectPane|ApexSettingsPanel, ApexBoard|B106,107,108,109,313,322,326,327,335,337,338,339,348 · F151,321,332 · D270 · V345|
|components/kite/board/ApexPaperResearch.tsx|ApexBoard|ApexPaperResearch|D33 · B46,47,48,49|
|components/kite/board/BoardDetailPane.tsx|KiteTab|BoardDetailPane|B80|
|components/kite/board/BoardFilters.tsx|SterlingKiteEnginePane, EmaTrendBoard, GammaMoveBoard, SnapbackBoard|FilterToggle, ColumnsMenu, ModeFilter, BoardFilters|B34,153,204,333 · X36 · F194,284|
|components/kite/board/BoardTicket.tsx|SuperTrendSharedBoard, GammaMoveBoard, SnapbackBoard|BoardTicket|—|
|components/kite/board/EmaTrendBoard.tsx|AdaptiveEdgeRightSidebar|EmaTrendBoard|B168,172,177,179,233,237,265,275,277 · D183,214|
|components/kite/board/EmaTrendOperations.tsx|LiveOperationsPanel, EmaTrendBoard|EmaTrendOperations|B30,31,33,36|
|components/kite/board/EmaTrendReplay.tsx|EmaTrendBacktestPanel|EmaTrendReplay|F23,31 · B25,27,29|
|components/kite/board/EmaTrendTicket.tsx|BoardDetailPane, EmaTrendBoard|EmaTrendTicket|B34,39,51,53|
|components/kite/board/EngineToolbar.tsx|AdaptiveEdgeRightSidebar, SterlingKiteEnginePane|StateDot, EngineTabs, ToolbarButton, ScopeDivider, EngineToolbar|B77,122 · S78|
|components/kite/board/EntryDecision.tsx|BoardDetailPane, SignalBoard|EntryDecisionChip, EntryDecisionNote|—|
|components/kite/board/GammaMoveBoard.tsx|AdaptiveEdgeRightSidebar|GammaMoveBoard|B125,181,245,492,494,595,740 · T208 · F520,549 · D619|
|components/kite/board/GtiApproxBoard.tsx|AdaptiveEdgeRightSidebar|GtiApproxBoard|F58,59,70,71 · B60,64,72 · D81,100|
|components/kite/board/PriceRulesBoard.tsx|AdaptiveEdgeRightSidebar|PriceRulesBoard|F21 · X22 · B23,28,29,32,48|
|components/kite/board/ScanCountdownRing.tsx|AdaptiveEdgeRightSidebar|ScanCountdownRing|—|
|components/kite/board/ScanProgressRing.tsx|ScanCountdownRing|ScanProgressRing|V39|
|components/kite/board/SignalBoard.tsx|SuperTrendSharedBoard, BoardFilters, EmaTrendBoard, GammaMoveBoard, SnapbackBoard|SignalBoard|B493,851,1438|
|components/kite/board/SignalPriceBoard.tsx|—|SignalPriceBoard|—|
|components/kite/board/SnapbackBoard.tsx|AdaptiveEdgeRightSidebar|SnapbackBoard|B207,226,257,267,358,383 · D223,283 · X224|
|components/kite/board/StatCard.tsx|BoardDetailPane, SignalBoard|StatRow, StatTile, StatCard, StatCardGrid|—|
|components/kite/board/StepUpBoard.tsx|AdaptiveEdgeRightSidebar|StepUpBoard|T76,387 · B103,228,230,232,270,278,286,294,304,314,329 · S228,230,232 · F261|
|components/kite/board/StepUpDynamicMinuteHistory.tsx|StepUpObservedHistory|StepUpDynamicMinuteHistory, StepUpDynamicMinuteBatch|B57,62,63,76,82,115 · D65,66,70,83 · F72,73 · T78|
|components/kite/board/StepUpHybridPane.tsx|StepUpBoard|StepUpHybridPane|T15 · D25|
|components/kite/board/StepUpNextPane.tsx|ConnectPane, StepUpBoard|StepUpResearchPane, StepUpNextPane, StepUpSettingsPanel|T27,123 · F106,110,134,161 · B111,135,140,141,142,186,187,190,191,192,193 · S186,187 · D203|
|components/kite/board/StepUpObservedHistory.tsx|StepUpNextPane|StepUpObservedHistory, StepUpObservedRange|D51,118,201,253,263 · B119,120,125,135,137,182,188,205,242,245,248 · F181,187 · V183 · T197|
|components/kite/board/StepUpPaperPane.tsx|StepUpNextPane|StepUpPaperPane|F40 · B41|
|components/kite/board/StepUpQualificationAudit.tsx|StepUpObservedHistory, StepUpQualifiedPane|StepUpQualificationAudit|D19 · X25 · F26,27 · T29|
|components/kite/board/StepUpQualifiedPane.tsx|StepUpNextPane|StepUpQualifiedPane, StepUpRuntimeSettings|B48,141 · D78,88,119,136 · F146|
|components/kite/board/StepUpUnifiedHistory.tsx|StepUpNextPane|StepUpUnifiedHistory|F29 · B30 · T40|
|components/kite/board/StepUpUniversePane.tsx|StepUpNextPane|StepUpUniversePane|B138,139,140,141,142,163,165,174,179,186,191,193,194,195 · X145,160 · F150,151,172,178,183 · T158,217,218,222,226 · D166|
|components/kite/board/StrategyBoardFooter.tsx|SterlingKiteEnginePane, EmaTrendBoard, GammaMoveBoard, SnapbackBoard|StrategyBoardFooter|B40,46,47 · O44|
|components/kite/board/StrategyGuide.tsx|WorkspaceInformationWindow|StrategyGuide|B53|
|components/kite/board/StrategyModeInfo.tsx|EmaTrendSettings, GammaMoveSettings, SnapbackSettings, SuperTrendEnginePanel, WorkspaceInformationWindow|StrategyModeInfo|D50 · T53|
|components/kite/board/TodaySignalPriority.tsx|AdaptiveEdgeRightSidebar, KiteLayout, SterlingKiteEnginePane, WorkspaceInformationWindow, EmaTrendBoard, GammaMoveBoard, SnapbackBoard|TodaySignalPriorityProvider, TodaySignalPriorityStatus|D157|
|components/kite/board/ViewFiltersDisclosure.tsx|SterlingKiteEnginePane, BoardFilters|ViewFiltersDisclosure|B9|
|components/kite/board/tableMechanics.tsx|SterlingKiteEnginePane, SignalBoard|DraggableColHeader|—|
|components/kite/board/useBoardRowActions.tsx|SuperTrendSharedBoard, GammaMoveBoard, SnapbackBoard|—|—|
|components/kite/config/ConfigPrimitives.tsx|EmaTrendSettings, GammaMoveSettings, SnapbackScalpSettings, SnapbackSettings, DailyLossLimitPanel, ProductionSettingsPanel, SharedRiskSettings, SuperTrendEnginePanel, TradeRulesPanels, TradingModePanel, ApexBoard, ApexPaperResearch, StepUpNextPane, EmaTrendInstrumentPicker, ScanSettings, engineConfigDraft|AppliesChip, ScopeFilter, CrossLink, ConfigNote, PanelHeader, PanelSectionHeading, PanelCard, SettingsDraftBar, AdvancedSection|B57,83,319,341,364 · D401|
|components/kite/config/EmaTrendInstrumentPicker.tsx|EmaTrendSettings|EmaTrendInstrumentPicker|D107 · F114,119,126 · B156|
|components/kite/config/EmaTrendReadiness.tsx|EmaTrendSettings|EmaTrendReadiness|F21,24 · B27|
|components/kite/config/EnginePowerHeader.tsx|EmaTrendSettings, GammaMoveSettings, SnapbackSettings, SuperTrendEnginePanel|EnginePowerHeader|—|
|components/kite/config/OptionContractsPicker.tsx|SuperTrendEnginePanel|OptionContractsPicker|B95,121|
|components/kite/config/ScanSettings.tsx|GammaMoveSettings, SnapbackSettings, SuperTrendEnginePanel|InstrumentsGroup, SignalSourceGroup, ContractsGroup, ExpirySettingsGroup|F165 · B284|
|components/kite/config/engineConfigDraft.tsx|ConnectPane, TradeRulesPanels, TradingModePanel|EngineConfigDraftBar|—|
|components/kite/config/optionContractsMachinery.tsx|OptionContractsPicker|IndexExpirySection, ExpiryGroup|B211,398,633|
|components/kite/kiteSettingsPrimitives.tsx|EmaTrendSettings, GammaMoveSettings, SnapbackScalpSettings, SnapbackSettings, DailyLossLimitPanel, DisplayScaleSettings, HelpPane, ProductionSettingsPanel, SharedRiskSettings, SuperTrendEnginePanel, TradeRulesPanels, TradingModePanel, StepUpNextPane, ConfigPrimitives, EmaTrendInstrumentPicker, EnginePowerHeader, ScanSettings|Section, Field, ChoiceRow, Switch, CheckOption, DefaultBadge, NumberField|D75 · B259,298,427 · X300 · F370,479|
|components/kite/ops/BrokerExposureCard.tsx|LiveOperationsPanel|BrokerExposureCard|—|
|components/kite/ops/Card.tsx|LiveOperationsPanel, BrokerExposureCard, DeploymentCard, ExternalPositionsTable, OperatorActions, SafetyAdmissionCard|Card, Row|—|
|components/kite/ops/DeploymentCard.tsx|LiveOperationsPanel|DeploymentCard|—|
|components/kite/ops/ExternalPositionsTable.tsx|BrokerExposureCard|ExternalPositionsTable|T44|
|components/kite/ops/ModeBanner.tsx|LiveOperationsPanel|ModeBanner|—|
|components/kite/ops/OperatorActions.tsx|LiveOperationsPanel|OperatorActions|B33,51,70,80,90|
|components/kite/ops/SafetyAdmissionCard.tsx|LiveOperationsPanel|SafetyAdmissionCard|—|
|components/kite/ops/StatusBadge.tsx|BrokerExposureCard, DeploymentCard, SafetyAdmissionCard|StatusBadge|—|
|components/kite/ops/UnknownState.tsx|BrokerExposureCard, DeploymentCard|UnknownState, ValueOrUnknown|—|
|components/kite/pcrWidgets.tsx|CombinedPcrTimeTable, PcrPane, TickerPcr|IndexTile, Path|V449|
|components/kite/replay/ReplayBarControls.tsx|ReplayDock|ReplaySessionDropdown, ReplayHoursDropdown, ReplayStrategyDropdown, ReplaySizingDropdown|B60,90,106,126,218,234,247,297,329,409,437,512,540,553,580 · S92,108 · F151,170,186,352,362,458,593 · O434,537|
|components/kite/replay/ReplayDock.tsx|KiteLayout, StellarKiteLayout|ReplayDock|B96,111,404,444,470,471,490 · S98,113|
|components/kite/replay/ReplayFilters.tsx|ReplayDock|ReplayFilters|B38,163,179,198 · F68,77,90,110,130|
|components/kite/replay/ReplayFooterChip.tsx|KiteLayout|ReplayFooterChip|B39|
|components/kite/replay/ReplayIcons.tsx|ReplayBarControls, ReplayDock, ReplayFilters, ReplayFooterChip, ReplayShellBar, ReplayShortcuts, ReplaySignalsTable, ReplaySummaryModal, ReplayToastHost, ReplayTradesTable, ReplayTransport|Play, Pause, Stop, SkipStart, SkipEnd, StepBack, StepFwd, Signal, Trades, Split, Export, Calendar, Filter, Target, Close, ChevronDown, ChevronUp, Alert, Minimise, Half, Expand, Overlay, Fullscreen, Restore, DragGrip, Spinner|V33,115|
|components/kite/replay/ReplayMetricsStrip.tsx|ReplayDock|ReplayMetricsCard, ReplayMetricsStrip|—|
|components/kite/replay/ReplayShellBar.tsx|ReplayDock|ReplayShellBar, ReplayWindowControls|B45,66,77|
|components/kite/replay/ReplayShortcuts.tsx|ReplayDock|ReplayShortcuts|O41 · B50|
|components/kite/replay/ReplaySignalsTable.tsx|ReplayDock|ReplaySignalsTable|B317,332,357,416 · T336|
|components/kite/replay/ReplaySummaryModal.tsx|ReplayDock|ReplaySummaryModal|O161 · B181,279,294,309,312 · T397,501,564|
|components/kite/replay/ReplayTimeline.tsx|ReplayDock, ReplaySignalsTable, ReplayToastHost|ReplayTimeline|B297,336|
|components/kite/replay/ReplayToastHost.tsx|ReplayDock|ReplayToastHost|B116,128|
|components/kite/replay/ReplayTradesTable.tsx|ReplayDock|ReplayTradesTable|B513,557,575,792,808 · T541|
|components/kite/replay/ReplayTransport.tsx|ReplayDock|ReplaySpeedDropdown, ReplayTransport|B27,57,107,117,129,142,152,166|
|components/kite/replay/primitives/EmptyState.tsx|ReplaySignalsTable, ReplayTradesTable|EmptyState|—|
|components/kite/replay/primitives/ReplayPopover.tsx|ReplayBarControls, ReplayFilters, ReplayTransport|ReplayPopover|O93|
|components/kite/replay/primitives/Skeleton.tsx|ReplaySignalsTable, ReplayTradesTable|SkeletonRows|—|
|components/kite/replay/primitives/Sparkline.tsx|ReplaySummaryModal|Sparkline|V88|
|components/kite/ticker/TickerPcr.tsx|KiteTicker, TickerStripSettings|TickerPcr|—|
|components/kite/ticker/TickerStripSettings.tsx|ConnectPane|TickerStripSettings|X69,106 · B74,89,104,134 · F188|
|components/kite/ticker/TickerTile.tsx|KiteTicker, TickerStripSettings|TickerTile|V73 · B92,391|
|components/live/LiveFeedBadge.tsx|KiteRuntime|LiveFeedBadge|—|
|components/media/MediaAccountSettings.tsx|MediaWorkspace|MediaAccountSettings|B15,16,17|
|components/media/MediaHeaderControls.tsx|MediaWorkspace, SimpleTerminal|MediaHeaderControls|B126,131,132,133,137,138,142,156,160,164 · F128|
|components/navigation/MobileSheetPanel.tsx|AccountMenu, WorkspaceChooser, KiteExpandableSheet, ProfileMenu|MobileSheetPanel|B198|
|components/navigation/RouteBreadcrumbs.tsx|WorkspaceAccessRequest, KiteTab, PcrPane, ReleasesWorkspace, StellarAppShell, Administration, SterlingInformationPage, WorkspaceRouter|RouteBreadcrumbs|B19|
|components/radio/RadioWorkspace.tsx|MediaWorkspace, SimpleTerminal|RadioWorkspace|B156|
|components/sim/RunChip.tsx|SimBanner, SimStatusCard|RunChip|—|
|components/sim/SimBanner.tsx|StellarKiteLayout, SimpleTerminal|SimBanner|B79,83,125|
|components/sim/SimDeniedNote.tsx|ConnectPane, LiveOperationsPanel, TradingModeControls, TradingModePanel|SimDeniedNote|B29|
|components/sim/SimDialog.tsx|SimStatusCard, StrategyModeSelector|SimDialog|O66 · F84 · B102,106|
|components/sim/SimFullscreenTag.tsx|KiteLayout|SimFullscreenTag|—|
|components/sim/SimStatusCard.tsx|SimBanner|SimStatusCard|B110,111,140,143 · F120|
|components/sim/SpectrumNavigation.tsx|SimpleTerminal|SpectrumNavigation|B38,52|
|components/sim/StrategyModeSelector.tsx|TradeRulesPanels, TradingModeControls|StrategyModeSelector|B110|
|components/sim/ViewQueryProvider.tsx|KiteRuntime|ViewQueryProvider|—|
|components/stellar/MobileWorkspaceNavigation.tsx|StellarAppShell, StellarKiteLayout|MobileWorkspaceNavigation|B72,77,84,91,97|
|components/stellar/StellarAccountHeading.tsx|AccountMenu, ProfileMenu, WorkspaceRouter|StellarAccountHeading|—|
|components/stellar/StellarActionMenu.tsx|PositionsPane|StellarActionMenu|B121|
|components/stellar/StellarAppShell.tsx|MobileWorkspaceNavigation, StellarHub, ControlHome, WorkspaceRouter|StellarAppShell|B186,187,188,189,193,199,206,210,211,214,215,224,227,228,229,259,262,264 · O261|
|components/stellar/StellarCommandPalette.tsx|StellarAppShell|StellarCommandPalette|O30 · F31 · B35|
|components/stellar/StellarDashboard.tsx|KiteTab|StellarMarketHistory, StellarDashboard|B26,27,57,116,140 · F56,142 · V61 · T122 · D134|
|components/stellar/StellarFundsOverview.tsx|FundsPane, StellarPositionDepth|StellarFundsOverview|B44,45|
|components/stellar/StellarHub.tsx|WorkspaceRouter|StellarHub|B37,38,46,48|
|components/stellar/StellarKiteLayout.tsx|KiteTab|StellarKiteLayout|F126 · B140,142,147 · X142 · D142|
|components/stellar/StellarKitePulse.tsx|StellarKiteLayout|StellarKitePulse|B34|
|components/stellar/StellarPositionDepth.tsx|PositionsPane|StellarPositionDepth|T19|
|components/stellar/StellarSignalLevels.tsx|BoardDetailPane|StellarSignalLevels|—|
|components/stellar/StellarTicker.tsx|KiteTab|StellarTicker|B15,21,23|
|components/stellar/StellarTradeDialog.tsx|BasketPane, CreateAlertModal, CreateGttModal, EditAlertModal, GttOptionsModal, KitePortfolioAnalyticsModal, KiteSettingsPopover, ModifyOrderModal|StellarTradeDialog|O18|
|components/stellar/StellarUI.tsx|AlertsPane, BidsPane, BrokerReadStatus, GttPane, KiteTab, OrdersPane, PortfolioPane, PositionsPane, StellarCommandPalette, StellarDashboard, StellarFundsOverview, StellarHub, StellarKiteLayout, StellarPositionDepth, StellarSignalLevels, StellarTicker, StellarWorkspaceUI, ResearchResourcePage|StellarBadge, StellarCard, StellarSkeleton, StellarEmpty, StellarInfo, StellarSegmented, StellarMeter|B22,34|
|components/stellar/StellarWorkspaceUI.tsx|AlertsPane, BidsPane, GttPane, KiteTab, MarketDataPane, MutualFundsPane, OrdersPane, PortfolioPane, PositionsPane, StellarFundsOverview, StellarPositionDepth|StellarSectionTabs, StellarSummary, StellarToolbar, StellarSnapshot, StellarQueryState, StellarDialog|B15,56,68 · S15,24 · O66|
|components/stellar/WorkbenchPreferenceOwner.tsx|WorkspaceRouter|WorkbenchPreferenceOwner|—|
|components/stellar/WorkspaceModel.tsx|WorkspaceChooser, StellarHub|WorkspaceModel, WorkspaceJourney|D47 · B50|
|components/telegram/TelegramJourney.tsx|TelegramAccessHub, MyTelegramCard|TelegramJourney|—|
|components/truedata/TrueDataCredentialsPanel.tsx|ConnectPane, TradingModePanel|DataSourceSelector, TrueDataCredentialsPanel|B218,249,252,319,343,354,542,590,613 · F282,290,300,311,504,554,563,572,582|
|components/tv/TvWorkspace.tsx|MediaWorkspace, SimpleTerminal|TvWorkspace|B181|
|control/ControlHome.tsx|WorkspaceRouter|ControlHome|—|
|control/ControlNavigation.tsx|StellarAppShell|ControlNavigation|F25 · B35,37|
|control/PageTemplate.tsx|StellarKiteLayout, ControlHome, Administration|PageHeader, PageTemplate|—|
|control/ResearchResourcePage.tsx|KiteTab|ResearchResourcePage|—|
|features/brokers/BrokerAccessPanel.tsx|CentralConnections|BrokerAccessPanel|B10,11|
|features/options-intelligence/OptionsIntelligencePane.tsx|KiteTab|OptionsIntelligencePane|B16|
|features/options-intelligence/PcrAnalysisWorkspace.tsx|OptionsIntelligencePane|PcrAnalysisWorkspace|F27,29,31 · B30,37 · D37|
|features/options-intelligence/PcrArchiveExport.tsx|PcrResearchTools|PcrArchiveExport|B38,41,42 · F40|
|features/options-intelligence/PcrArchiveOutcomeSummary.tsx|PcrSavedOpportunities|PcrArchiveOutcomeSummary|D5 · T9|
|features/options-intelligence/PcrAutomaticScan.tsx|PcrSavedOpportunities, PcrSignalWorkspace|PcrAutomaticScan|B129,130,131,132,135,136 · X133 · D143,146,150|
|features/options-intelligence/PcrBatch.tsx|PcrFrozenStudy, PcrReplay|PcrBatch|F96,97,98,99 · B101 · T108 · D118,119,120|
|features/options-intelligence/PcrCompactSignalCard.tsx|PcrLifecycle, PcrSavedOpportunities, PcrScalpObservationCard, PcrSignalWorkspace|PcrCompactSignalCard, PcrCardPlanning|D13 · V18|
|features/options-intelligence/PcrDataCoverage.tsx|PcrResearchTools|PcrDataCoverage|B17 · T18|
|features/options-intelligence/PcrDurableRecorder.tsx|PcrResearchTools|PcrDurableRecorder|B58,59,60 · T64|
|features/options-intelligence/PcrDurableStream.tsx|PcrSignalWorkspace|PcrDurableStream|B39,100,101,102|
|features/options-intelligence/PcrFrozenStudy.tsx|PcrReplay|PcrFrozenStudy|F237,240,241,242,243,244,249,250,251,255,256,259 · X238,246,253 · D248,269,278,279 · B257,260,264 · T267,270,272,277|
|features/options-intelligence/PcrJobMetadata.tsx|PcrAutomaticScan, PcrDurableStream|PcrJobMetadata|B34|
|features/options-intelligence/PcrLifecycle.tsx|PcrSavedOpportunities, PcrStrikeComparison|PcrLifecycleCard, PcrLifecycle|F128,129,130 · X131 · B132,133,137|
|features/options-intelligence/PcrOperationalReadiness.tsx|PcrResearchTools|PcrOperationalReadiness|B35|
|features/options-intelligence/PcrPlanningReferences.tsx|PcrAutomaticScan|PlanningReferences|—|
|features/options-intelligence/PcrPositioning.tsx|PcrResearchTools|PcrPositioning|V18 · T27|
|features/options-intelligence/PcrReplay.tsx|PcrBatch, PcrFrozenStudy, PcrResearchTools, PcrSixPrinciples, PcrStrikeComparison|PcrReplay|B102,103,104,106,107,108,111,122 · F115,116,117,118,119|
|features/options-intelligence/PcrResearchTools.tsx|PcrAnalysisWorkspace|PcrResearchTools|B36,38 · D41|
|features/options-intelligence/PcrSavedOpportunities.tsx|PcrSignalWorkspace|PcrSavedOpportunities|B317,322,323,328,332,337,338 · D327,330,342 · X331|
|features/options-intelligence/PcrScalpObservationCard.tsx|PcrSavedOpportunities, PcrScalpProgress|PcrScalpObservationCard|—|
|features/options-intelligence/PcrScalpProgress.tsx|PcrSignalWorkspace|PcrScalpProgress|—|
|features/options-intelligence/PcrSignalIntelligence.tsx|PcrLifecycle, PcrSavedOpportunities, PcrScalpObservationCard, PcrSignalWorkspace|PcrSignalIntelligence|V16|
|features/options-intelligence/PcrSignalWorkspace.tsx|OptionsIntelligencePane|SignalCard, PcrSignalWorkspace|B89,92,95 · D93,100,104|
|features/options-intelligence/PcrSixPrinciples.tsx|PcrReplay|PcrSixPrinciples|D48,49,52,55,58,59 · T48|
|features/options-intelligence/PcrStrikeComparison.tsx|PcrReplay|PcrStrikeComparison|B125,137 · F129,130,131,133,134,135,136 · T143 · D149|
|main.tsx|—|—|—|
|pages/Administration.tsx|WorkspaceRouter|Administration|B132,137,141,144,147,168,179,180,181,184,190,194,199,202,204,208,209,210,211,215,220 · D173 · F185 · X186,189|
|pages/Dashboard.tsx|KiteRuntime|Dashboard|—|
|pages/GitHubWorkspace.tsx|WorkspaceRouter|GitHubWorkspace|—|
|pages/KiteRuntime.tsx|WorkspaceRouter|KiteRuntime|—|
|pages/MediaDeck.tsx|WorkspaceRouter|MediaDeck|—|
|pages/MediaWorkspace.tsx|MediaDeck|MediaWorkspace|—|
|pages/SimpleTerminal.tsx|Dashboard, Terminal|SimpleTerminal|B361,375,397,411,436,457,464|
|pages/SterlingInformationPage.tsx|App, WorkspaceRouter|SterlingInformationPage|B15,32,34|
|pages/Terminal.tsx|Dashboard|Terminal|—|
|pages/WorkspaceRouter.tsx|App, LoginGate, StellarAppShell, StellarHub, ControlHome, MediaDeck|WorkspaceRouter|B296,301,333,337|
|refresh/PaneFreshness.tsx|KiteLayout, StellarKiteLayout|PaneFreshness, PullToRefresh|B37|
|refresh/RefreshScope.tsx|KiteLayout, StellarKiteLayout, PaneFreshness|RefreshScope|—|
|sdl/components/Button.tsx|Overlay, Toast|Button, IconButton|B21,43|
|sdl/components/Controls.tsx|—|Switch, Chip, Segmented, Tabs|B17,57,79 · X17 · S77,79|
|sdl/components/DataState.tsx|KiteDashboard|DataState|—|
|sdl/components/Layout.tsx|—|ListRow, Card, Field, SelectField, TextAreaField, SuggestionField|B22 · F52,68,83|
|sdl/components/Overlay.tsx|—|Dialog, Drawer|O47|
|sdl/components/Primitives.tsx|—|PageHeader, Text, Grid, DataTable, ChartFrame, PopoverSurface, Tooltip, Skeleton, EmptyState|T99|
|sdl/components/Toast.tsx|—|ToneIcon, Toast, ToastStack|—|
|styles/kiteUI.tsx|UnifiedBacktestPane, AdaptiveEdgePositionCalculator, AdaptiveEdgeRightSidebar, AstroPane, BasketPane, BidsPane, ConnectPane, CreateAlertModal, CreateGttModal, CustomizeLayoutModal, DisplayScaleSettings, EditAlertModal, EnginePositionsPane, EngineTerminal, GttOptionsModal, HelpPane, InfoTooltip, InstrumentPane, KiteActionButtons, KiteActivityRail, KiteCommandPalette, KiteDashboard, KiteLayout, KiteLoader, KiteLoginModal, KitePortfolioAnalyticsModal, KiteSessionGuard, KiteSettingsPopover, KiteStartupSurfaces, KiteTab, MacLoadingSurface, MarketDepthPanel, ModifyOrderModal, NotificationCentre, OIView, OrderWindow, SetupChart, SignalDetailPane, SignalImpactCalculator, SterlingKiteEnginePane, SterlingWatchList, BoardDetailPane, BoardFilters, EngineToolbar, EntryDecision, GammaMoveBoard, ScanProgressRing, SignalBoard, SnapbackBoard, StatCard, StrategyGuide, StrategyModeInfo, OptionContractsPicker, optionContractsMachinery, kiteSettingsPrimitives, TickerStripSettings, TickerTile|Icons|—|

## Appendix B · Protected player element schedule

These are literal DOM anchors, including elements in dynamically inserted fragments. Keep each in its original document and preserve IDs, media nodes and command targets. Use the source tag for behavior and §5 for placement. Repeated rows and generated controls inherit their container's binding. Hidden file inputs and engine elements remain nonvisual. SVG definitions do not acquire hit targets.

### Space · /backend/app/media_templates/tv.html

|DOM ID|Line|Element|Recipe or region|
|---|---:|---|---|
|sterling-tv-dynamic-background|685|style|Parent layout|
|tv-tools-reveal|710|button|B / S if selection|
|sidebar-backdrop|716|div|Transport or P|
|overlay-sidebar|718|aside|Transport or P|
|drawer-startup-name|755|p|Parent layout|
|drawer-sub-count|771|span|Parent layout|
|drawer-subscriptions-list|773|div|L collection|
|drawer-explore-languages|781|div|Parent layout|
|global-header|789|header|Parent layout|
|search-input|807|input|F|
|clear-search-btn|814|button|I|
|search-dropdown|822|div|Menu|
|search-dropdown-header|823|div|Menu|
|search-dropdown-status|824|span|Menu|
|search-dropdown-count|825|span|Menu|
|search-dropdown-list|827|div|Menu|
|header-indian-btn|834|button|I|
|active-sources-badge|842|span|G / S if interactive|
|startup-channel-modal|850|dialog|Editor / Sheet|
|modal-current-startup-name|863|p|Editor / Sheet|
|modal-current-startup-meta|864|p|Editor / Sheet|
|startup-search-input|877|input|F|
|startup-channels-list|886|div|L collection|
|custom-startup-name|889|input|F|
|custom-startup-url|890|input|F|
|source-manager-modal|901|dialog|Editor / Sheet|
|mode-all-urls-btn|924|button|I|
|mode-selected-urls-btn|927|button|I|
|source-form-title|943|span|H2 or item title|
|cancel-edit-source-btn|944|button|I|
|edit-source-id|946|input|F|
|source-name-input|948|input|F|
|source-url-input|949|input|F|
|save-source-btn|950|button|I|
|iptv-sources-list|956|div|L collection|
|hover-preview-checkbox|960|input|X|
|sleep-timer-btn|964|button|I|
|app-workspace|978|div|Parent layout|
|main-scroll|980|main|Parent layout|
|player-stage|985|section|Parent layout|
|watch-columns|986|div|Parent layout|
|left-watch-column|989|div|Parent layout|
|multiview-quad-grid|992|div|Parent layout|
|mobile-sticky-player-wrap|995|div|Parent layout|
|video-surface-card|996|div|Parent layout|
|video-player|1001|video|Persistent player|
|embed-fallback|1013|iframe|Persistent player|
|tv-mobile-play|1021|button|I|
|mobile-unmute-pill|1027|button|I|
|gesture-feedback-pill|1033|div|G / S if interactive|
|stats-for-nerds|1036|div|Parent layout|
|stat-res|1041|span|Parent layout|
|stat-aspect|1042|span|Parent layout|
|stat-bw|1043|span|Parent layout|
|stat-eq|1044|span|Parent layout|
|stat-buffer|1045|span|Parent layout|
|stat-dropped|1046|span|Parent layout|
|stat-relay|1047|span|Parent layout|
|subtitle-settings-popover|1051|div|Menu|
|audio-eq-popover|1085|div|Menu|
|audio-eq-options|1090|div|Parent layout|
|quality-popover|1110|div|Menu|
|quality-levels-list|1115|div|L collection|
|cc-subtitle-overlay|1121|div|H2 or item title|
|cc-subtitle-text|1122|div|H2 or item title|
|player-spinner|1128|div|Parent layout|
|spinner-label|1130|p|Parent layout|
|custom-video-hud|1136|div|Parent layout|
|scrub-hover-pill|1144|div|G / S if interactive|
|scrub-progress-bar|1146|div|Transport or P|
|hud-play-icon|1154|i|Parent layout|
|hud-vol-icon|1163|i|Parent layout|
|hud-volume-slider|1165|input|F|
|hud-eq-btn|1173|button|I|
|hud-eq-label|1175|span|Parent layout|
|hud-fit-btn|1178|button|I|
|hud-cc-btn|1182|button|I|
|cc-active-line|1184|span|Parent layout|
|hud-quality-badge|1189|span|G / S if interactive|
|hud-theatre-btn|1196|button|I|
|yt-metadata-below|1212|div|Parent layout|
|active-poster|1214|img|Artwork|
|active-title|1217|h1|H2 or item title|
|active-subtitle|1225|p|H2 or item title|
|fav-action-btn|1230|button|I|
|server-badge|1237|button|B / S if selection|
|mobile-upnext-toggle|1247|button|B / S if selection|
|mobile-upnext-chevron|1249|span|Parent layout|
|watch-up-next-rail|1259|aside|R|
|right-rail-title|1264|span|R|
|right-rail-total-badge|1266|span|R|
|right-rail-chips|1270|div|R|
|rchip-suggestions|1271|button|B / S if selection|
|rchip-same_lang|1272|button|B / S if selection|
|rchip-epg|1273|button|B / S if selection|
|rchip-recently_played|1274|button|I|
|rchip-indian|1275|button|B / S if selection|
|right-contextual-subbar|1279|div|Transport or P|
|up-next-container|1282|div|Parent layout|
|catalog-section|1292|section|Parent layout|
|media-catalog-title|1295|h2|H2 or item title|
|sticky-chip-bar|1302|div|Transport or P|
|category-chips|1307|div|G / S if interactive|
|catalog-showing-count|1308|span|Parent layout|
|catalog-lang-select|1315|select|F|
|catalog-genre-select|1326|select|F|
|dynamic-category-pills-row|1338|div|G / S if interactive|
|indian-regional-Subbar|1341|div|Transport or P|
|platform-viewport|1345|div|Parent layout|
|load-more-wrap|1348|div|Parent layout|
|load-more-catalog-btn|1349|button|I|
|auto-infinite-scroll-toggle|1353|input|F|
|scroll-mini-dock|1365|div|Parent layout|
|pip-drag-header|1366|div|Parent layout|
|pip-title-label|1369|span|H2 or item title|
|scroll-mini-video-slot|1381|div|Parent layout|
|pip-resize-handle|1383|div|Parent layout|
|toast|1415|div|Status|
|bg|1604|linearGradient|Parent layout|
|glow|1609|radialGradient|Parent layout|
|tm-search-input|4859|input|F|
|tv-scroll-strip|4871|div|R|
|tv-scroll-title|4871|strong|H2 or item title|
|tv-scroll-sub|4871|small|Parent layout|
|tm-now-group|4871|strong|Parent layout|
|tm-now-title|4871|h2|H2 or item title|
|tm-now-subtitle|4871|p|H2 or item title|
|tv-about-title|4871|strong|H2 or item title|
|tv-about-meta|4871|p|Parent layout|
|tm-now-next|4871|div|Parent layout|
|tm-now-related-title|4871|h3|H2 or item title|
|tm-now-related|4871|div|Parent layout|
|a|4887|linearGradient|Parent layout|
|tm-queue-items|5048|div|L collection|
|tv-delist-placement|5059|select|F|

### Echo · /backend/app/media_templates/radio.html

|DOM ID|Line|Element|Recipe or region|
|---|---:|---|---|
|sterling-radio-mobile-recovery|243|style|Parent layout|
|audio-engine|284|audio|Persistent player|
|m3u-file|285|input|F|
|toast|288|div|Status|
|toast-msg|290|span|Status|
|boot-resume-banner|294|div|Parent layout|
|boot-resume-text|296|span|Parent layout|
|startup-modal|302|dialog|Editor / Sheet|
|boot-opt-last|312|button|B / S if selection|
|boot-last-station-name|315|div|Parent layout|
|boot-opt-custom|320|button|B / S if selection|
|boot-opt-quiet|328|button|B / S if selection|
|startup-channel-select|342|select|F|
|audio-dsp-modal|354|dialog|Editor / Sheet|
|qprof-hifi|367|button|B / S if selection|
|qprof-balanced|368|button|B / S if selection|
|qprof-datasaver|369|button|B / S if selection|
|dsp-flat|376|button|B / S if selection|
|dsp-bass|377|button|B / S if selection|
|dsp-vocal|378|button|B / S if selection|
|dsp-spatial|379|button|B / S if selection|
|dsp-swclean|380|button|B / S if selection|
|dsp-classical|381|button|B / S if selection|
|eq-bass|388|input|F|
|eq-bass-val|389|span|Parent layout|
|eq-mid|393|input|F|
|eq-mid-val|394|span|Parent layout|
|eq-treble|398|input|F|
|eq-treble-val|399|span|Parent layout|
|library-app|412|div|Parent layout|
|sp-search-desktop|427|input|F|
|sp-clear-desktop|431|button|I|
|radio-extras-btn|439|button|I|
|sp-mchip-all|450|button|B / S if selection|
|sp-mchip-sw|451|button|B / S if selection|
|sp-mchip-air|452|button|B / S if selection|
|sp-mchip-te|453|button|B / S if selection|
|sp-mchip-ta|454|button|B / S if selection|
|sp-mchip-feat|455|button|B / S if selection|
|sp-mchip-pod|456|button|B / S if selection|
|sp-mob-search-bar|461|div|Transport or P|
|sp-search-mobile|463|input|F|
|sp-clear-mobile|467|button|I|
|sp-lib-counter|483|span|Parent layout|
|slib-recents|487|button|B / S if selection|
|slib-most|488|button|B / S if selection|
|slib-liked|489|button|I|
|slib-sw|490|button|B / S if selection|
|slib-air|491|button|B / S if selection|
|sp-library-list|494|div|L collection|
|sp-chip-all|501|button|B / S if selection|
|sp-chip-sw|502|button|B / S if selection|
|sp-chip-air|503|button|B / S if selection|
|sp-chip-te|504|button|B / S if selection|
|sp-chip-ta|505|button|B / S if selection|
|sp-chip-feat|506|button|B / S if selection|
|sp-chip-pod|507|button|B / S if selection|
|sw-tuner-deck|514|section|Parent layout|
|sw-freq-pill|518|span|G / S if interactive|
|sw-band-badge|521|span|G / S if interactive|
|sw-nearest-title|525|span|H2 or item title|
|sw-expand-btn|537|button|I|
|sw-expand-icon|539|i|Parent layout|
|sw-tuner-drawer|545|div|Parent layout|
|sw-band-marks|548|div|Parent layout|
|sw-ruler-labels|558|div|Parent layout|
|sw-freq-slider|560|input|F|
|radio-home-quick|570|section|Parent layout|
|sp-top-compact-grid|571|div|Parent layout|
|sp-podcast-box|575|section|Parent layout|
|sp-pod-art|578|img|Artwork|
|sp-pod-title|580|h3|H2 or item title|
|sp-pod-author|581|p|Parent layout|
|sp-pod-episodes|588|div|Parent layout|
|sp-recents-section|592|section|Parent layout|
|sp-recents-carousel|597|div|R|
|sp-suggested-section|601|section|Parent layout|
|sp-suggested-heading|603|h2|H2 or item title|
|sp-suggested-carousel|606|div|R|
|sp-mostplayed-section|610|section|Parent layout|
|sp-mostplayed-carousel|615|div|R|
|sp-grid-section|619|section|Parent layout|
|sp-grid-heading|621|h2|H2 or item title|
|sp-grid-count|622|span|Parent layout|
|sp-cards-grid|624|div|Parent layout|
|sp-np-eq|633|div|Parent layout|
|sp-np-art|639|img|Artwork|
|sp-np-title|644|h3|H2 or item title|
|sp-np-sub|645|p|Parent layout|
|sp-np-like|648|button|I|
|sp-rail-similar|656|div|R|
|sp-bar-art|668|img|Artwork|
|sp-bar-title|670|div|H2 or item title|
|sp-bar-sub|671|div|Transport or P|
|sp-bar-like|673|button|I|
|sp-bar-play|683|i|Transport or P|
|sp-bar-cur|689|span|Transport or P|
|sp-bar-range|690|input|F|
|sp-bar-dur|691|span|Transport or P|
|sp-mute-icon|697|button|I|
|sp-vol-slider|698|input|F|
|sp-mini-art|710|img|Artwork|
|sp-mini-title|712|div|H2 or item title|
|sp-mini-sub|713|div|Parent layout|
|sp-mini-like|717|button|I|
|sp-mini-play|721|i|Parent layout|
|sp-mini-prog|725|div|Transport or P|
|mobile-player-sheet|752|div|Editor / Sheet|
|radio-scroll-strip|753|div|R|
|radio-scroll-title|753|strong|H2 or item title|
|radio-scroll-sub|753|small|Parent layout|
|sheet-scroll-play|753|span|Parent layout|
|sheet-context|760|strong|Parent layout|
|sheet-art|768|img|Artwork|
|sheet-art-name|769|strong|Parent layout|
|sheet-art-frequency|769|span|Parent layout|
|sheet-title|774|h2|H2 or item title|
|sheet-sub|775|p|Parent layout|
|sheet-like|777|button|I|
|sheet-range|785|input|F|
|sheet-cur|787|span|Parent layout|
|sheet-dur|788|span|Parent layout|
|sheet-mini|793|button|B / S if selection|
|sheet-play|796|span|Parent layout|
|sheet-surprise|803|button|B / S if selection|
|sheet-queue|806|button|B / S if selection|
|radio-programme-title|814|h3|H2 or item title|
|radio-programme-status|815|p|Transport or P|
|radio-programme-items|816|div|L collection|
|sheet-about-title|818|strong|H2 or item title|
|sheet-about-meta|818|p|Parent layout|
|sheet-about-broadcast|818|p|Parent layout|
|sheet-up-next|819|div|Parent layout|
|sheet-similar-block|820|section|Parent layout|
|sheet-similar-title|820|h3|H2 or item title|
|sheet-similar-list|820|div|L collection|
|sheet-similar-row|820|div|Parent layout|
|bg-rad|989|radialGradient|Parent layout|
|shadow|993|filter|Parent layout|
|emblem|1012|g|Parent layout|
|typography|1017|g|Parent layout|

## Appendix C · Network parity ledger

Static matches of direct api method calls in the candidate graph. First-argument anchors are source expressions or their leading identifier. A variable, concatenated string or template is not a literal request URL. Resolve the entire expression at the listed line. Preserve generic response type, request body and parameters from that exact call. This index is a comparison instrument. It does not authorize requests. It omits indirect clients, unrecognized dynamic expressions and excluded handlers. Trace those at the existing adapter boundary in Phase 1. Server ownership and validation remain unchanged.

|Module|Line|Method|First argument anchor|
|---|---:|---|---|
|appearance/preferences.ts|88|PATCH|`URL`|
|appearance/preferences.ts|121|PATCH|`URL`|
|appearance/preferences.ts|133|PATCH|`URL`|
|appearance/preferences.ts|240|GET|`URL`|
|appearance/preferences.ts|301|GET|`URL`|
|components/admin/AccessEditor.tsx|15|GET|`${BASE}/${encodeURIComponent(userId)}/features`|
|components/admin/AccessEditor.tsx|20|PUT|`${BASE}/${encodeURIComponent(userId)}/features`|
|components/admin/AccessEditor.tsx|47|GET|`path`|
|components/admin/AccessEditor.tsx|55|PUT|`path`|
|components/admin/AccessEditor.tsx|108|GET|`path`|
|components/admin/AccessEditor.tsx|120|PUT|`path`|
|components/admin/AccessEditor.tsx|121|POST|`${path}/off-today`|
|components/admin/AccessEditor.tsx|122|POST|`${path}/resume-today`|
|components/admin/AccessEditor.tsx|123|DELETE|`path`|
|components/admin/AccessEditor.tsx|180|PUT|`${BASE}/${encodeURIComponent(userId)}/configuration-access`|
|components/admin/AccessEditor.tsx|216|GET|`${BASE}/${encodeURIComponent(userId)}/configuration-access`|
|components/admin/AccessRequests.tsx|7|PATCH|`/api/v1/admin/access-requests/${encodeURIComponent(id)}`|
|components/admin/CentralConnections.tsx|16|GET|`BASE`|
|components/admin/CentralConnections.tsx|17|GET|`BASE`|
|components/admin/CentralConnections.tsx|20|POST|`BASE`|
|components/admin/CentralConnections.tsx|28|PUT|`BASE`|
|components/admin/CentralConnections.tsx|31|POST|`BASE`|
|components/admin/CentralConnections.tsx|32|PATCH|`BASE`|
|components/admin/CentralConnections.tsx|36|DELETE|`BASE`|
|components/admin/CentralConnections.tsx|73|GET|`BASE`|
|components/admin/CentralConnections.tsx|89|POST|`BASE`|
|components/admin/CentralConnections.tsx|96|POST|`BASE`|
|components/admin/CentralIntegrations.tsx|26|GET|`/api/v1/kite/telegram/system`|
|components/admin/CentralIntegrations.tsx|40|PATCH|`url`|
|components/admin/CentralIntegrations.tsx|42|PATCH|`url`|
|components/admin/CentralIntegrations.tsx|43|POST|`url`|
|components/admin/CentralIntegrations.tsx|63|GET|`path`|
|components/admin/CentralIntegrations.tsx|65|POST|`/api/v1/kite/telegram/control/check`|
|components/admin/CentralIntegrations.tsx|66|POST|`/api/v1/kite/telegram/system/test`|
|components/admin/CentralIntegrations.tsx|67|PUT|`path`|
|components/admin/CentralIntegrations.tsx|107|POST|`targetsPath`|
|components/admin/CentralIntegrations.tsx|121|GET|`path`|
|components/admin/CentralIntegrations.tsx|123|POST|`path`|
|components/admin/CentralIntegrations.tsx|125|DELETE|`path`|
|components/admin/CentralIntegrations.tsx|190|PATCH|`url`|
|components/admin/CentralIntegrations.tsx|191|POST|`url`|
|components/admin/CentralIntegrations.tsx|192|DELETE|`url`|
|components/admin/GitHubConnections.tsx|17|GET|`/api/v1/auth/users/${encodeURIComponent(userId)}/configuration-access`|
|components/admin/reactivateSterlingAccount.ts|17|PUT|`/api/v1/auth/users/${encodeURIComponent(account.id)}`|
|components/admin/ReleaseAccessSummary.tsx|9|GET|`/api/v1/auth/users/${encodeURIComponent(userId)}/configuration-access`|
|components/admin/TelegramAccessHub.tsx|28|GET|`ROOT`|
|components/admin/TelegramAccessHub.tsx|30|PUT|`ROOT`|
|components/admin/TelegramAccessHub.tsx|33|POST|`ROOT`|
|components/admin/TelegramAccessHub.tsx|87|GET|`ROOT`|
|components/admin/TelegramAccessHub.tsx|88|GET|`ROOT`|
|components/admin/TelegramAccessHub.tsx|98|PUT|`actionUrl`|
|components/admin/TelegramAccessHub.tsx|102|POST|`actionUrl`|
|components/admin/TelegramAccessHub.tsx|104|POST|`actionUrl`|
|components/admin/TelegramAccessHub.tsx|108|POST|`/api/v1/admin/users/`|
|components/admin/TelegramAccessHub.tsx|186|GET|`ROOT`|
|components/auth/BrokerLoginEntry.tsx|18|GET|`/api/v1/auth/me`|
|components/auth/BrokerLoginEntry.tsx|22|GET|`/api/v1/kite/accounts`|
|components/auth/LoginGate.tsx|200|GET|`/api/v1/auth/me`|
|components/auth/LoginGate.tsx|301|GET|`/api/v1/auth/me`|
|components/backtest/ExecutionAttributionDashboard.tsx|133|GET|`${BASE}/broker-reconciliation?account_id=${encodeURIComponent(account)}`|
|components/backtest/ExecutionAttributionDashboard.tsx|170|GET|`${BASE}/attribution/accounts`|
|components/backtest/ExecutionAttributionDashboard.tsx|178|GET|`${BASE}/attribution?${params}`|
|components/backtest/ExecutionAttributionDashboard.tsx|180|GET|`${BASE}/inventory-reconciliation?account_id=${encodeURIComponent(active!.account)}`|
|components/EmaTrendSettings.tsx|40|GET|`/api/v1/ema-trend/export`|
|components/kite/board/ApexAdaptivePreview.tsx|30|GET|`/api/v1/apex/signals/adaptive-history?session_date=`|
|components/kite/board/ApexBoard.tsx|75|GET|`base`|
|components/kite/board/ApexBoard.tsx|76|POST|`base`|
|components/kite/board/ApexBoard.tsx|93|GET|`base`|
|components/kite/board/ApexBoard.tsx|164|GET|`base`|
|components/kite/board/ApexBoard.tsx|168|GET|`base`|
|components/kite/board/ApexBoard.tsx|181|GET|`base`|
|components/kite/board/ApexBoard.tsx|183|GET|`base`|
|components/kite/board/ApexPaperResearch.tsx|23|GET|`base`|
|components/kite/board/ApexPaperResearch.tsx|25|GET|`base`|
|components/kite/board/ApexPaperResearch.tsx|28|POST|`base`|
|components/kite/board/GtiApproxBoard.tsx|37|GET|`/api/v1/gti-approx/signals?`|
|components/kite/board/GtiApproxBoard.tsx|40|POST|`/api/v1/gti-approx/catalog?`|
|components/kite/board/GtiApproxBoard.tsx|49|GET|`/api/v1/gti-approx/option-research?`|
|components/kite/board/PriceRulesBoard.tsx|14|GET|`/api/v1/price-rules`|
|components/kite/board/StepUpDynamicMinuteHistory.tsx|14|GET|`path`|
|components/kite/board/StepUpDynamicMinuteHistory.tsx|21|POST|`path`|
|components/kite/board/StepUpObservedHistory.tsx|24|GET|`/api/v1/stepup/next-observed-history?`|
|components/kite/board/StepUpObservedHistory.tsx|83|GET|`/api/v1/stepup/next-observed-history-range?`|
|components/kite/board/StepUpObservedHistory.tsx|95|GET|`/api/v1/stepup/signals?`|
|components/kite/board/StepUpObservedHistory.tsx|222|GET|`/api/v1/stepup/signals?`|
|components/kite/board/StepUpObservedHistory.tsx|228|GET|`/api/v1/stepup/signals?`|
|components/kite/board/StepUpQualifiedPane.tsx|30|GET|`/api/v1/stepup/dynamic-scan?`|
|components/kite/board/StepUpQualifiedPane.tsx|114|GET|`/api/v1/stepup/next-runtime-status?`|
|components/kite/board/StepUpUnifiedHistory.tsx|22|GET|`/api/v1/stepup/unified-history?`|
|components/kite/board/StepUpUniversePane.tsx|50|GET|`/api/v1/stepup/universe?`|
|components/kite/board/StepUpUniversePane.tsx|54|GET|`/api/v1/stepup/dynamic-scan?`|
|components/kite/board/StepUpUniversePane.tsx|71|PUT|`/api/v1/stepup/universe?`|
|components/kite/board/StepUpUniversePane.tsx|115|POST|`/api/v1/stepup/classification-url?`|
|components/kite/board/TodaySignalPriority.tsx|95|GET|`/api/v1/ema-trend/snapshot?modes=swing&limit=200&day=${encodeURIComponent(day)}`|
|components/kite/config/EmaTrendReadiness.tsx|30|POST|`/api/v1/ema-trend/readiness/check`|
|components/kite/ConnectPane.tsx|485|PUT|`/api/v1/kite/login-preference`|
|components/kite/ConnectPane.tsx|533|DELETE|`credUrl`|
|components/kite/DelegatedTelegramPanel.tsx|18|PUT|`${BASE}/${encodeURIComponent(target.id)}`|
|components/kite/DelegatedTelegramPanel.tsx|20|POST|`${BASE}/${encodeURIComponent(target.id)}/test`|
|components/kite/DelegatedTelegramPanel.tsx|37|GET|`BASE`|
|components/kite/DeliveryFlowView.tsx|100|GET|`/api/v1/ops/github-connection`|
|components/kite/DeliveryFlowView.tsx|112|PUT|`/api/v1/ops/github-connection/config`|
|components/kite/DeliveryFlowView.tsx|119|DELETE|`/api/v1/ops/github-connection`|
|components/kite/DeliveryFlowView.tsx|162|GET|`/api/v1/ops/delivery-view`|
|components/kite/DeploymentConsole.tsx|25|GET|`/api/v1/ops/delivery-view`|
|components/kite/EgressAddressRow.tsx|87|GET|`EGRESS_PATH`|
|components/kite/EgressAddressRow.tsx|91|GET|`CONTINUITY_PATH`|
|components/kite/EngineTerminal.tsx|238|GET|`/api/v1/auth/me`|
|components/kite/FeedTestSettings.tsx|7|GET|`/api/v1/auth/feed-test/status`|
|components/kite/FeedTestSettings.tsx|9|GET|`/api/v1/auth/feed-test/search?provider=`|
|components/kite/FeedTestSettings.tsx|9|POST|`/api/v1/auth/feed-test/probe`|
|components/kite/FeedTestSettings.tsx|10|POST|`/api/v1/auth/feed-test/confirm`|
|components/kite/GitHubMergePanel.tsx|17|GET|`/api/v1/ops/github-merge/`|
|components/kite/GitHubMergePanel.tsx|24|POST|`/api/v1/ops/github-merge/`|
|components/kite/InstrumentPane.tsx|453|POST|`/api/v1/kite/chart-state/${GLOBAL_CHART_KEY}`|
|components/kite/InstrumentPane.tsx|611|GET|`/api/v1/kite/chart-state/${GLOBAL_CHART_KEY}`|
|components/kite/KiteAssistedLogin.tsx|64|GET|`${BASE}/${encodeURIComponent(attempt.id)}`|
|components/kite/KiteAssistedLogin.tsx|129|PUT|`/api/v1/kite/login-preference`|
|components/kite/KiteAssistedLogin.tsx|147|POST|`BASE`|
|components/kite/KiteAssistedLogin.tsx|152|GET|`${BASE}/active`|
|components/kite/KiteAssistedLogin.tsx|186|DELETE|`${BASE}/${encodeURIComponent(id)}`|
|components/kite/KiteAssistedLogin.tsx|192|GET|`${BASE}/${encodeURIComponent(id)}`|
|components/kite/KiteAssistedLogin.tsx|223|POST|`${BASE}/${encodeURIComponent(attempt.id)}/totp`|
|components/kite/KiteAssistedLogin.tsx|232|DELETE|`${BASE}/${encodeURIComponent(attemptId)}`|
|components/kite/KiteAssistedLogin.tsx|236|GET|`${BASE}/${encodeURIComponent(attemptId)}`|
|components/kite/KiteRejectedCredentialsEditor.tsx|55|PUT|`/api/v1/kite/accounts/${encodeURIComponent(accountId)}/login-credentials`|
|components/kite/LiveOperationsPanel.tsx|36|GET|`/api/v1/ops/runtime-identity?frontend_sha=`|
|components/kite/MyTelegramCard.tsx|32|GET|`/api/v1/telegram-user/me`|
|components/kite/MyTelegramCard.tsx|34|POST|`/api/v1/telegram-user/enrollment`|
|components/kite/MyTelegramCard.tsx|36|POST|`/api/v1/telegram-user/enrollment/quick`|
|components/kite/NotificationChannelsSettings.tsx|96|GET|`PATH`|
|components/kite/NotificationChannelsSettings.tsx|120|PUT|`${PATH}/${encodeURIComponent(channel.id)}`|
|components/kite/NotificationChannelsSettings.tsx|130|DELETE|`${PATH}/${encodeURIComponent(channel.id)}`|
|components/kite/NotificationChannelsSettings.tsx|134|POST|`PATH`|
|components/kite/PriceRulesPanel.tsx|22|GET|`BASE`|
|components/kite/PriceRulesPanel.tsx|81|POST|`${BASE}/plans`|
|components/kite/PriceRulesPanel.tsx|83|PUT|`${BASE}/plans/${encodeURIComponent(id)}`|
|components/kite/PriceRulesPanel.tsx|86|POST|`${BASE}/plans/${encodeURIComponent(rule.id)}/command`|
|components/kite/PriceRulesPanel.tsx|88|POST|`${BASE}/positions/${encodeURIComponent(id)}/exit`|
|components/kite/ProductionSettingsPanel.tsx|103|GET|`PATH`|
|components/kite/ProductionSettingsPanel.tsx|110|PUT|`PATH`|
|components/kite/ProductionSettingsPanel.tsx|114|POST|`/api/v1/ops/live-posture/egress/accept`|
|components/kite/ProductionSettingsPanel.tsx|118|POST|`/api/v1/ops/live-posture/binding/verify`|
|components/kite/ProfileMenu.tsx|34|GET|`/api/v1/auth/profile`|
|components/kite/ProfileMenu.tsx|214|PATCH|`/api/v1/auth/profile`|
|components/kite/ProfileMenu.tsx|231|POST|`/api/v1/auth/profile/security`|
|components/kite/ProfileMenu.tsx|588|POST|`/api/v1/auth/profile/revoke-sessions`|
|components/kite/PullRequestReportPane.tsx|106|GET|`/api/v1/ops/pull-request-report`|
|components/kite/PushSettings.tsx|7|DELETE|`/api/v1/auth/push/devices/`|
|components/kite/PushSettings.tsx|8|GET|`/api/v1/auth/push`|
|components/kite/PushSettings.tsx|10|PUT|`/api/v1/auth/push/config`|
|components/kite/PushSettings.tsx|22|POST|`/api/v1/auth/push/subscribe`|
|components/kite/PushSettings.tsx|22|PUT|`/api/v1/auth/push/config`|
|components/kite/PushSettings.tsx|23|POST|`/api/v1/auth/push/test`|
|components/kite/PushSettings.tsx|25|DELETE|`/api/v1/auth/push/devices/`|
|components/kite/ReleaseControlPanel.tsx|54|GET|`/api/v1/deployment/control/status`|
|components/kite/ReleaseControlPanel.tsx|68|POST|`/api/v1/deployment/control/refresh`|
|components/kite/ReleaseControlSection.tsx|50|GET|`/api/v1/ops/delivery-view`|
|components/kite/ReleaseControlSection.tsx|55|GET|`/api/v1/ops/release-control`|
|components/kite/ReleasesWorkspace.tsx|26|GET|`/api/v1/ops/github-connection`|
|components/kite/ReleaseTrackerPane.tsx|75|GET|`/api/v1/ops/release-tracker/index`|
|components/kite/ReleaseTrackerPane.tsx|78|GET|`/api/v1/ops/delivery-view`|
|components/kite/ReleaseTrackerPane.tsx|81|GET|`/api/v1/deployment/control/status`|
|components/kite/ReleaseTrackerPane.tsx|101|GET|`/api/v1/ops/release-control?`|
|components/kite/SharedRiskSettings.tsx|23|GET|`PATH`|
|components/kite/SharedRiskSettings.tsx|26|PUT|`PATH`|
|components/kite/SterlingUsersPanel.tsx|52|GET|`${BASE}/${encodeURIComponent(user.id)}/mfa/audit`|
|components/kite/SterlingUsersPanel.tsx|204|GET|`BASE`|
|components/kite/SterlingUsersPanel.tsx|216|PUT|`${BASE}/${encodeURIComponent(id)}`|
|components/kite/SterlingUsersPanel.tsx|217|POST|`BASE`|
|components/kite/SterlingUsersPanel.tsx|244|PUT|`${BASE}/${encodeURIComponent(user.id)}`|
|components/kite/SterlingUsersPanel.tsx|271|POST|`${BASE}/${encodeURIComponent(id)}/mfa/reset`|
|components/kite/TodoPane.tsx|65|POST|`/api/v1/todo`|
|components/kite/TodoPane.tsx|70|PATCH|`/api/v1/todo/${encodeURIComponent(id)}`|
|components/kite/TodoPane.tsx|340|GET|`/api/v1/todo/history?limit=100${pageParam ? `|
|components/media/mediaHealthBridge.ts|40|POST|`path`|
|components/media/mediaHealthBridge.ts|45|POST|`path`|
|components/media/mediaHealthBridge.ts|46|POST|`path`|
|components/media/mediaHealthBridge.ts|77|GET|`/api/v1/media/tv/epg?channel_id=`|
|components/media/mediaHealthBridge.ts|103|GET|`path`|
|components/media/mediaHealthBridge.ts|103|POST|`path`|
|components/WorkspaceAccessRequest.tsx|8|POST|`/api/v1/settings/access-requests`|
|features/brokers/BrokerAccessPanel.tsx|9|GET|`/api/v1/brokers/access/users`|
|features/brokers/BrokerAccessPanel.tsx|11|PUT|`/api/v1/brokers/access/`|
|features/options-intelligence/PcrAnalysisWorkspace.tsx|21|GET|`/api/v1/kite/research-futures?`|
|features/options-intelligence/PcrArchiveExport.tsx|19|GET|`base`|
|features/options-intelligence/PcrArchiveExport.tsx|24|GET|`base`|
|features/options-intelligence/PcrAutomaticScan.tsx|89|POST|`base`|
|features/options-intelligence/PcrAutomaticScan.tsx|90|POST|`base`|
|features/options-intelligence/PcrAutomaticScan.tsx|94|POST|`base`|
|features/options-intelligence/PcrAutomaticScan.tsx|99|POST|`base`|
|features/options-intelligence/PcrBatch.tsx|86|POST|`endpoint`|
|features/options-intelligence/PcrDurableRecorder.tsx|35|POST|`base`|
|features/options-intelligence/PcrDurableRecorder.tsx|39|POST|`base`|
|features/options-intelligence/PcrDurableStream.tsx|30|POST|`/api/v1/kite/research-workspace/pcr/durable-stream-cycle`|
|features/options-intelligence/PcrDurableStream.tsx|69|POST|`jobBase`|
|features/options-intelligence/PcrDurableStream.tsx|70|POST|`jobBase`|
|features/options-intelligence/PcrFrozenStudy.tsx|224|POST|`base`|
|features/options-intelligence/PcrFrozenStudy.tsx|225|GET|`base`|
|features/options-intelligence/PcrFrozenStudy.tsx|226|POST|`base`|
|features/options-intelligence/PcrLifecycle.tsx|117|POST|`/api/v1/kite/research-workspace/pcr/continuation-lifecycle`|
|features/options-intelligence/PcrOperationalReadiness.tsx|26|GET|`/api/v1/kite/research-workspace/pcr/operational-readiness?`|
|features/options-intelligence/PcrReplay.tsx|53|GET|`base`|
|features/options-intelligence/PcrReplay.tsx|66|POST|`base`|
|features/options-intelligence/PcrReplay.tsx|72|POST|`base`|
|features/options-intelligence/PcrReplay.tsx|83|POST|`base`|
|features/options-intelligence/PcrSavedOpportunities.tsx|242|GET|`base`|
|features/options-intelligence/PcrScalpProgress.tsx|20|GET|`/api/v1/kite/research-workspace/pcr/scalp-capture-progress?`|
|features/options-intelligence/PcrSignalWorkspace.tsx|43|GET|`base`|
|features/options-intelligence/PcrSignalWorkspace.tsx|78|POST|`base`|
|features/options-intelligence/PcrSignalWorkspace.tsx|80|POST|`base`|
|features/options-intelligence/PcrSignalWorkspace.tsx|80|POST|`base`|
|features/options-intelligence/PcrStrikeComparison.tsx|100|GET|`base`|
|features/options-intelligence/PcrStrikeComparison.tsx|114|POST|`base`|
|hooks/useAlertCentre.ts|118|GET|`${PATH}?limit=50`|
|hooks/useCandles.ts|27|GET|`/api/v1/candles/${encodeURIComponent(underlying)}?tf=${tf}&limit=${limit}`|
|hooks/useConfigurationCapabilities.ts|24|GET|`/api/v1/settings/capabilities`|
|hooks/useDailyLossLimit.ts|41|GET|`PATH`|
|hooks/useDailyLossLimit.ts|52|PUT|`PATH`|
|hooks/useDailyLossLimit.ts|76|DELETE|`PATH`|
|hooks/useDataLake.ts|181|GET|`${D}/summary?interval=${interval}`|
|hooks/useDataLake.ts|217|GET|`${D}/symbols?${params}`|
|hooks/useDataLake.ts|228|GET|`${D}/bars?${params}`|
|hooks/useDataLake.ts|235|GET|`${D}/tiers?interval=${planInterval}&frm=${frm}&to=${to}&rate=${rate}`|
|hooks/useDataLake.ts|247|GET|`${D}/browse${qs ? `|
|hooks/useDataLake.ts|254|POST|`${D}/root`|
|hooks/useDataLake.ts|263|POST|`${D}/root/activate`|
|hooks/useDataLake.ts|272|DELETE|`${D}/root/${lakeId}`|
|hooks/useEmaTrend.ts|18|GET|`${EMA_TREND_BASE}/config`|
|hooks/useEmaTrend.ts|28|GET|`${EMA_TREND_BASE}/snapshot${todayFirstDay ? `|
|hooks/useEmaTrend.ts|31|GET|`${EMA_TREND_BASE}/snapshot?modes=${selected}&limit=${Math.min(1000, Math.max(1, rowLimit))}${todayFirstDay ? `|
|hooks/useEmaTrend.ts|40|GET|`${EMA_TREND_BASE}/live-readiness`|
|hooks/useEmaTrend.ts|49|PATCH|`${EMA_TREND_BASE}/config`|
|hooks/useEmaTrend.ts|57|POST|`${EMA_TREND_BASE}/scan`|
|hooks/useEmaTrend.ts|65|POST|`${EMA_TREND_BASE}/scans/${encodeURIComponent(job.id)}/cancel`|
|hooks/useEmaTrend.ts|67|GET|`${EMA_TREND_BASE}/scans/${encodeURIComponent(job.id)}`|
|hooks/useEmaTrend.ts|74|GET|`${EMA_TREND_BASE}/scans/${encodeURIComponent(jobId!)}`|
|hooks/useEmaTrend.ts|79|POST|`${EMA_TREND_BASE}/scans/${encodeURIComponent(id)}/cancel`|
|hooks/useEmaTrend.ts|87|POST|`${EMA_TREND_BASE}/plans`|
|hooks/useEmaTrend.ts|121|POST|`${EMA_TREND_BASE}/operations/${operation}`|
|hooks/useEmaTrend.ts|131|GET|`${EMA_TREND_BASE}/chart?${params}`|
|hooks/useEmaTrend.ts|138|POST|`${EMA_TREND_BASE}/replay`|
|hooks/useEmaTrend.ts|145|POST|`${EMA_TREND_BASE}/runs/${encodeURIComponent(id)}/cancel`|
|hooks/useEmaTrend.ts|156|POST|`${EMA_TREND_BASE}/runs/${encodeURIComponent(id)}/retry`|
|hooks/useEmaTrend.ts|166|GET|`${EMA_TREND_BASE}/runs`|
|hooks/useEmaTrend.ts|171|GET|`${EMA_TREND_BASE}/runs/${encodeURIComponent(id!)}`|
|hooks/useEmaTrend.ts|178|GET|`${EMA_TREND_BASE}/campaigns/${encodeURIComponent(id!)}`|
|hooks/useEmaTrend.ts|188|GET|`${EMA_TREND_BASE}/instruments?query=${encodeURIComponent(query)}&mode=${mode}`|
|hooks/useGammaMove.ts|349|GET|`BASE`|
|hooks/useGammaMove.ts|367|GET|`day`|
|hooks/useGammaMove.ts|383|GET|`${BASE}/history?days=${encodeURIComponent(days)}&limit=${encodeURIComponent(limit)}`|
|hooks/useGammaMove.ts|396|PUT|`BASE`|
|hooks/useGammaMove.ts|417|POST|`${BASE}/history/replay`|
|hooks/useGammaMove.ts|446|POST|`${BASE}/history/replay`|
|hooks/useKite.ts|49|GET|`${K}/accounts`|
|hooks/useKite.ts|58|POST|`${K}/accounts`|
|hooks/useKite.ts|72|PUT|`${K}/accounts/${id}`|
|hooks/useKite.ts|89|DELETE|`${K}/accounts/${id}?force=true`|
|hooks/useKite.ts|111|POST|`${K}/accounts/${id}/activate`|
|hooks/useKite.ts|137|POST|`${K}/accounts/${id}/test`|
|hooks/useKite.ts|145|GET|`${K}/status`|
|hooks/useKite.ts|167|GET|`${K}/login-url`|
|hooks/useKite.ts|176|POST|`${K}/session`|
|hooks/useKite.ts|207|POST|`${K}/session/refresh`|
|hooks/useKite.ts|340|GET|`${K}/accounts`|
|hooks/useKite.ts|425|GET|`${K}/login-url${accountId ? `|
|hooks/useKite.ts|533|POST|`${K}/logout`|
|hooks/useKite.ts|534|POST|`${K}/logout`|
|hooks/useKite.ts|550|GET|`${K}/margins`|
|hooks/useKite.ts|559|GET|`${K}/holdings`|
|hooks/useKite.ts|568|GET|`${K}/positions`|
|hooks/useKite.ts|578|GET|`${K}/auctions`|
|hooks/useKite.ts|587|GET|`${K}/corporate-actions`|
|hooks/useKite.ts|596|GET|`${K}/ipos`|
|hooks/useKite.ts|606|POST|`${K}/holdings/authorise`|
|hooks/useKite.ts|614|GET|`${K}/orders`|
|hooks/useKite.ts|623|POST|`${K}/orders`|
|hooks/useKite.ts|661|PUT|`${K}/orders/${id}`|
|hooks/useKite.ts|669|DELETE|`${K}/orders/${id}?variety=${variety}`|
|hooks/useKite.ts|683|GET|`${K}/trades`|
|hooks/useKite.ts|692|GET|`${K}/orders/${orderId}/history`|
|hooks/useKite.ts|701|GET|`${K}/orders/${orderId}/trades`|
|hooks/useKite.ts|711|GET|`${K}/profile`|
|hooks/useKite.ts|719|GET|`${K}/mf/holdings`|
|hooks/useKite.ts|722|GET|`${K}/mf/orders`|
|hooks/useKite.ts|725|GET|`${K}/mf/sips`|
|hooks/useKite.ts|731|POST|`${K}/mf/orders`|
|hooks/useKite.ts|739|DELETE|`${K}/mf/orders/${orderId}`|
|hooks/useKite.ts|747|GET|`${K}/mf/orders/${orderId}`|
|hooks/useKite.ts|757|GET|`${K}/mf/instruments?query=${encodeURIComponent(query)}&limit=25`|
|hooks/useKite.ts|766|POST|`${K}/mf/sips`|
|hooks/useKite.ts|774|PUT|`${K}/mf/sips/${id}`|
|hooks/useKite.ts|782|DELETE|`${K}/mf/sips/${sipId}`|
|hooks/useKite.ts|791|PUT|`${K}/positions/convert`|
|hooks/useKite.ts|799|POST|`${K}/margins/orders`|
|hooks/useKite.ts|805|POST|`${K}/margins/basket${body.consider_positions ? `|
|hooks/useKite.ts|811|POST|`${K}/charges/orders`|
|hooks/useKite.ts|819|GET|`${K}/gtt`|
|hooks/useKite.ts|828|POST|`${K}/gtt`|
|hooks/useKite.ts|836|DELETE|`${K}/gtt/${id}`|
|hooks/useKite.ts|844|GET|`${K}/gtt/${triggerId}`|
|hooks/useKite.ts|853|PUT|`${K}/gtt/${id}`|
|hooks/useKite.ts|864|GET|`${K}/instruments?query=${encodeURIComponent(query)}&limit=50`|
|hooks/useKite.ts|876|GET|`${K}/instruments/lots?symbols=${encodeURIComponent(key)}`|
|hooks/useKite.ts|888|GET|`${K}/instruments/expiries?symbols=${encodeURIComponent(key)}`|
|hooks/useKite.ts|988|GET|`${K}/quote?${iParams(syms)}`|
|hooks/useKite.ts|1000|GET|`${K}/ohlc?${iParams(syms)}`|
|hooks/useKite.ts|1009|GET|`K + /historical` with token, interval, from, to and conditional parameters at line 1009|
|hooks/useKite.ts|1026|GET|`${K}/watchlist/sync`|
|hooks/useKite.ts|1149|GET|`${K}/ltp?${iParams(syms)}`|
|hooks/useKite.ts|1162|GET|`${K}/ticker/status`|
|hooks/useKite.ts|1170|POST|`${K}/ticker/subscribe`|
|hooks/useKite.ts|1176|POST|`${K}/ticker/unsubscribe`|
|hooks/useKite.ts|1184|GET|`${K}/alerts`|
|hooks/useKite.ts|1193|POST|`${K}/alerts`|
|hooks/useKite.ts|1201|PUT|`${K}/alerts/${uuid}`|
|hooks/useKite.ts|1209|DELETE|`${K}/alerts`|
|hooks/useKite.ts|1217|GET|`${K}/alerts/${uuid}/history`|
|hooks/useKiteDiagnostics.ts|13|GET|`${KITE_DIAG}/summary`|
|hooks/useKiteDiagnostics.ts|29|POST|`url`|
|hooks/useKiteLiveTicks.ts|253|POST|`${K}/ticker/subscribe`|
|hooks/useKiteLiveTicks.ts|256|POST|`${K}/ticker/subscribe`|
|hooks/useKiteLiveTicks.ts|259|POST|`${K}/ticker/unsubscribe`|
|hooks/useKiteOptionChain.ts|48|GET|`/api/v1/kite/option-chain?underlying=${encodeURIComponent(underlying)}`|
|hooks/useKiteResearchOptionChain.ts|35|GET|`/api/v1/kite/research-option-chain?underlying=`|
|hooks/useKiteTelegram.ts|18|GET|`${K}/status`|
|hooks/useKiteTelegram.ts|25|POST|`${K}/control/check`|
|hooks/useKiteTelegram.ts|32|PUT|`${K}/preferences`|
|hooks/useKiteTelegram.ts|40|GET|`K`|
|hooks/useKiteTelegram.ts|48|POST|`K`|
|hooks/useKiteTelegram.ts|62|PUT|`${K}/${id}`|
|hooks/useKiteTelegram.ts|76|DELETE|`${K}/${id}`|
|hooks/useKiteTelegram.ts|90|POST|`${K}/${id}/test`|
|hooks/useLiveOperations.ts|24|GET|`LIVE_OPERATIONS_PATH`|
|hooks/useLiveOperations.ts|49|POST|`/api/v1/snapback/family/stop-new-trades?reason=${encodeURIComponent(reason)}`|
|hooks/useLiveOperations.ts|55|POST|`/api/v1/snapback/family/resume-new-trades?reason=${encodeURIComponent(reason)}`|
|hooks/useLiveStatus.ts|157|GET|`${OPS}/live-status`|
|hooks/useLiveStatus.ts|188|POST|`${OPS}/safe-mode/resume`|
|hooks/useNavigator.ts|54|GET|`${N}/config`|
|hooks/useNavigator.ts|62|PUT|`${N}/config`|
|hooks/useNavigator.ts|72|POST|`${N}/config/validate`|
|hooks/useNavigator.ts|79|POST|`${N}/config/reset`|
|hooks/useNavigator.ts|90|GET|`${N}/status`|
|hooks/useNavigator.ts|99|GET|`${N}/activity`|
|hooks/useNavigator.ts|108|POST|`${N}/scan`|
|hooks/useNavigator.ts|123|POST|`${N}/scan/cancel`|
|hooks/useNavigator.ts|137|GET|`${N}/snapshot/${encodeURIComponent(underlying as string)}`|
|hooks/useNavigator.ts|148|GET|`${N}/signals${qs}`|
|hooks/useNavigator.ts|156|GET|`${N}/series/${encodeURIComponent(underlying as string)}`|
|hooks/useNavigator.ts|168|GET|`${N}/chart/${encodeURIComponent(underlying as string)}`|
|hooks/useNavigator.ts|178|GET|`${N}/calibration`|
|hooks/useNavigator.ts|188|POST|`${N}/calibration/report`|
|hooks/useNavigator.ts|207|POST|`${N}/calibration/promote`|
|hooks/useNavigator.ts|223|POST|`${N}/calibration/demote`|
|hooks/usePriceRulesSwitch.ts|15|POST|`/api/v1/price-rules/enabled`|
|hooks/useProtectedMediaDocument.ts|14|POST|`/api/v1/media/${feature}/access`|
|hooks/useProtectedMediaDocument.ts|28|POST|`/api/v1/media/${feature}/access`|
|hooks/useReplayStream.ts|63|GET|`${API}/status${qs}`|
|hooks/useSim.ts|291|GET|`${SIM}/status`|
|hooks/useSim.ts|317|PUT|`${SIM}/strategy/${strategy}/mode`|
|hooks/useSim.ts|330|PUT|`${SIM}/capital`|
|hooks/useSim.ts|339|POST|`${SIM}/reset`|
|hooks/useSnapback.ts|369|GET|`BASE`|
|hooks/useSnapback.ts|393|GET|`${BASE}/snapshot${currentDayOnly ? `|
|hooks/useSnapback.ts|404|GET|`${BASE}/validation`|
|hooks/useSnapback.ts|419|GET|`${BASE}/history?sessions=${sessions}`|
|hooks/useSnapback.ts|431|PUT|`BASE`|
|hooks/useSnapback.ts|475|POST|`/api/v1/snapback/plans`|
|hooks/useSnapback.ts|484|GET|`/api/v1/snapback/plans/${encodeURIComponent(planId)}`|
|hooks/useSnapback.ts|491|POST|`/api/v1/snapback/plans/${encodeURIComponent(planId)}/arm`|
|hooks/useSnapback.ts|528|POST|`${BASE}/scan`|
|hooks/useSnapback.ts|539|POST|`${BASE}/scan/stop`|
|hooks/useStepUp.ts|169|GET|`/api/v1/stepup/signals${qs}`|
|hooks/useStepUp.ts|177|GET|`/api/v1/stepup/signals?${params.toString()}`|
|hooks/useStepUp.ts|205|GET|`/api/v1/stepup/signals?${qs}`|
|hooks/useStepUp.ts|234|GET|`/api/v1/stepup/paper-history?`|
|hooks/useSterlingKiteEngine.ts|15|POST|`${E}/backtest`|
|hooks/useSterlingKiteEngine.ts|32|GET|`${E}/signals${liveTodayOnly ? `|
|hooks/useSterlingKiteEngine.ts|52|GET|`${E}/stock-registry`|
|hooks/useSterlingKiteEngine.ts|61|GET|`${E}/config`|
|hooks/useSterlingKiteEngine.ts|77|GET|`${E}/expiry-calendar`|
|hooks/useSterlingKiteEngine.ts|87|POST|`${E}/config`|
|hooks/useSterlingKiteEngine.ts|105|PATCH|`${E}/config`|
|hooks/useSterlingKiteEngine.ts|113|POST|`${E}/config/reset`|
|hooks/useSterlingKiteEngine.ts|136|POST|`${E}/scan`|
|hooks/useSterlingKiteEngine.ts|189|POST|`${E}/scan/cancel`|
|hooks/useSterlingKiteEngine.ts|198|GET|`${E}/activity`|
|hooks/useSterlingKiteEngine.ts|219|GET|`${E}/server-logs?limit=400`|
|hooks/useSterlingKiteEngine.ts|231|GET|`${E}/setup/${token}?underlying=${encodeURIComponent(underlying)}`|
|hooks/useSterlingKiteEngine.ts|242|POST|`${E}/order`|
|hooks/useSterlingKiteEngine.ts|274|GET|`${E}/detail/${token}?timestamp_ms=${timestamp_ms &#124;&#124; 0}`|
|hooks/useSterlingKiteEngine.ts|287|GET|`${E}/open-positions`|
|hooks/useSterlingKiteEngine.ts|295|DELETE|`${E}/open-positions/${encodeURIComponent(symbol)}`|
|hooks/useSterlingKiteEngine.ts|304|GET|`${E}/readiness`|
|hooks/useSterlingKiteEngine.ts|315|POST|`${E}/config/production`|
|hooks/useSterlingKiteEngine.ts|324|POST|`${E}/emergency-square-off`|
|hooks/useSterlingKiteEngine.ts|335|POST|`${E}/emergency-halt`|
|hooks/useTrueData.ts|17|GET|`${TD}/settings`|
|hooks/useTrueData.ts|25|POST|`${TD}/settings`|
|hooks/useTrueData.ts|53|GET|`${TD}/credentials`|
|hooks/useTrueData.ts|61|POST|`${TD}/credentials`|
|hooks/useTrueData.ts|88|PUT|`${TD}/credentials/${id}`|
|hooks/useTrueData.ts|111|DELETE|`${TD}/credentials/${id}`|
|hooks/useTrueData.ts|134|GET|`${TD}/status`|
|hooks/useTrueData.ts|147|POST|`${TD}/diagnostics/run`|
|hooks/useTrueData.ts|167|GET|`${TD}/diagnostics/summary`|
|hooks/useUnifiedBacktest.ts|15|GET|`${ROOT}/strategies`|
|hooks/useUnifiedBacktest.ts|23|GET|`${ROOT}/presets`|
|hooks/useUnifiedBacktest.ts|31|POST|`${ROOT}/run`|
|lib/pcr/fetchPcr.ts|81|GET|`/api/v1/pcr/session`|
|pages/Administration.tsx|52|GET|`/api/v1/admin/directory`|
|pages/Administration.tsx|53|GET|`/api/v1/admin/access-requests`|
|pages/Administration.tsx|69|PATCH|`/api/v1/admin/directory/access`|
|pages/WorkspaceRouter.tsx|86|GET|`/api/v1/auth/me`|
|utils/startupPreparation.ts|11|GET|`/api/v1/auth/preferences`|
|utils/startupPreparation.ts|32|GET|`/api/v1/settings/capabilities`|
|utils/startupPreparation.ts|33|GET|`/api/v1/admin/directory`|
|utils/startupPreparation.ts|34|GET|`/api/v1/admin/access-requests`|

## Appendix D · Layer dispatch and return contracts

For the following owners, §4 supplies exact motion, backdrop, trap, keyboard and edge behavior. Widths are maxima. An editor on mobile uses the sheet rule. The return target is the trigger by default. Where the row no longer exists, focus its list heading and announce the new count.

|Owner|Trigger and layer|Content order and close result|
|---|---|---|
|FolderPicker|Offline Data → choose folder, Editor 560|Breadcrumb, parent action, child L, selected path, Cancel / Select. Confirm only a permitted path.|
|ConfirmDialog|Existing confirmation request, Decision 420|Subject, impact, negative then positive action. Resolve once, including Back.|
|CreateAlertModal / EditAlertModal|Instrument alert action or alert row edit, Editor 560|Instrument summary, condition and threshold, existing delivery choices, validation, submit. Return to source alert list.|
|CreateGttModal / GttOptionsModal|Existing GTT action, Editor 560|Instrument, type, enabled legs, triggers and review. Cancel child returns to existing parent values.|
|CustomizeLayoutModal|Layout control, Editor 560|Current region list, visibility, order, reset and save. Scope changes to edition.|
|InfoTooltip|Info focus or hover, Hint 280|Existing helper text. No focus trap. Touch opens dismissible help when needed.|
|KiteCommandPalette / StellarCommandPalette|Existing search or shortcut, Palette 640|Query, permitted results, active option. Clear transient query on explicit close. Only one palette mounted.|
|KiteExpandableSheet / MobileSheetPanel|Owning view’s existing expand action, Sheet|Handle, title, current body and supplied actions. Preserve original expansion levels and back ownership.|
|KiteLoginModal / assisted code handoff|Broker Connect, Editor 560|Account, login steps, code or existing fallback, status. Mask credentials and avoid exposing auth payloads on failure.|
|KitePortfolioAnalyticsModal|Portfolio analytics, Editor 880|Scope, metrics, charts, table, close. No artificial submission footer.|
|KiteSettingsPopover|Pane settings I, Menu 248|Existing grouped options and authorized links. Open settings only after closing popover.|
|ModifyOrderModal|Editable order action, Editor 560|Identity, current unfilled amount, editable fields and review. Revalidate after a fill. Do not allow stale overwrite.|
|OrderWindow / StellarTradeDialog|Explicit permitted order action, transactional Inspector 440|Use A07. Without a confirmed result retain existing reconciliation flow and block repeated submission.|
|WorkspaceInformationWindow|Information I, Inspector 400|Today or eligible strategy section, guide, source time, Close. Restore pane and scroll.|
|EmaTrendInstrumentPicker / OptionContractsPicker|Choose instrument or contract, Editor 560|Current selection, search and filters, scroll results, confirm when existing flow requires. Preserve exchange, expiry and contract ID.|
|ReplaySummaryModal|Open replay results, Editor 760|Session, metrics, signal and trade summary, Close. Keep playback clock under replay owner.|
|ReplayPopover|Transport option, Menu 248|Source options, selected check, return to transport. No auto-seek on open.|
|SimDialog|Book/mode control, Decision 420|Current and proposed book, consequence, Cancel and existing explicit switch. Preserve denial explanation.|
|ProfilePhotoCropper|Profile image edit, Editor 560|Selected image, square viewport, zoom, Cancel / Save. Revoke temporary object URL on disposal.|
|NotificationCentre|Bell, Inspector 400|Unread controls, grouped events, time and destination. Read state follows original action.|
|SimpleSettingsDrawer / MobileExperienceMenu|Settings or mobile More, Inspector 400|Named section header, permitted settings and navigation, Back. Keep subpage stack.|
|StartupCurtain / authentication overlay|Pending or blocked access, Blocker|Show progress or action, never the previous tenant’s underlying dashboard.|
|SDL Overlay|Caller’s declared purpose|Choose Decision for confirmation, Editor for form, Menu for anchored choices, Inspector for nonmutating details. No second nested mask for the same layer.|

### Review record

This revision defines the proposed Studio appearance and engineering boundaries. It is not an implementation report. Open evidence items are the per-account enabled strategy set, state-dependent surfaces behind permission gates, child views produced at runtime, exact live response fixtures and owner-approved visual baselines. Preserve these as blockers to a 100% coverage claim. A positive review authorizes only the next agreed implementation stage.
