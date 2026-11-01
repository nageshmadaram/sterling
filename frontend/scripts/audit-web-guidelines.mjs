#!/usr/bin/env node
/**
 * Advisory repository inventory + enforceable app-shell invariants.
 *
 * The source application predates the Vercel Web Interface Guidelines. Avoid
 * claiming the legacy app passes by only checking files changed in this PR.
 * Increases in per-file rule counts fail; existing issues are counted
 * and reported with locations for systematic remediation.
 *
 * No network calls, credentials, broker interactions or code modifications.
 */
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { inspect, patterns } from './web-guidelines-rules.mjs';

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repo = resolve(frontend, '..');
const outDir = resolve(frontend, 'test-results/guidelines-audit');
const findings = [];
const files = [];
function crawl(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (!['dist', 'node_modules', 'test-results', '__snapshots__', '__tests__', 'test'].includes(entry.name)) crawl(path);
    } else if (/\.(tsx?|css|scss)$/.test(entry.name) && !/\.(test|spec)\./.test(entry.name)) files.push(path);
  }
}
crawl(join(frontend, 'src'));
files.push(join(frontend, 'index.html'));

for (const file of files) findings.push(...inspect(relative(repo,file).replaceAll('\\','/'),readFileSync(file,'utf8')));

let changed = [], regressions = [], changeDetection = 'available', changeDetectionError;
try {
  const requestedBase = process.env.GUIDELINES_BASE_REF || 'origin/' + (process.env.GITHUB_BASE_REF || 'main');
  const base = execFileSync('git',['merge-base',requestedBase,'HEAD'],{cwd:repo,encoding:'utf8'}).trim();
  // Compare current files to the PR base: include staged, unstaged and new work.
  changed = [...new Set([
    ...execFileSync('git',['diff','--name-only',base],{cwd:repo,encoding:'utf8'}).trim().split('\n'),
    ...execFileSync('git',['ls-files','--others','--exclude-standard'],{cwd:repo,encoding:'utf8'}).trim().split('\n'),
  ].filter(Boolean))].sort();
  const baselineFiles = new Set(execFileSync('git',['ls-tree','-r','--name-only',base],{cwd:repo,encoding:'utf8'}).split('\n'));
  for (const file of files) {
    const path=relative(repo,file).replaceAll('\\','/');
    let previous='';
    if(baselineFiles.has(path)) previous=execFileSync('git',['show',`${base}:${path}`],{cwd:repo,encoding:'utf8',stdio:['ignore','pipe','pipe']});
    const old=inspect(path,previous), current=findings.filter(f=>f.file===path);
    for (const rule of new Set(current.map(f=>f.rule))) {
      const before=old.filter(f=>f.rule===rule).length, after=current.filter(f=>f.rule===rule);
      if(after.length>before) regressions.push(...after.slice(before));
    }
  }
} catch (error) {
  changeDetection = 'unavailable';
  changeDetectionError = error.message;
}
const newCritical = findings.filter(f=>f.severity==='critical');
const problems = [];

function requireInvariant(path, pattern, label) {
  if (!pattern.test(readFileSync(join(repo, path), 'utf8'))) problems.push(label);
}
requireInvariant('frontend/index.html', /name="viewport"[^>]*initial-scale=1(?:\.0)?[^>]*>/i, 'viewport keeps browser zoom');
requireInvariant('frontend/src/App.tsx', /enhanced && <SkipToContent\s*\/>/, 'all routes mount skip navigation');
requireInvariant('frontend/src/appearance/store.ts', /interfaceGuidelines:\s*false/, 'enhanced interface defaults off');
requireInvariant('frontend/src/styles/webInterfaceGuidelines.css', /:root\[data-interface-guidelines="enabled"\]/, 'guideline presentation is opt-in');
requireInvariant('frontend/src/main.tsx', /import '\.\/styles\/webInterfaceGuidelines\.css'/, 'cross-app styles are installed');
requireInvariant('frontend/src/styles/webInterfaceGuidelines.css', /:focus-visible/, 'keyboard focus has a visible treatment');
requireInvariant('frontend/src/styles/webInterfaceGuidelines.css', /font-size:\s*max\(16px/, 'mobile text inputs are at least 16px');
requireInvariant('frontend/src/styles/performanceOverrides.css', /prefers-reduced-motion:\s*reduce/, 'reduced-motion support remains installed');
requireInvariant('frontend/src/components/auth/LoginGate.tsx', /name=\{enhanced \? "username"[\s\S]*?autoComplete="username"/, 'username is labelled for autofill');
const html = readFileSync(join(frontend, 'index.html'), 'utf8');
if (/user-scalable\s*=\s*no|maximum-scale\s*=\s*1(?:\.0)?(?:\s|,|"|$)/i.test(html)) problems.push('viewport disables user zoom');
if (changeDetection === 'unavailable') problems.push('cannot determine GitHub PR merge base');

const report = {
  source: 'https://github.com/vercel-labs/web-interface-guidelines',
  scope: 'frontend/src and frontend/index.html',
  status: problems.length || newCritical.length || regressions.length ? 'fail' : 'incremental-pass',
  note: 'Not full WCAG or all-page compliance certification. Review findings and perform real-device testing.',
  scannedFiles: files.length, changedFiles: changed, changeDetection, changeDetectionError, regressions,
  counts: Object.fromEntries([...new Set([...patterns.map(rule=>rule.id),...findings.map(f=>f.rule)])].map(rule => [rule, findings.filter(f => f.rule === rule).length])),
  criticalFindings: newCritical, invariantFailures: problems, findings,
};
mkdirSync(outDir, { recursive: true });
writeFileSync(join(outDir, 'web-interface-guidelines.json'), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify({
  status: report.status, scannedFiles: report.scannedFiles,
  counts: report.counts, changedFiles: changed.length,
  criticalFindings: newCritical.length,
  invariantFailures: problems,
  regressions,
  report: relative(repo,join(outDir,'web-interface-guidelines.json')),
}, null, 2));
if (problems.length || newCritical.length || regressions.length) process.exitCode = 1;
