#!/usr/bin/env node
/**
 * Contact sheet for Sterling Glyphs: renders every glyph (or the named set
 * files) at 24px and 64px with labels, to SVG and PNG (rsvg-convert).
 *
 *   node scripts/glyph-sheet.mjs <out.png> [src/art/glyphs/sets/<set>.json ...]
 */
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [out = 'glyphs.png', ...files] = process.argv.slice(2);
const dir = path.join(root, 'src/art/glyphs/sets');
const sources = files.length ? files.map(f => path.resolve(f)) : readdirSync(dir).filter(f => f.endsWith('.json')).map(f => path.join(dir, f));
const glyphs = sources.flatMap(file => Object.entries(JSON.parse(readFileSync(file, 'utf8'))));
const cols = 8, cell = 150, rows = Math.ceil(glyphs.length / cols);
const esc = s => s.replace(/[<&>]/g, c => ({ '<': '&lt;', '&': '&amp;', '>': '&gt;' }[c]));
const body = glyphs.map(([name, g], i) => {
  const x = (i % cols) * cell, y = Math.floor(i / cols) * cell;
  const paths = scale => `<g transform="scale(${scale})" fill="none" stroke="#1f2430" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${(g.stroke || []).map(d => `<path d="${d}"/>`).join('')}${(g.fill || []).map(d => `<path d="${d}" fill="#1f2430" stroke="none"/>`).join('')}</g>`;
  return `<g transform="translate(${x},${y})"><rect x="4" y="4" width="${cell - 8}" height="${cell - 8}" rx="10" fill="#fff" stroke="#e3e6ec"/>
  <g transform="translate(14,22)"><rect width="24" height="24" fill="#f3f5f8"/>${paths(1)}</g>
  <g transform="translate(50,14)"><rect width="88" height="88" fill="#f3f5f8"/><g transform="translate(-4,-4)"><path d="M4 4h96v96H4z" fill="none"/></g>${paths(88 / 24)}</g>
  <text x="${cell / 2}" y="${cell - 18}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#3a4050">${esc(name)}</text></g>`;
}).join('\n');
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${cols * cell}" height="${rows * cell}" viewBox="0 0 ${cols * cell} ${rows * cell}"><rect width="100%" height="100%" fill="#eef0f4"/>${body}</svg>`;
const svgOut = out.replace(/\.png$/, '') + '.svg';
writeFileSync(svgOut, svg);
execFileSync('rsvg-convert', ['-o', out, svgOut]);
console.log(`${glyphs.length} glyphs -> ${out}`);
