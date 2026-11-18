# SDL literal budget: LightV2 debt recorded (18 November 2026)

`#726` lowered the design-literal budget to hex 1,730 / rgb-hsl 398 / font
sizes 1,968 / radii 1,059, measured on a base that did not yet contain `#721`
(LightV2 navigation). Both merged, so `main` failed the ratchet
(`frontend/tests/sdl.test.ts`) by exactly what `#721` added:

| File | hex | rgb/hsl | font size | radius |
|---|---|---|---|---|
| `src/styles/lightV2.css` | +55 | +9 | +8 | +9 |
| `src/appearance/catalog.ts` | +4 | | | |

These are one-off LightV2 colours, sizes and radii. The SDL type tokens are
viewport-responsive (body is 13px or 14px) and colour tokens differ between
light and dark, so swapping them for tokens would change how LightV2 renders;
that is a design decision for LightV2, not a test fix.

Decision: the budget is set to `main`'s actual counts (hex 1,789, rgb/hsl 407,
font sizes 1,976, z-index 180, radii 1,068). The ratchet again blocks any
further growth. To pay this down, name LightV2's palette once (as `#726` did for
the other themes) and lower the budget in the same change.
