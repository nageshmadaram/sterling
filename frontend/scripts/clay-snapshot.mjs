#!/usr/bin/env node
/**
 * Render Sterling Clay scenes to PNG contact sheets for review, using the real
 * engine in headless Chrome (SwiftShader WebGL2). No network access.
 *
 *   node scripts/clay-snapshot.mjs <out-dir> [scene-id ...] [--times 0,1.5,3] [--size 280] [--dark]
 *
 * Writes <out-dir>/<scene-id>.png: one frame per time, side by side, on a
 * light (or --dark) card so transparency and the floor shadow are visible.
 */
import { rolldown } from 'rolldown';
import { chromium } from 'playwright';
import { mkdirSync, writeFileSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const out = path.resolve(args.shift() || 'clay-snapshots');
const flag = (name, fallback) => { const i = args.indexOf(name); if (i < 0) return fallback; const v = args[i + 1]; args.splice(i, 2); return v; };
const dark = args.includes('--dark'); if (dark) args.splice(args.indexOf('--dark'), 1);
const times = String(flag('--times', '0,1.5,3')).split(',').map(Number);
const size = Number(flag('--size', '280'));
const ids = args;
mkdirSync(out, { recursive: true });

const bundler = await rolldown({ input: path.join(root, 'scripts/clay-harness.ts'), logLevel: 'silent' });
const { output } = await bundler.generate({ format: 'iife' });
await bundler.close();
const harnessJs = output[0].code;
const background = dark ? '#16181d' : '#f6f7f9';
const html = `<!doctype html><html><head><meta charset="utf-8"><style>
:root{--sdl-bg-canvas:${background}} body{margin:0;background:${background}}</style></head>
<body><script>${harnessJs}</script></body></html>`;

const executablePath = ['/usr/bin/google-chrome', '/usr/bin/chromium-browser'].find(p => existsSync(p));
const browser = await chromium.launch({ executablePath, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage();
const logs = [];
page.on('console', msg => logs.push(msg.text()));
await page.setContent(html);
const list = ids.length ? ids : await page.evaluate(() => window.__ids());
let failed = 0;
for (const id of list) {
  const result = await page.evaluate(([id, times, size]) => window.__render(id, times, size), [id, times, size]);
  if (result.error) { failed++; console.error(`${id}: ${result.error}`); continue; }
  // Composite onto the card colour so transparency reads in the PNG.
  const flat = await page.evaluate(async ([png, bg]) => {
    const img = new Image(); img.src = png; await img.decode();
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const x = c.getContext('2d'); x.fillStyle = bg; x.fillRect(0, 0, c.width, c.height); x.drawImage(img, 0, 0);
    return c.toDataURL('image/png');
  }, [result.png, background]);
  writeFileSync(path.join(out, `${id}.png`), Buffer.from(flat.split(',')[1], 'base64'));
  console.log(`${id}: ${path.join(out, `${id}.png`)}`);
}
if (logs.length) console.log('console:\n' + logs.join('\n'));
await browser.close();
process.exit(failed ? 1 : 0);
