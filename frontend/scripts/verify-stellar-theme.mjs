#!/usr/bin/env node
/**
 * Zero-dependency source gate for the original Stellar theme.
 * Complements, but does not replace, tsc, Vitest, rendered Playwright and media QA.
 * Usage (from repository root): node frontend/scripts/verify-stellar-theme.mjs
 */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path) => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const theme = read('src/styles/stellarTheme.ts');
const css = read('src/styles/stellar.css');
const magic = read('src/styles/magicTheme.ts');
const catalog = read('src/appearance/catalog.ts');
const store = read('src/appearance/store.ts');
const media = read('public/media/color-scheme.css');
const receiver = read('public/media/color-scheme.js');
const native = read('../mobile/src/styles/theme.ts');
const chart = read('src/components/kite/InstrumentPane.tsx');
const gui = read('src/components/kite/ThemeToggle.tsx');
const account = read('src/components/AccountMenu.tsx');

const extract = (pattern, label) => {
  const result = theme.match(pattern);
  assert.ok(result, 'Missing ' + label + ' token dictionary');
  return Object.fromEntries(
    Array.from(result[1].matchAll(/^\s*'([a-z0-9-]+)':\s*'(#[a-f0-9]{6})'/gim), m => [m[1], m[2]]),
  );
};
const light = extract(/const light\s*=\s*\{([\s\S]*?)\}\s+as const;/, 'light');
const dark = extract(/const dark:\s*StellarTokens\s*=\s*\{([\s\S]*?)\};/, 'dark');
assert.ok(Object.keys(light).length >= 20, 'Light dictionary is incomplete');
assert.deepEqual(Object.keys(light).sort(), Object.keys(dark).sort(), 'Light/dark role mismatch');
// Stellar imports the neutral KITE aliases from Magic. A change to that shared
// dictionary must never introduce an undefined or non-neutral Stellar role.
const neutralRoles = magic.match(/export const MAGIC_NEUTRAL_ROLES:[\s\S]*?=\s*\{([\s\S]*?)\};/);
assert.ok(neutralRoles, 'Shared neutral role mapping missing');
const roleValues = [...neutralRoles[1].matchAll(/:\s*'([a-z0-9-]+)'/g)].map(match => match[1]);
assert.ok(roleValues.length >= 30, 'Shared neutral role mapping unexpectedly shrank');
for (const role of roleValues) {
  assert.ok(light[role] && dark[role], 'Undefined Stellar neutral role: ' + role);
}

const luminance = (color) => {
  const ch = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255)
    .map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
  return .2126 * ch[0] + .7152 * ch[1] + .0722 * ch[2];
};
const contrast = (a, b) => {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
};
for (const [variant, tokens] of [['Stellar', light], ['Stellar Dark', dark]]) {
  for (const fg of ['text-primary', 'text-secondary', 'text-tertiary', 'text-muted', 'text-disabled']) {
    for (const bg of ['bg-base', 'bg-card', 'bg-subtle']) {
      assert.ok(contrast(tokens[fg], tokens[bg]) >= 4.5,
        variant + ': ' + fg + '/' + bg + ' below 4.5:1');
    }
  }
  assert.ok(contrast(tokens['accent-primary'], tokens['text-inverse']) >= 4.5,
    variant + ': action text below 4.5:1');
}

for (const [id, name] of [['stellar', 'Stellar'], ['stellar-dark', 'Stellar Dark']]) {
  const re = new RegExp('\\["' + name + '",\\s*"Sterling"', 'g');
  assert.equal([...catalog.matchAll(re)].length, 1, 'Expected one catalog entry for ' + id);
  assert.ok(gui.includes("preset==='" + id + "'"), 'Kite menu missing ' + id);
  assert.ok(account.includes("['" + id + "'"), 'Account menu missing ' + id);
  assert.ok(media.includes('[data-material="' + id + '"]'), 'Media styles missing ' + id);
  assert.ok(theme.includes('data-appearance=\\"' + id + '\\"') ||
            theme.includes('data-appearance="' + id + '"') ||
            theme.includes("variant('" + id + "'"),
    'Theme CSS generator missing ' + id);
}
assert.ok(store.includes('isStellarPreset(p?.id)'), 'Semantic preset gate missing');
assert.ok(chart.includes('stellarChartColors(preset, isDark)'), 'Chart neutral mapping missing');
assert.ok(receiver.includes('stellar(?:-dark)?'), 'Media receiver allowlist missing Stellar');
assert.ok(!media.includes('html[data-material^="hallmark-"]'), 'Retired Hallmark material must not return');
const stellarMedia = media.split('/* Stellar media material')[1];
assert.ok(stellarMedia, 'Stellar player material CSS scope missing');
for (const inputType of ['range','checkbox','radio','color','file','image','submit','button','reset','hidden']) {
  assert.ok(stellarMedia.includes(':not([type="' + inputType + '"])'),
    'Stellar styling must exclude native media input type: ' + inputType);
}
assert.ok(!stellarMedia.includes(':is(input,select,textarea)'),
  'Stellar styling must not force blanket styling on media inputs');
const webInputs = css.split(':is(input:not([type="checkbox"])')[1]?.split('}')[0];
assert.ok(webInputs, 'Stellar web text-field selector missing');
for (const inputType of ['file','image','submit','button','reset','hidden']) {
  assert.ok(webInputs.includes(':not([type="' + inputType + '"])'),
    'Stellar web styles must exclude native action input type: ' + inputType);
}
assert.ok(!media.includes('html:is([data-material^="hallmark-"],[data-material="stellar"]'),
  'Stellar must not inherit Hallmark blanket icon and artwork-caption overrides');
assert.ok(!/@(?:import|font-face)\b|url\s*\(/i.test(css),
  'Stellar theme must not load outside branding or font assets');
assert.ok(!/investology|mrchartist/i.test(theme + css), 'Proprietary reference brand in Stellar source');
assert.ok(!/['"]--(?:accent|k-on-accent|k-green|k-red|sdl-market-up|sdl-market-down)['"]\s*:/.test(theme),
  'Protected financial or Kite action tokens must not be aliased');
const aliasScope = theme.slice(theme.indexOf('function aliases('), theme.indexOf('export const STELLAR_CHROME_ACTION'));
assert.ok(!aliasScope.includes("'--sdl-text-on-accent':"),
  'Cross-workspace SDL button foreground must not be overridden by global Stellar roles');
assert.ok(theme.includes("'--sdl-text-on-accent': 'var(--k-on-accent)'"),
  'Home/Admin bronze action fill must have its paired inverse foreground');
assert.ok(css.includes(':is(.appearance-settings,.account-menu) :is(input[type="checkbox"],input[type="radio"],input[type="range"])'),
  'Decorative control accent must be scoped to appearance UI only');
assert.ok(!css.includes('input[type="range"],progress'),
  'Financial progress meters and playback controls must retain semantic colors');
assert.ok(native.includes("mode==='stellar'?stellarColors"), 'Native light variant missing');
assert.ok(native.includes("mode==='stellar-dark'?stellarDarkColors"), 'Native dark variant missing');
assert.equal((css.match(/\{/g) || []).length, (css.match(/\}/g) || []).length,
  'Stellar stylesheet has unbalanced blocks');
console.log('Stellar source guard: PASS (token parity, all surface/text contrasts, protected market semantics, selectors, media, native).');
console.log('Not a substitute for build, Vitest, Playwright or real media playback QA.');
