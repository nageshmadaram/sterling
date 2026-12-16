# Design: Meridian

Meridian is the flat, quiet theme. It has a light and a dark variant. Tokens live in `src/styles/meridianTheme.ts` and rules in `src/styles/meridian.css`.

## Idea
Numbers come first. Every surface steps back so a price, a quantity or a limit is the loudest thing on screen.

## Colour
- Neutrals lean toward the accent hue, so no neutral is pure grey.
- One action colour: deep teal in light (`#0b6670`), pale teal in dark (`#5cc7cf`). It marks actions and selection only.
- Focus is amber (`#9a4a00` light, `#f0b36b` dark). Focus and selection never share a colour.
- Success, warning, danger and info follow the existing status roles and pass 4.5:1 on every surface.
- Meridian maps neutral roles only. Green, red, amber, Kite orange and Kite blue are never aliased.

## Type
IBM Plex Sans when installed, then Segoe UI Variable, then the system face. Nothing downloads. Figures use tabular numerals everywhere they are compared. Headings balance their line breaks and paragraphs avoid orphans.

## Surfaces
- Flat. No gradient fill, gradient text, glow or lift on hover.
- A card inside a card loses its shadow and fill. Depth has one level.
- Icons sit bare beside their label. No rounded tile behind them.
- Radius scale: 3, 5, 7, 10, 12 px.

## Fields
Inputs sit on the raised surface with a default border that darkens on hover and turns teal on focus. Disabled and read-only fields use the subtle surface. Invalid fields use the danger border. Number inputs right-align.

## Motion
Colour and opacity only, 120 to 240 ms. Off when the system asks for reduced motion or Motion is set to off.

## Options
Settings > Themes & appearance has a Meridian group. It applies only while Meridian or Meridian Dark is selected, and it is saved with the rest of the appearance settings.
- Density sets row and cell spacing. Standard is the default. Compact fits more rows and Roomy gives each row more air.
- Home layout chooses a list with one row per workspace, or the original cards with artwork.
- Narrow tables hides minor columns in a narrow pane instead of scrolling sideways. Positions keeps Instrument, Qty, P&L and Chg.; Orders keeps Type, Instrument, Qty and Status. Choose Scroll all columns to keep every column.
- Colour chooses the action colour. Teal is the default. Indigo, Graphite and Plum are the others.

- Trading colours chooses Classic or Higher contrast. Classic keeps Kite's own red, orange and blue, several of which are below 4.5:1 as text on white. Higher contrast keeps each hue and deepens it on light surfaces or lifts it on dark ones, so buy stays green and sell stays red. It includes the Kite brand orange where that colour is used as text, such as the selected tab in PCR. It is off by default and does not touch chart canvases.

Every accent meets 4.5:1 on all Meridian surfaces, on its own tint and under inverse text. None is green, red or Kite blue or orange, so an accent never looks like buy, sell or the Kite identity. A custom accent set elsewhere in the same panel still wins over these.

## Interface editions

Profile > Appearance lets users switch between the New and Classic Sterling interfaces without changing their theme, workspace data or trading controls. New uses the responsive Stellar shell across supported workspaces; Classic preserves the established layout. On mobile, both editions keep a direct switch in their workspace navigation. Navigation transitions use opacity and a short vertical shift, and are disabled when reduced motion is requested or Motion is set to off.

The New KITE overview is a focused operating surface: three account figures, market history and portfolio lead; secondary analytics are disclosed on demand. Broker and feed freshness and execution safeguards remain visible, while repeated status detail and decorative card borders stay out of the scan path. Trading ledgers use open summaries and quiet row dividers; secondary actions remain accessible without giving each one a bordered-button treatment. New watchlist rows keep Buy, Sell and More in the scan path, with less-used actions in the row menu; Classic retains its existing quick actions. Signal strategy names use readable title case in New and retain their established uppercase labels in Classic.

## Sign-in
The sign-in, authenticator and backup-code screens follow the saved theme, as every other screen does. The theme is stored in the browser, so no session is needed to apply it.

## Checks
`npm run ui:meridian` runs the Impeccable detector on the Meridian files and scores this file, PRODUCT.md and the theme picker copy with SlopMonster. Unit tests cover contrast, token parity and the trading-colour guard.

## Source projects
- Impeccable: https://github.com/pbakaus/impeccable
- Ponytail: https://github.com/DietrichGebert/ponytail
- SlopMonster: https://github.com/ItsssssJack/SlopMonster
