# Sterling Design Language (SDL) v1

Status: **historical proposal (4 November 2026).** Several elements have since been implemented. Current flow audit and implementation evidence: [Design-system flow audit](../qa/2026-11-05/DESIGN_SYSTEM_FLOW_AUDIT.md). The inventory below describes the original audit, not the current catalog or release state.
Evidence: live audit of the signed-in app (desktop 1440×900, phone 375×812)
plus a code inventory of `frontend/src` and the TV/Radio players, 4 Nov 2026.

---

## Part 1 — Critique

### The one-line verdict
Sterling has strong features and no shared visual grammar. Every surface was
designed on its own day, so the app reads as a collage: different sizes,
corners, weights, colours and ways of opening things, often on the same strip
of screen.

### What the numbers say

| Dimension | What exists today | A coherent product has |
|---|---|---|
| Theme systems | 6 running in parallel (`data-theme`, 111 appearance presets, Europe/Magic stylesheets, inline `:root` overrides, workspace/guideline/Icons8 attributes, media skins) | 1 token pipeline |
| Raw colour literals | ≈2,460 in app code, ≈1,560 in media players | ~0 outside the token file |
| Font sizes | 27 (incl. 6.5, 8.5, 9.5, 10.5, 11.5, 12.5 px) | 7 |
| Font weights | 14 (incl. 450, 550, 650, 730, 750, 760, 780, 790, 850) | 4 |
| Corner radii | 22 | 4 |
| Padding values | 245 distinct | 10 steps on a 4 px grid |
| Buttons | 857 hand-built `<button>`s, 37 button classes, no shared component | 1 Button, 1 IconButton |
| Switches | 8 implementations | 1 |
| z-index values | 47, up to 2,147,483,646 | 7 named layers |
| Backdrops | 9 blur radii, 8 scrim opacities | 1 scrim |
| Design tokens file | exists, ~unused, and contradicts `globals.css` (`--radius-xs` 3 px vs 6 px) | single source of truth |

### What a user feels (observed on screen)

1. **The footer strip** (your example). In one 36 px bar: hit areas of 26×24, 32×32 and 34×34; icons of 12, 13, 14, 17 px (20 px in the tab bar above it); one button boxed and bordered, the rest bare; type at 9.5, 11 and the browser's unstyled 13.3 px; weights 400/600/800/850. On the phone the notification and settings targets are below the 44 px minimum.
2. **Things open five different ways.** Notifications: centred modal *with a bottom-sheet grab handle on desktop*. Profile: centred modal with a blurred, desaturated page behind it. Changelog: replaces a trading pane inside the grid. Settings: a pane, a drawer, a popover, or the avatar menu, depending on which of **three entry points** you used. Customize layout: yet another modal. Each has its own radius (12, 14, 20), scrim and close button.
3. **Colour has no meaning.** KITE's accent is orange, but Profile's primary button is blue; two blues, two oranges and five near-identical greys sit side by side; status green (KITE pill) and profit green share a hue.
4. **The account menu is doing four jobs**: navigation, five theme buttons, a "50 themes" catalogue, an "Enhanced interface" checkbox, Install app and an Icons8 switch that looks like a selected row. A menu should be short and only navigate.
5. **The Changelog looks AI-generated** because it is: commit subjects become lowercase titles, PR text becomes summaries ("…11 Space),."), and a marketing hero ("STERLING / UPDATES — What's new in Sterling", 38 px at weight 790) sits inside a narrow trading pane. On the phone it became the *Home* tab.
6. **Workspace hub** floats a small card row in the vertical middle of a white page; one card (Echo) is outlined as if selected; each icon tile has a different tint; "Kite" here, "KITE" elsewhere.
7. **Labels lie.** The mobile tab reads "Status" but screen readers hear "Show footer". Notifications repeat their own title inside the body.
8. **Tap targets.** Changelog links are 17 px tall; footer icons 26 px wide.

---

## Part 2 — The language

### Principles
1. **Calm by default, loud only for risk.** Neutral surfaces; colour is reserved for meaning (accent, profit/loss, status). If everything is highlighted, nothing is.
2. **One way to do one thing.** One button, one switch, one sheet, one way to open Settings.
3. **Data first.** Numbers are tabular, aligned and never smaller than 11 px. Decoration never competes with prices.
4. **Touch is a first-class input.** 44 px minimum targets on touch, 32 px on pointer; same component, two densities.
5. **Every value comes from a token.** No hex, px or z-index in components.
6. **Plain words, sentence case.** Say what happened and what to do. No marketing voice inside the product.

### 1. Colour (semantic roles; light / dark)

