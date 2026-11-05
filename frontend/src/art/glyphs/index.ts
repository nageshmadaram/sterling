import type { GlyphDef, GlyphSet } from './types';

const sets = import.meta.glob<GlyphSet>('./sets/*.json', { eager: true, import: 'default' });

/** Every Sterling glyph by name, merged from src/art/glyphs/sets/*.json. */
export const GLYPHS: Readonly<Record<string, GlyphDef>> = Object.freeze(
  Object.assign({}, ...Object.keys(sets).sort().map(key => sets[key])),
);
export const GLYPH_NAMES: readonly string[] = Object.freeze(Object.keys(GLYPHS).sort());
export const hasGlyph = (name: string) => Object.prototype.hasOwnProperty.call(GLYPHS, name);
export type { GlyphDef, GlyphSet } from './types';
