#!/usr/bin/env node
/**
 * Export every Sterling Clay scene as our own animated image, so loaders play
 * on every browser (no WebGL needed): public/clay/<id>.webm (looping,
 * transparent VP9) and public/clay/<id>-still.webp (reduced motion, thumbnails).
 *
 *   node scripts/clay-export.mjs [scene-id ...] [--size 288] [--fps 15]
 */
import { rolldown } from 'rolldown';
import { chromium } from 'playwright';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const flag = (name, fallback) => { const i = args.indexOf(name); if (i < 0) return fallback; const v = args[i + 1]; args.splice(i, 2); return v; };
const size = Number(flag('--size', '288'));
const fps = Number(flag('--fps', '15'));
const out = path.join(root, 'public/clay');
mkdirSync(out, { recursive: true });

const bundler = await rolldown({ input: path.join(root, 'scripts/clay-harness.ts'), logLevel: 'silent' });
const { output } = await bundler.generate({ format: 'iife' });
await bundler.close();
const executablePath = ['/usr/bin/google-chrome', '/usr/bin/chromium-browser'].find(p => existsSync(p));
const browser = await chromium.launch({ executablePath, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage();
await page.setContent(`<!doctype html><html><head><meta charset="utf-8"></head><body><script>${output[0].code}</script></body></html>`);
const ids = args.length ? args : await page.evaluate(() => window.__ids());
const png = data => Buffer.from(data.split(',')[1], 'base64');
let failed = 0;
for (const id of ids) {
  const result = await page.evaluate(([id, size, fps]) => window.__frames(id, size, fps), [id, size, fps]);
  if (result.error) { failed++; console.error(`${id}: ${result.error}`); continue; }
  const dir = mkdtempSync(path.join(tmpdir(), 'clay-'));
  result.frames.forEach((f, i) => writeFileSync(path.join(dir, `f${String(i).padStart(3, '0')}.png`), png(f)));
  writeFileSync(path.join(dir, 'still.png'), png(result.still));
  // VP9 with alpha: small, transparent, loops; plays in Chromium and Firefox.
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(fps), '-i', path.join(dir, 'f%03d.png'),
    '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-b:v', '0', '-crf', String(process.env.CLAY_CRF || 36),
    '-row-mt', '1', '-deadline', 'good', '-an', path.join(out, `${id}.webm`)]);
  execFileSync('magick', [path.join(dir, 'still.png'), '-quality', '86', path.join(out, `${id}-still.webp`)]);
  rmSync(dir, { recursive: true, force: true });
  console.log(`${id}: ${result.frames.length} frames`);
}
await browser.close();
process.exit(failed ? 1 : 0);
