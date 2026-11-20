/** Regression check for the exact customer-facing SterlingHQ brand casing. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const frontend = new URL('../../', import.meta.url);
const read = (path) => readFileSync(new URL(path, frontend), 'utf8');

const wordmarks = [
  ['public/login.html', '<div class="brand">SterlingHQ</div>'],
  ['src/components/auth/SterlingPublicFrame.tsx', '>SterlingHQ</a>'],
  ['src/pages/SimpleTerminal.tsx', '<span className="sterling-brand-text">SterlingHQ</span>'],
  ['src/pages/WorkspaceRouter.tsx', '<span className="sterling-brand-text">SterlingHQ</span>'],
  ['src/components/stellar/StellarAppShell.tsx', "<strong>{'SterlingHQ'}</strong>"],
  ['src/components/stellar/StellarRail.tsx', '<strong>SterlingHQ</strong>'],
  ['src/components/stellar/StellarHome.tsx', 'SterlingHQ / Workspaces'],
  ['src/components/stellar/StellarHub.tsx', 'Your SterlingHQ experience'],
  ['src/pages/Administration.tsx', 'SterlingHQ · Administrator'],
];

test('all primary frontend brand wordmarks render exact mixed-case SterlingHQ', () => {
  for (const [path, expected] of wordmarks) {
    const source = read(path);
    assert.ok(source.includes(expected), path + ' is missing exact brand label');
    assert.doesNotMatch(source, />STERLING(?:HQ)?(?:\s|<)/, path + ' contains an uppercase brand');
  }
});

test('public title, installed PWA name and theme labels use SterlingHQ', () => {
  const html = read('index.html');
  const login = read('public/login.html');
  const manifest = JSON.parse(read('public/manifest.json'));
  assert.match(html, /<title>SterlingHQ<\/title>/);
  assert.match(login, /<title>Sign in \| SterlingHQ<\/title>/);
  assert.equal(manifest.name, 'SterlingHQ');
  assert.equal(manifest.short_name, 'SterlingHQ');
  assert.match(read('src/components/kite/ThemeToggle.tsx'), /'SterlingHQ Control'/);
  assert.match(read('src/appearance/catalog.ts'), /family: family === 'Sterling' \? 'SterlingHQ'/);
});

test('brand changes do not rename authentication, PWA or theme identifiers', () => {
  const login = read('public/login.html');
  const manifest = JSON.parse(read('public/manifest.json'));
  const themes = read('src/components/kite/ThemeToggle.tsx');
  assert.match(login, /sterling\.auth\.refresh/);
  assert.equal(manifest.id, '/');
  assert.equal(manifest.start_url, '/');
  assert.match(themes, /'sterling-control'/);
  assert.match(themes, /'sterling-control-dark'/);
});
