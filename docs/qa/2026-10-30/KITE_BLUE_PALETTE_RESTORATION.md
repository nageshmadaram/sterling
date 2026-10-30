# Historical Kite blue restoration — 2026-10-30

## Root cause

The October 30 theme audit changed the light-mode values behind existing blue
CSS custom properties. The original `--k-blue` was `#4184f3`; the original
Kite-specific `--k-blue-kite` was `#387ed1`. They were silently darkened to
`#245fdb` and `#2b6ba9`, respectively. Borders, icons, chart highlights and
other decorative elements changed appearance even though their styles still
referred to the same token names.

## Corrected token contract

| Purpose | Light | Dark |
| --- | --- | --- |
| General visual blue `--k-blue` | `#4184f3` | `#5f9bff` |
| Kite brand blue `--k-blue-kite` | `#387ed1` | `#5b9ee8` |
| General blue fill/text `--k-blue-fill` | `#245fdb` | `#5f9bff` |
| Kite blue fill/text `--k-blue-kite-fill` | `#2b6ba9` | `#5b9ee8` |

Kite identity also has dedicated `--k-kite-blue` and
`--k-kite-blue-fill` aliases. Europe appearance retains its separate
navy utility palette but may no longer remap the original Kite-specific
blue brand. Non-Europe appearance presets may still style general utility
blue, but no longer silently replace the original Kite blue or orange.
Explicitly chosen custom accents still override these values by user intent.

The original blue variants contrast approximately 3.61:1 / 4.14:1 with
white. This is below the 4.5:1 WCAG AA threshold for normal text.
We therefore moved small text links and controls using white inverse text
to the separate fill tokens. Original colors remain on borders, icons,
decorative indicators, active underlines and large permitted text.

## Verification and safety limits

Regression coverage includes the original token values, dark values,
separate fill contrast ratios, Europe semantic alias isolation, and
appearance-preset precedence. Core UI button styles were adjusted without
changing callbacks, broker writes, order permissions, strategy controls or
trade placement. No live trading authorization or backend change is involved.

Source values and mathematical contrast ratios are checked; full UI/browser
tests and real-device screenshots must execute in CI before those results
can be claimed. GitHub merging and local laptop publication are different
operations.