| Role | Light | Dark | Use |
|---|---|---|---|
| `bg.canvas` | #F6F7F9 | #0F1115 | app background |
| `bg.surface` | #FFFFFF | #16191F | cards, panes |
| `bg.raised` | #FFFFFF | #1D2129 | sheets, dialogs, popovers |
| `bg.subtle` | #F0F2F5 | #222731 | hover, segmented track, inputs |
| `border.default` | #E3E6EB | #2A303B | dividers, outlines |
| `border.strong` | #C9CED6 | #3A4250 | focus-adjacent, input outline |
| `text.primary` | #14171C | #ECEEF2 | body, values |
| `text.secondary` | #5B6472 | #A3ABB8 | labels, meta |
| `text.tertiary` | #8A92A0 | #6F7888 | placeholders, disabled |
| `accent` | per workspace (below) | same, +8% lightness | primary action, selection, focus |
| `accent.subtle` | accent @ 10% | accent @ 16% | selected backgrounds |
| `market.up` | #10804A | #2EBD73 | profit, rising |
| `market.down` | #C9362F | #F0605A | loss, falling |
| `status.ok` | #1F7A4D | #3CC48A | system healthy |
| `status.warn` | #B26A00 | #F2A93B | degraded |
| `status.critical` | #B42318 | #F97066 | blocked, halted |
| `status.info` | #2457C5 | #6E9BFF | informational only |

Workspace accent (the only thing that changes between workspaces):
**KITE #E8590C** (orange) · **Echo #7C4DDB** (violet) · **Space #0B8CC7** (sky).
`market.*` and `status.*` are separate hues so "profit" never looks like "online".
All text pairs meet WCAG AA (4.5:1); status colours on `bg.surface` ≥ 3:1 for icons.

### 2. Typography
Family: **Inter** (UI), **JetBrains Mono** only for codes/IDs. Numbers use `font-variant-numeric: tabular-nums`.

| Token | Size / line | Weight | Use |
|---|---|---|---|
| `type.caption` | 11 / 14 | 500 | chip text, timestamps, table meta |
| `type.footnote` | 12 / 16 | 400 | secondary lines, helper text |
| `type.body` | 13 / 18 | 400 | default UI text, table cells |
| `type.body-strong` | 13 / 18 | 600 | labels, buttons |
| `type.callout` | 15 / 20 | 500 | list titles, card titles |
| `type.title` | 17 / 22 | 600 | sheet/dialog/pane titles |
| `type.headline` | 22 / 28 | 600 | page titles (Settings, Release notes) |
| `type.display` | 28 / 34 | 700 | hero numbers only (P&L, PCR value) |

Weights allowed: 400, 500, 600, 700. Nothing below 11 px. Sentence case everywhere; ALL-CAPS only for 11 px section labels with 0.04 em tracking.

### 3. Space, size, shape
- **Spacing** (4 px grid): `space.1`=2, `2`=4, `3`=8, `4`=12, `5`=16, `6`=20, `7`=24, `8`=32, `9`=40, `10`=48.
- **Radius:** `radius.sm`=4 (chips, inputs in dense tables) · `radius.md`=8 (buttons, cards, menus) · `radius.lg`=14 (sheets, dialogs, panes) · `radius.full` (avatars, pills, switches). Nothing else.
- **Control height:** `compact` 28 (dense desktop toolbars only) · `regular` 32 (desktop default) · `comfortable` 40 · `touch` 44 (minimum on touch devices, automatically).
- **Icons:** 16 px in controls, 20 px in navigation (tab bar, rail), 12 px only inline with 11–12 px text. Stroke 1.75. One icon set.
- **Elevation:** `0` flat · `1` card (0 1 2 / 6%) · `2` popover (0 8 24 / 14%) · `3` sheet/dialog (0 18 48 / 22%).
- **Layers (z):** base 0 · sticky 10 · dock 20 · popover 100 · overlay 200 (sheet/dialog/drawer) · toast 300 · critical banner 400.
- **Scrim:** one — `rgba(8,10,14,.45)` + 8 px blur; never desaturate the page.

### 4. Motion
`fast` 120 ms (hover, press) · `base` 200 ms (popover, tab) · `slow` 320 ms (sheet, page). Easing: standard `cubic-bezier(.2,0,0,1)`, exit `cubic-bezier(.4,0,1,1)`. Reduced motion: fades only.

### 5. Components (the only ones allowed)
- **Button** — `primary` (accent fill) · `secondary` (surface + border) · `tertiary` (text) · `destructive`; sizes follow control height. One primary per surface.
- **IconButton** — square, same heights, 16 px icon, tooltip + aria-label required.
- **Switch** — 36×20 (touch 44 hit area), accent when on.
- **Segmented control** — replaces mode chips and theme button grids.
- **Tabs** — underline style, `type.body-strong`.
- **Chip / Badge** — 22 px, `radius.full`, `type.caption`; status chips use `status.*` subtle fill + dot.
- **ListRow** — 44 px min; leading icon 20, title `callout`, meta `footnote`, trailing control.
- **Card** — `bg.surface`, `radius.md`, `border.default`, padding `space.5`.
- **Field** — label above (`footnote`), 32/44 px input, helper/error below.
- **Toast**, **Banner** (critical only), **EmptyState** (Icons8 illustration + one line + one action).

