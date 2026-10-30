# Kite color consistency and top navigation audit — 2026-10-30

## Scope and evidence

Source audit of `SimpleTerminal.tsx`, the default Kite theme tokens, Europe
appearance aliases, persisted appearance settings, main workspace CSS and key
Kite order/account components. This is a frontend-only change; it does not
change trading execution or the broker backend.

## Root causes and resolutions

| Finding | Root cause | Resolution |
| --- | --- | --- |
| Dashboard/PCR/Orders tab underline remains | Component inline style plus `copilotPolish.css` and `europe.css` independently force an active border | Remove selected border in all three sources; use `aria-current=page`, stronger readable orange text, and keep focus-visible outlines |
| Different primary BUY blues | Generic blue fill `--k-blue-fill` and Kite-specific blue fill `--k-blue-kite-fill` were mixed across order, watchlist, modals and instrument actions | Primary trading actions use Kite-specific `--k-blue-kite-fill` consistently |
| Orange account badges/buttons inconsistent or low contrast | Account CSS used `--k-brand` and literal white text, not the inverse-color semantic pair | Fill uses `--k-brand-fill` with `--k-on-accent`; text uses readable `--k-brand-fill`, decoration still uses original `--k-brand` |
| Appearance presets cause brand color drift | Preset default accent overwrote `--k-blue` even without intentional color customization | Preserve all Kite-specific blue/orange identity values for default presets |
| Explicit custom accent causes conflicting buttons and borders | Custom accent changed `--k-brand` / `--k-blue-kite` but not their contrast-safe fill relatives | User-selected accent updates the entire identity family with computed WCAG-compliant fill for the current theme |

## Canonical light colors

- Decorative orange: `--k-brand = #f06428`, `--k-orange = #ff5722`.
- Readable solid orange: `--k-brand-fill = #b94714`.
- General decorative blue: `--k-blue = #4184f3`.
- Kite-specific decorative blue: `--k-blue-kite = #387ed1`.
- Kite-specific solid controls: `--k-blue-kite-fill = #2b6ba9`.

Dark tokens and semantic red/green trading states are unchanged.

## Scope boundary

The removed underline applies **only** to the top-level Kite destination row
(Dashboard, PCR, Orders, Holdings, and similar destinations). Nested `More`
tabs, mobile pane tabs, keyboard focus indicators and other navigation are
not intentionally modified. Active destinations remain identifiable by
`aria-current`, orange readable text and font weight.

## Verification status

Source assertions were inspected for all three topnav layers, expected token
values, primary Kite blue controls and CSS inverse fill styles. Regression
tests added/updated for these invariants and extreme custom accents.
**GitHub CI execution, browser screenshots, mobile-device testing and
localhost/Cloudflare publication have not been verified**. A GitHub merge
is not proof that port 5174 or the running laptop serves this revision.
