import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const frontend = new URL('../../', import.meta.url);
const read = (path) => readFileSync(new URL(path, frontend), 'utf8');

test('SterlingHQ web presentation retains installation and security identity', () => {
  const html = read('index.html');
  const login = read('public/login.html');
  const manifest = JSON.parse(read('public/manifest.json'));
  const worker = read('public/sw.js');
  assert.match(html, /<title>SterlingHQ<\/title>/);
  assert.match(html, /apple-mobile-web-app-title" content="SterlingHQ"/);
  assert.match(login, /<title>Sign in \| SterlingHQ<\/title>/);
  assert.match(login, /class="brand">STERLINGHQ<\/div>/);
  assert.match(login, /sterling\.auth\.refresh/);
  assert.equal(manifest.name, 'SterlingHQ');
  assert.equal(manifest.short_name, 'SterlingHQ');
  assert.equal(manifest.id, '/');
  assert.equal(manifest.scope, '/');
  assert.equal(manifest.start_url, '/');
  assert.ok(manifest.icons.every(icon => icon.src.startsWith('/icons/sterling-')));
  assert.match(worker, /SterlingHQ notification/);
  const theme = read('src/appearance/catalog.ts');
  assert.match(theme, /name\.replace\(\/\^Sterling\\b\//);
});