### 6. Surfaces — how things open (one rule each)

| Surface | When | Desktop | Phone |
|---|---|---|---|
| **Page** | A destination you stay in: Settings, Release notes, Administration, Profile | Full canvas, left section list + 720 px content column | Full screen, back button |
| **Drawer** | A list you glance at while working: Notifications, Data & strategy info | Right drawer 400 px | Bottom sheet, 90% height, grab handle |
| **Dialog** | A decision or short form: confirm, modify order, crop photo | Centred, 480/640 px, `radius.lg` | Bottom sheet |
| **Popover / Menu** | Choose from a few options anchored to a control | Anchored, ≤ 280 px | Bottom sheet |
| **Pane** | Live trading tools only (watchlist, signals, PCR, terminal) | KITE grid | Tab |

Current → target: Notifications modal → **Drawer** · Profile modal → **Settings › Profile page** · Changelog pane → **Release notes page** · Tools›Settings / gear / avatar "Account settings" → **one Settings page** · Avatar menu → **short menu**: Profile, Settings, Switch workspace, Sign out · Bottom-bar settings sheet → **Settings › Mobile bar** (sheet keeps a shortcut) · Customize layout → **Dialog**.

### 7. App chrome
- **Header** 52 px desktop / 56 px phone: logo, workspace name (one spelling: KITE / Echo / Space), search, notifications, avatar. Same in all three workspaces.
- **Footer (desktop)** 32 px status bar: status chips left, layout + P&L right; all controls `regular` IconButtons with 16 px icons.
- **Phone tab bar** 56 px + safe area, max 5 slots, 20 px icons, labels 11 px; the status row becomes part of the Notifications drawer instead of a second bar.

### 8. Content & voice
Sentence case. Titles say what changed for the user ("Radio no longer goes silent on stalled streams"), not commit subjects. Release notes are written from a structured `release-notes.json` entry (title, what changed, what to do), never generated from PR bodies. Notifications: title once, then *what happened*, *what it affects*, *what to do*.

### 9. Settings › Design (user control)
A **Design** section where every user can change, live, within the system's limits:
theme (Light / Dark / System) · workspace accent (curated swatches per workspace, AA-checked) · density (Compact / Comfortable / Touch) · text size (−1 / default / +1 / +2 steps of the type scale) · corners (Sharp 0.5× / Standard / Round 1.5× of the radius scale) · motion (Full / Reduced / Off) · contrast (Standard / High) · loaders (existing) · Reset to default. Saved to the existing preference store, applied by rewriting tokens only. The 111 existing presets become **named token bundles** inside this section instead of separate stylesheets.

### 10. Enforcement
A single `sdl/tokens.ts` generates `tokens.css` for the app **and** `/media/sdl-tokens.css` for the TV/Radio players. CI checks: no new hex/rgb, `px` font sizes, `z-index` numbers or `<button style=…>` outside primitives; a literal-count budget that must only go down; Playwright screenshots of every surface in light/dark × desktop/phone.

---

## Part 3 — Implementation plan (each phase is one PR, shippable alone)

| # | PR | Scope | Risk |
|---|---|---|---|
| 1 | **Foundations** | `sdl/tokens.ts` → `tokens.css`; alias every `--k-*` to an SDL role so nothing breaks; delete the contradicting `designTokens.css` values; z-layers; scrim; type scale classes; lint + literal budget in CI | low — visual parity |
| 2 | **Primitives** | Button, IconButton, Switch, Segmented, Tabs, Chip, ListRow, Card, Field, Toast; one `Overlay` engine (Page/Drawer/Dialog/Popover) with focus trap, scrim, motion | low |
| 3 | **Chrome** | Header, rail, desktop footer, phone tab bar on primitives; 44 px touch targets; fixes your footer example | medium |
| 4 | **Settings page** | One Settings page (Profile, Appearance/Design, Notifications, Mobile bar, Loading screens, Security, Sessions); avatar menu shortened; three entry points → one | medium |
| 5 | **Surfaces** | Notifications → Drawer; Release notes page rewritten (structured notes, no hero); workspace hub redesign; Customize layout → Dialog | medium |
| 6 | **Theme unification** | Six systems → one token pipeline; presets as token bundles; Settings › Design controls | high — many themes to re-verify |
| 7 | **Media players** | TV/Radio consume `/media/sdl-tokens.css`; same type, radius, accents | medium |
| 8 | **Sweep** | Migrate remaining literals file by file until the budget hits ~0 | low, long |

Order matters: 1→2 first (no visual change), then 3–5 deliver what you will notice, 6–8 finish consistency.
