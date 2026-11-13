#!/usr/bin/env node
/**
 * Meridian design and copy audit.
 *  1. Impeccable detector on the Meridian files (anti-patterns: gradient text,
 *     nested cards, gray on colour, and the rest of its catalogue).
 *  2. SlopMonster copy score on DESIGN.md, PRODUCT.md and the theme-picker copy.
 * Exits non-zero on any finding. Usage: npm run ui:meridian
 */
import { spawnSync } from 'node:child_process';
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const run = (cmd, args) => spawnSync(cmd, args, { cwd: root, encoding: 'utf8' });
let failed = false;

const FILES = ['src/styles/meridian.css', 'src/styles/meridianTheme.ts'];
const detect = run('npx', ['--yes', 'impeccable@4.9.0', 'detect', '--no-advisory', ...FILES]);
process.stdout.write(detect.stdout + detect.stderr);
if (detect.status !== 0) { failed = true; console.error('impeccable: findings above'); }

// Visible text nodes of the theme picker, one per line, so the scorer sees what a user reads.
const jsx = readFileSync(join(root, 'src/components/kite/AppearanceSettings.tsx'), 'utf8');
const picker = [...jsx.matchAll(/>([^<>{}\n]{12,})</g)].map(m => m[1].trim()).join('\n');
const dir = mkdtempSync(join(tmpdir(), 'meridian-copy-'));
const pickerFile = join(dir, 'theme-picker.md');
writeFileSync(pickerFile, picker);

const deslop = join(root, 'scripts/vendor/slopmonster/deslop.py');
for (const file of [join(root, 'DESIGN.md'), join(root, 'PRODUCT.md'), pickerFile]) {
  const result = run('python3', ['-I', deslop, file]);
  process.stdout.write(`\n${file.startsWith(root) ? file.slice(root.length + 1) : 'theme-picker copy'}\n${result.stdout}${result.stderr}`);
  if (result.status !== 0) failed = true;
}
process.exit(failed ? 1 : 0);
