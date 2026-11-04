/**
 * Sterling Glyphs: the in-house icon set. Every glyph is original geometry
 * drawn for Sterling on a 24x24 grid; no path data is taken from any icon
 * library. One JSON source feeds the React <Glyph> component and the CSS
 * masks used by the TV and Radio players.
 *
 * Drawing rules (keep every glyph in one family):
 * - viewBox 0 0 24 24, live area 2..22; 1.75 stroke, round caps and joins.
 * - `stroke` paths are outlines (fill none). `fill` paths are small solid
 *   details (dots, play triangles, filled variants) drawn in currentColor.
 * - Rectangles use 2.5 corner radius; circles are centred on 12,12 with r 9
 *   for "circle" glyphs; arrowheads are open 90-degree chevrons 3.5 units long.
 * - Coordinates snap to 0.5. Filled variants are separate names ending "-filled".
 */
export interface GlyphDef {
  stroke?: string[];
  fill?: string[];
}
export type GlyphSet = Record<string, GlyphDef>;
