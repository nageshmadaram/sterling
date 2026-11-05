import type { GlyphDef } from './glyphs';

/** SVG for one Sterling glyph, drawn in black; tintColor colours it. */
export function glyphSvg(glyph: GlyphDef, weight = 1.75): string {
  const strokes = (glyph.stroke ?? []).map(d => `<path d="${d}"/>`).join('');
  const fills = (glyph.fill ?? []).map(d => `<path d="${d}" fill="#000" stroke="none"/>`).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="${weight}" stroke-linecap="round" stroke-linejoin="round">${strokes}${fills}</svg>`;
}
