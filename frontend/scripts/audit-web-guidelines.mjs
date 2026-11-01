#!/usr/bin/env node
/**
 * Advisory repository inventory + enforceable app-shell invariants.
 *
 * The source application predates the Vercel Web Interface Guidelines. Avoid
 * claiming the legacy app passes by only checking files changed in this PR.
 * New direct anti-patterns in changed files fail; existing issues are counted
 * and reported with locations for systematic remediation.
 *
 * No network calls, credentials, broker interactions or code modifications.
 */
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repo = resolve(frontend, '..');
const outDir = resolve(repo, 'guidelines-audit-output');
const findings = [];
const files = [];
function crawl(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (!['dist', 'node_modules', 'test-results', '__snapshots__'].includes(entry.name)) crawl(path);
    } else if (/\.(tsx?|css|scss)$/.test(entry.name)) files.push(path);
  }
}
crawl(join(frontend, 'src'));
files.push(join(frontend, 'index.html'));

const patterns = [
  { id: 'transition-all', re: /\btransition\s*:\s*all\b/g, severity: 'review' },
  { id: 'outline-removed', re: /\boutline\s*:\s*(?:none|0)(?![\d.])/g, severity: 'review' },
  { id: 'zoom-disabled', re: /\b(?:user-scalable\s*=\s*no|maximum-scale\s*=\s*1(?:\.0)?(?:\s|,|"|$))/gi, severity: 'critical' },
  { id: 'paste-blocked', re: /\bonPaste\s*=\s*\{[\s\S]{0,200}?preventDefault\s*\(/g, severity: 'critical' },
  { id: 'nonsemantic-click', re: /<(?:div|span)\b(?=[^>]*\bonClick\s*=)[^>]*>/g, severity: 'review' },
  { id: 'image-without-alt', re: /<img\b(?![^>]*\balt\s*=)[^>]*>/g, severity: 'review' },
  { id: 'unqualified-autofocus', re: /\bautoFocus(?:\s|=|\/?>)/g, severity: 'review' },
  { id: 'nonresponsive-transition', re: /\btransition\s*:\s*(?:width|height|top|left)\b/g, severity: 'review' },
];
for (const file of files) {
  const content = readFileSync(file, 'utf8');
  for (const rule of patterns) {
    for (const match of content.matchAll(rule.re)) {
      const line = content.slice(0, match.index).split('\n').length;
      findings.push({
        file: relative(repo, file).replaceAll('\\', '/'),
        line, rule: rule.id, severity: rule.severity,
      });
    }
  }
}

let changed = [];
let changeDetection = 'available';
try {
  const base = process.env.GITHUB_BASE_REF || 'main';
  const raw = execFileSync('git', ['diff', '--name-only', 'origin/' + base + '...HEAD'], { cwd: repo, encoding: 'utf8' });
  changed = raw.split('\n').filter(Boolean);
} catch {
  changeDetection = 'unavailable';
}
const changedSet = new Set(changed);
const newCritical = findings.filter(f => f.severity === 'critical' && changedSet.has(f.file));
const problems = [];
function requireInvariant(path, pattern, label) {
  if (!pattern.test(readFileSync(join(repo, path), 'utf8'))) problems.push(label);
}
requireInvariant('frontend/index.html', /name="viewport"[^>]*initial-scale=1(?:\.0)?[^>]*>/i, 'viewport keeps browser zoom');
requireInvariant('frontend/src/App.tsx', /<SkipToContent\s*\/>/, 'all routes mount skip navigation');
requireInvariant('frontend/src/main.tsx', /import '\.\/styles\/webInterfaceGuidelines\.css'/, 'cross-app styles are installed');
requireInvariant('frontend/src/styles/webInterfaceGuidelines.css', /:focus-visible/, 'keyboard focus has a visible treatment');
requireInvariant('frontend/src/styles/webInterfaceGuidelines.css', /font-size:\s*max\(16px/, 'mobile text inputs are at least 16px');
requireInvariant('frontend/src/styles/performanceOverrides.css', /prefers-reduced-motion:\s*reduce/, 'reduced-motion support remains installed');
requireInvariant('frontend/src/components/auth/LoginGate.tsx', /name="username"[\s\S]*?autoComplete="username"/, 'username is labelled for autofill');
const html = readFileSync(join(frontend, 'index.html'), 'utf8');
if (patterns[2].re.test(html)) problems.push('viewport disables user zoom');
if (changeDetection === 'unavailable' && process.env.CI) problems.push('cannot determine GitHub PR merge base');

const report = {
  source: 'https://github.com/vercel-labs/web-interface-guidelines',
  scope: 'frontend/src and frontend/index.html',
  status: problems.length || newCritical.length ? 'fail' : 'incremental-pass',
  note: 'Not full WCAG or all-page compliance certification. Review findings and perform real-device testing.',
  scannedFiles: files.length, changedFiles: changed, changeDetection,
  counts: Object.fromEntries(patterns.map(rule => [rule.id, findings.filter(f => f.rule === rule.id).length])),
  criticalInChangedFiles: newCritical, invariantFailures: problems, findings,
};
mkdirSync(outDir, { recursive: true });
writeFileSync(join(outDir, 'web-interface-guidelines.json'), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify({
  status: report.status, scannedFiles: report.scannedFiles,
  counts: report.counts, changedFiles: changed.length,
  criticalInChangedFiles: newCritical.length,
  invariantFailures: problems,
  report: 'guidelines-audit-output/web-interface-guidelines.json',
}, null, 2));
if (problems.length || newCritical.length) process.exitCode = 1;
