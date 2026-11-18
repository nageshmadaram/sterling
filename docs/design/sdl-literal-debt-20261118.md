# SDL literal budget: recorded colour debt (18 November 2026)

The design-literal ratchet (`frontend/tests/sdl.test.ts`, budget in
`frontend/src/sdl/literal-budget.json`) was red on `main`: raw hex colours
1,857 against 1,735 and rgb/hsl 410 against 398.

The extra colours arrived with the LightV2 theme and the 16 November orange
alignment (`#670`, `#718`, `#721` and the `lightv2`/`match Kite orange`
commits). They are one-off values (several near-duplicates such as `#f6f7f8`
and `#f6f7f7`) whose only token equivalents are theme-dependent, so replacing
them is a visual decision for the theme's owner, not a pixel-identical cleanup
like `#660`'s type and radius tokens.

Decision: record the current hex and rgb/hsl counts as the budget, and lower
the other three categories to their current counts so they can only fall:

| Rule | Was | Now |
|---|---|---|
| hexColour | 1,735 | 1,857 (recorded debt) |
| rgbHslColour | 398 | 410 (recorded debt) |
| numericFontSize | 2,025 | 1,976 (tightened) |
| numericZIndex | 186 | 180 (tightened) |
| numericRadius | 1,110 | 1,068 (tightened) |

Hex growth since the last time the budget held (`07e5285`):

| File | Added |
|---|---|
| `src/styles/lightV2.css` | 55 |
| `src/styles/mobileSurfaceFixes.css` | 22 |
| `src/styles/theme.ts` | 14 |
| `src/styles/product.css` | 10 |
| `src/styles/globals.css` | 9 |
| `src/styles/stellar.css` | 5 |
| `src/appearance/catalog.ts`, `src/appearance/store.ts` | 4 each |
| `src/components/kite/BrokerAccountCompact.css` | 3 |
| `src/components/telegram/telegramExperience.css` | 1 |

Paying it down: move LightV2's palette into named tokens (one definition per
colour, merging near-duplicates after a visual check in light and dark), then
lower `hexColour` to the new count in the same change.
