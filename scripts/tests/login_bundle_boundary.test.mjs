import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,readdirSync} from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const login=readFileSync(path.join(root,'frontend/public/login.html'),'utf8');
const gateway=readFileSync(path.join(root,'scripts/serve_frontend.mjs'),'utf8');

test('public login document never imports workspace bundles, app bootstrap, dev scripts or source maps',()=>{
 assert.match(login,/id="password-form"/);
 assert.match(login,/id="mfa-form"/);
 assert.match(login,/id="recovery"/);
 for(const excluded of [/\/assets\//,/\/src\/main/,/sterling-changelog\.json/,/sterling-build\.json/,/\/sw\.js/,/\.map(?:["'?]|$)/]) {
  assert.doesNotMatch(login,excluded);
 }
 assert.match(login,/<script src="\/login-qr\.js"/);
});

test('production gateway enforces authenticated static delivery, no-store, no source maps',()=>{
 assert.match(gateway,/verifiedNavigation\(req,backend\)/);
 assert.match(gateway,/private, no-store/);
 assert.match(gateway,/const publicFile = pathname === '\/login-qr\.js'/);
 assert.match(gateway,/\.map/);
});

test('public login has only accessible icon presentation controls, not About/Help header links',()=>{
  assert.doesNotMatch(login,/<nav class="login-info"/);
  assert.match(login,/<button[^>]*data-login-choice="classic"[^>]*aria-label="Classic design"[^>]*>\s*<svg\b/);
  assert.match(login,/<button[^>]*data-login-choice="experience"[^>]*aria-label="New design"[^>]*>\s*<svg\b/);
  assert.match(login,/<div class="login-presentation-choice" role="group" aria-label="Choose login design">/);
  assert.match(login,/const key='sterling\.login\.presentation\.v1'/);
  assert.match(login,/id="password-form"/);
  assert.match(login,/id="mfa-form"/);
});

test('generated login artifacts contain no private entrypoint or source maps',()=>{
 const dist=path.join(root,'frontend/dist');
 const html=readFileSync(path.join(dist,'login.html'),'utf8');
 assert.match(html,/id="password-form"/);
 assert.doesNotMatch(html,/\/assets\/|\/src\/main/);
 const files=readdirSync(path.join(dist,'assets'));
 assert.ok(files.length>0);
 assert.ok(files.every(file=>!file.endsWith('.map')),'do not publish frontend source maps');
});
