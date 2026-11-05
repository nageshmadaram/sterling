import { readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { expect, it } from 'vitest';
import { GLYPHS } from '../src/art/glyphs';
import { glyphSvg } from '../src/art/glyphSvg';

const root = path.resolve(__dirname, '..');
const sources = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap(e =>
  e.isDirectory() ? sources(path.join(dir, e.name)) : /\.tsx?$/.test(e.name) ? [path.join(dir, e.name)] : []);

it('draws every icon with Sterling Glyphs, never a third-party icon font', () => {
  const files = [...sources(path.join(root, 'app')), ...sources(path.join(root, 'src'))];
  for (const file of files) expect(readFileSync(file, 'utf8'), file).not.toMatch(/@expo\/vector-icons|Ionicons/);
  const used = files.flatMap(f => [...readFileSync(f, 'utf8').matchAll(/<Glyph\b[^>]*?name=(?:"([a-z0-9-]+)"|\{[^}]*?"([a-z0-9-]+)"\s*:\s*"([a-z0-9-]+)")/g)]).flatMap(m => m.slice(1).filter(Boolean));
  expect(used.length).toBeGreaterThan(5);
  for (const name of used) expect(GLYPHS[name], name).toBeTruthy();
});

it('renders a glyph as stroke SVG', () => {
  const svg = glyphSvg(GLYPHS.close);
  expect(svg).toContain('viewBox="0 0 24 24"');
  expect(svg).toContain('stroke-linecap="round"');
});
