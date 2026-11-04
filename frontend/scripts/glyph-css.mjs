/**
 * Build CSS masks for Sterling Glyphs, for plain-HTML surfaces (TV and Radio
 * players). Usage in markup: <i class="sg sg-play" aria-hidden="true"></i>.
 * The icon is 1em square, inherits currentColor and scales with font-size.
 */
import { readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

export function loadGlyphs() {
  const dir = path.join(root, 'src/art/glyphs/sets');
  return Object.assign({}, ...readdirSync(dir).filter(f => f.endsWith('.json')).sort()
    .map(f => JSON.parse(readFileSync(path.join(dir, f), 'utf8'))));
}

export function glyphSvg(glyph, weight = 1.75) {
  const s = (glyph.stroke || []).map(d => `<path d='${d}'/>`).join('');
  const f = (glyph.fill || []).map(d => `<path d='${d}' fill='black' stroke='none'/>`).join('');
  return `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='${weight}' stroke-linecap='round' stroke-linejoin='round'>${s}${f}</svg>`;
}

export function glyphCss(glyphs = loadGlyphs()) {
  const rules = Object.entries(glyphs).sort(([a], [b]) => a.localeCompare(b)).map(([name, g]) =>
    `.sg-${name}{--sg:url("data:image/svg+xml,${encodeURIComponent(glyphSvg(g)).replace(/'/g, '%27')}")}`);
  return `/* Sterling Glyphs (original, generated from src/art/glyphs/sets). */
.sg{display:inline-block;width:1em;height:1em;flex:none;vertical-align:-0.125em;background-color:currentColor;-webkit-mask:var(--sg) center/contain no-repeat;mask:var(--sg) center/contain no-repeat}
${rules.join('\n')}
`;
}
