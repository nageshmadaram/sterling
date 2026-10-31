/**
 * Non-destructive repository-wide theme literal inventory.
 * Run from any working directory: node frontend/scripts/audit-theme-colors.mjs
 * All matches are candidates, not measured contrast violations.
 */
import { readdir, readFile, mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const roots = ['frontend/src', 'frontend/public', 'frontend/media', 'frontend/tv-mobile', 'mobile'];
const inlineServerUI = ['backend/app/api/v1/endpoints/tma.py', 'backend/app/api/v1/endpoints/telegram_operator.py'];
const ignored = new Set(['node_modules', 'dist', 'build', 'coverage', '.git', '.expo', 'playwright-report', 'test-results', 'vendor', '__pycache__']);
const include = /\.(?:css|scss|html|js|jsx|ts|tsx)$/i;
const literal = /#[\da-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\(\s*[\d.%,\s/-]+\)/g;
const results = [];
const scannedFiles = new Set();

function classification(filename, line) {
  if (filename === 'frontend/src/styles/theme.ts' || filename === 'mobile/src/styles/theme.ts') return 'central-token-definition';
  if (/\.test\.|\.spec\.|__tests__|\/e2e\//.test(filename)) return 'test-fixture';
  if (filename.startsWith('frontend/public/') && /(?:\/tv\/|\/radio\/)/.test(filename)) return 'media-player-skin';
  if (/gradient|shadow|outline|border/i.test(line)) return 'surface-or-decoration';
  if (/\b(?:color|background|fill|stroke|caretColor|boxShadow)\s*[:=]/i.test(line)) return 'theme-literal-candidate';
  return 'unclassified-literal';
}
async function visit(dir) {
  const entries = await readdir(path.join(root, dir), { withFileTypes: true }).catch(() => []);
  for (const entry of entries) {
    if (ignored.has(entry.name)) continue;
    const relative = path.posix.join(dir, entry.name);
    if (entry.isDirectory()) { await visit(relative); continue; }
    if (!entry.isFile() || !include.test(entry.name) || entry.name.endsWith('.min.js')) continue;
    await scan(relative);
  }
}
async function scan(file) {
  const content = await readFile(path.join(root, file), 'utf8').catch(() => null);
  if (content === null) return;
  scannedFiles.add(file);
  const lines = content.split(/\r?\n/);
  for (let n = 0; n < lines.length; n++) {
    const line = lines[n];
    // Skip full-line comments; false positives in comments are not runtime styles.
    if (/^\s*(?:\/\/|\*|\/\*|<!--)/.test(line)) continue;
    const matches = [...line.matchAll(literal)];
    for (const match of matches) {
      results.push({
        file, line: n + 1, color: match[0],
        classification: classification(file, line),
        snippet: line.trim().slice(0, 200),
        screenshot: null, contrast: null, rendered: false
      });
    }
  }
}
for (const directory of roots) await visit(directory);
for (const filename of inlineServerUI) await scan(filename);
results.sort((a,b) => a.file.localeCompare(b.file) || a.line - b.line || a.color.localeCompare(b.color));
const byClass = Object.fromEntries([...new Set(results.map(x=>x.classification))]
  .sort().map(c=>[c,results.filter(x=>x.classification === c).length]));
const byFile = [...new Set(results.map(x=>x.file))].map(file=>({
  file, literalCount: results.filter(x=>x.file===file).length
})).sort((a,b)=>b.literalCount-a.literalCount);
const counts = new Map(byFile.map(x => [x.file, x.literalCount]));
const kiteInventory = [...scannedFiles].filter(x => x.startsWith('frontend/src/components/kite/'))
  .sort().map(file => ({file, literalCount: counts.get(file) ?? 0}));
const summary = {
  generatedAt:new Date().toISOString(),
  scope: [...roots,...inlineServerUI],
  // Inspected means successfully read, including files with zero literal matches.
  inspectedFiles: scannedFiles.size,
  filesWithCandidates: byFile.length,
  candidateCount:results.length, byClass, byFile,
  kiteInventory: {
    scannedFiles: kiteInventory.length,
    filesWithCandidates: kiteInventory.filter(x => x.literalCount > 0).length,
    candidateCount: kiteInventory.reduce((n,x) => n + x.literalCount,0),
    files: kiteInventory,
  },
  limitations: [
    'Static literals include valid brand skins, data artwork, SVG constants and token definitions.',
    'Computed CSS colors, transparency, visual states, foreground/background pairing and screenshots require browser inspection.',
    'A match is NOT a verified WCAG violation; a missing match is NOT proof of accessibility.'
  ], findings:results
};
const dir = path.join(root, 'theme-audit-output');
await mkdir(dir,{recursive:true});
await writeFile(path.join(dir,'theme-literals.json'),JSON.stringify(summary,null,2)+'\n');
const top=byFile.slice(0,50).map(x=>'| '+x.file+' | '+x.literalCount+' |').join('\n');
const md = [
 '# Sterling theme literal inventory', '',
 'Generated: '+summary.generatedAt, '',
 '**Source files successfully scanned:** '+summary.inspectedFiles+'. Files with candidates: '+summary.filesWithCandidates+'.', '',
 '**Candidate literals:** '+results.length+' (not all defects).', '',
 '**KITE component files scanned:** '+summary.kiteInventory.scannedFiles+'; matches: '+summary.kiteInventory.candidateCount+'.', '',
 '| File | Candidate color literals |', '|---|---:|',top,'',
 '## Complete KITE source inventory (including zero-match files)', '',
 '| File | Candidate literals |', '|---|---:|',
 ...kiteInventory.map(x=>'| '+x.file+' | '+x.literalCount+' |'),
 '', '## Classification', '',
 ...Object.entries(byClass).map(([name,count])=>'- '+name+': '+count),
 '', '## Limitations', ...summary.limitations.map(x=>'- '+x), '',
 'Each JSON finding includes file, exact line, literal, classification, and an explicit null screenshot/contrast until measured.'
].join('\n');
await writeFile(path.join(dir,'theme-literals.md'),md+'\n');
process.stdout.write('Theme inventory: '+results.length+' candidate literals; '+summary.inspectedFiles+' files scanned; '+summary.kiteInventory.scannedFiles+' KITE component files. Reports in theme-audit-output/\n');
