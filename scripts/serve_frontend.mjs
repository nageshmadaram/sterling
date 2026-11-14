// Production assets and API/WebSocket proxy share one loopback origin.
import http from 'node:http';
import {randomBytes} from 'node:crypto';
import net from 'node:net';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {publicStaticFile} from './public_static_asset.mjs';

// All public origins and localhost:5180 read this ONE atomic committed build.
 // The symlink target may change without restarting the Node gateway/tunnels.
const gatewayDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const root = path.resolve(process.env.STERLING_STATIC_ROOT ||
  path.join(gatewayDir, 'frontend/dist'));
const port = Number(process.env.STERLING_WEB_PORT || 5180);
const backend = new URL(process.env.STERLING_API_TARGET || 'http://127.0.0.1:8000');
if (!['127.0.0.1', 'localhost'].includes(backend.hostname) || backend.protocol !== 'http:') throw new Error('Backend must be loopback HTTP');
const releaseFile = process.env.STERLING_RELEASE_MANIFEST ||
  path.join(gatewayDir, '.runtime/stack/published.json');
function servedReleaseHealth() {
  // Production serves the atomically swapped symlink. Its target, not the
  // separately-written manifest, is the only valid published-release identity.
  // A broken or redirected symlink must never fall back to stale metadata.
  let linked;
  try { linked = fs.lstatSync(root).isSymbolicLink(); }
  catch { return {ready:false, release_commit:null}; }
  if (linked) {
    try {
      const actual = fs.realpathSync(root);
      const sha = path.basename(actual);
      const ownReleases = path.join(path.dirname(root), 'releases');
      if (path.dirname(actual) === ownReleases &&
          /^[a-f0-9]{40,64}$/.test(sha) &&
          fs.statSync(path.join(actual,'index.html')).isFile()) {
        return {ready:true, release_commit:sha};
      }
    } catch { /* Broken or incomplete release is unavailable. */ }
    return {ready:false, release_commit:null};
  }
  // Backward compatibility for ordinary static dist folders used in dev/tests.
  const ready = fs.existsSync(path.join(root,'index.html'));
  if (!ready) return {ready:false, release_commit:null};
  try {
    const ownManifest=path.join(root,'sterling-build.json');
    const value = JSON.parse(fs.readFileSync(fs.existsSync(ownManifest)?ownManifest:releaseFile, 'utf8'));
    const sha = /^[a-f0-9]{40,64}$/.test(value.sha) ? value.sha : null;
    return {ready:true, release_commit:sha};
  } catch { return {ready:true, release_commit:null}; }
}
const isApi = p => /^\/(api(?:\/|$)|tma(?:\/|$)|health(?:\/|$)|healthz(?:\/|$))/.test(p);
const mime = {'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.ico':'image/x-icon','.woff':'font/woff','.woff2':'font/woff2','.json':'application/json','.webp':'image/webp','.webm':'video/webm'};
// The supervisor owns this 0600 state file. Only the Cloudflare tunnel is trusted.
const stackStatusFile = process.env.STERLING_STACK_STATUS_FILE ||
  path.join(gatewayDir, '.runtime/stack/status.json');
function proxyHeaders(req) {
  const headers = {...req.headers};
  // Preserve the public host for the backend's remote-auth boundary; never
  // accept arbitrary caller-supplied forwarding identity or scheme.
  delete headers['x-user-id'];
  delete headers['x-sterling-client-ip'];
  delete headers['x-sterling-client-country'];
  delete headers['x-forwarded-for'];
  delete headers['x-forwarded-host'];
  delete headers['x-forwarded-proto'];
  headers['x-forwarded-host'] = req.headers.host;
  let publicCloudflare = false;
  try { const state = JSON.parse(fs.readFileSync(stackStatusFile,'utf8')); publicCloudflare = new URL(state.cloudflare_url || '').host === req.headers.host && Number(state.children?.cloudflare) > 1; } catch {}
  const candidate = publicCloudflare ? req.headers['cf-connecting-ip'] : req.socket.remoteAddress;
  if (typeof candidate === 'string' && net.isIP(candidate)) headers['x-sterling-client-ip'] = candidate;
  const country = req.headers['cf-ipcountry'];
  if (publicCloudflare && typeof country === 'string' && /^[A-Z]{2}$/.test(country)) headers['x-sterling-client-country'] = country;
  headers['x-forwarded-proto'] =
    publicCloudflare && req.headers['cf-visitor']?.includes('https')
      ? 'https' : 'http';
  return headers;
}
// Generic public shell contains no account data. Retain it during backend restarts
// so availability monitoring cannot confuse a broker/API outage with a dead tunnel.
const shellFile = process.env.STERLING_TMA_SHELL_CACHE || path.join(gatewayDir, '.runtime/stack/mini-app-shell.json');
function cachedDesk(res) {
  try {
    const shell = JSON.parse(fs.readFileSync(shellFile, 'utf8'));
    if (!shell.html.includes('Telegram Mini App')) return false;
    res.writeHead(200, { ...shell.headers, 'cache-control': 'no-store' });
    res.end(shell.html); return true;
  } catch { return false; }
}
// Public TLS terminates at the named Cloudflare tunnel. Browsers honor HSTS
// only when received over HTTPS; this header does not impose TLS on local
// 127.0.0.1 developer traffic. Do not includeSubDomains/preload until all
// first-party subdomains and recovery access are independently audited.
const securityHeaders = {
  'Strict-Transport-Security': 'max-age=31536000',
};
const documentPermissionsPolicy =
  'camera=(), microphone=(), geolocation=(), payment=(), usb=()';

const server = http.createServer((req,res) => {
  // Covers frontend static, release health, redirects, API proxy responses and
  // gateway-generated errors without altering upstream CSP/media framing.
  res.setHeader('Strict-Transport-Security', securityHeaders['Strict-Transport-Security']);
  const pathname = new URL(req.url,'http://localhost').pathname;
  if (pathname === '/__sterling_web_health') {
    res.writeHead(200,{
      'Content-Type':'application/json','Cache-Control':'no-store',
      'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
      'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    });
    res.end(JSON.stringify({service:'sterling-web', ...servedReleaseHealth()})); return;
  }
  if (['/tma/','/api/v1/tma/'].includes(pathname)) { res.writeHead(302, {Location:pathname.slice(0,-1), 'Cache-Control':'no-store'}); res.end(); return; }
  if (isApi(pathname)) {
    // MFA challenges are the second half of sign-in: no ordinary bearer token
    // exists until a short-lived, signed challenge passes FastAPI validation.
    // Permit only these exact endpoints and verbs through the gateway; the
    // backend still validates challenge signature, expiry, replay and rate limit.
    const mfaChallenge = ['POST','OPTIONS'].includes(req.method) &&
      /^\/api\/v1\/auth\/mfa\/(?:enroll\/(?:start|confirm)|verify)$/.test(pathname);
    const anonymous = mfaChallenge || /^\/api\/v1\/auth\/(login|refresh|telegram)$/.test(pathname) || pathname === '/api/v1/kite/callback' || ['/tma','/api/v1/tma','/tma/operator'].includes(pathname) || /^\/health/.test(pathname);
    const mediaDocument = /^\/api\/v1\/media\/(tv|radio)\/document$/.test(pathname) && ['GET','HEAD'].includes(req.method);
    const miniAuth = /^\/(api\/v1\/)?tma\//.test(pathname) && req.headers['x-telegram-init-data'];
    if (!anonymous && !miniAuth && !mediaDocument && !req.headers.authorization?.startsWith('Bearer ')) {
      if(req.method === 'GET' && req.headers.accept?.includes('text/html')) {res.writeHead(302,{Location:'/tma','Cache-Control':'no-store'});res.end();return;}
      res.writeHead(401,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end('{"detail":"Sign in to Sterling or open the desk from Telegram."}');return;
    }
    const deskShell = req.method === 'GET' && ['/tma', '/api/v1/tma'].includes(pathname);
    const upstream = http.request({hostname:backend.hostname,port:backend.port || 80,path:req.url,method:req.method,headers:proxyHeaders(req)}, response => {
      if (deskShell && response.statusCode >= 500 && cachedDesk(res)) { response.resume(); return; }
      if (deskShell && response.statusCode === 200) {
        const parts = []; let length = 0;
        response.on('data', part => { length += part.length; if (length <= 2_000_000) parts.push(part); });
        response.on('end', () => {
          if (length > 2_000_000) return;
          const html = Buffer.concat(parts).toString('utf8');
          if (!html.includes('Telegram Mini App')) return;
          const headers = Object.fromEntries(Object.entries(response.headers).filter(([key]) => ['content-type', 'content-security-policy', 'x-content-type-options', 'referrer-policy'].includes(key)));
          try { fs.writeFileSync(shellFile + '.tmp', JSON.stringify({html, headers}), { mode: 0o600 }); fs.renameSync(shellFile + '.tmp', shellFile); } catch {}
        });
      }
      res.writeHead(response.statusCode,response.headers); response.pipe(res);
    });
    upstream.on('error',()=>{ if (deskShell && !res.headersSent && cachedDesk(res)) return; if (!res.headersSent) res.writeHead(503,{'Content-Type':'application/json','Cache-Control':'no-store'}); res.end('{"detail":"Sterling backend is reconnecting. Try again shortly."}'); });
    req.on('aborted',()=>upstream.destroy()); req.pipe(upstream); return;
  }
  if (!['GET','HEAD'].includes(req.method)) {res.writeHead(405);res.end();return;}
  // Do not serve an unmanaged static symlink even when a stale manifest says
  // an old release was ready. Keep API/proxy endpoints independent.
  const {ready:releaseReady, release_commit:servedRelease} = servedReleaseHealth();
  if (!releaseReady) {
    res.writeHead(503, {'Cache-Control':'no-store','Content-Type':'text/plain'});
    res.end('Frontend release unavailable'); return;
  }
  // All TV entry paths must resolve to the dedicated, opaque-origin
  // multimedia document. Never fall back to the trading SPA for /tv.
  if (['/tv/','/radio/'].includes(pathname)) {
    const media = pathname.startsWith('/radio') ? 'radio' : 'tv';
    res.writeHead(302, {'Location':'/'+media,'Cache-Control':'no-store',
      'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'});
    res.end(); return;
  }
  let decoded;
  try {decoded=decodeURIComponent(pathname);} catch {res.writeHead(400);res.end();return;}
  const target = path.resolve(root,'.'+decoded);
  if (!target.startsWith(root+path.sep) && target !== root) {res.writeHead(404);res.end();return;}
  const relative = path.relative(root, target).split(path.sep).join('/');
  if (/(?:^|\/)(?:tv|radio)\/.*\.html$/i.test(relative)) {
    res.writeHead(410, {'Cache-Control':'no-store','Content-Type':'text/plain'});
    res.end('Open this player from the Sterling launcher.'); return;
  }
  // Existing hidden files were previously exposed because the old hidden
  // path check only applied to *missing* assets. Never serve dotfiles or let
  // nested public-file symlinks escape the active immutable frontend release.
  const file = publicStaticFile(root,pathname);
  if (!file) {
    res.writeHead(404,{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
    res.end(); return;
  }
  const nonce = randomBytes(18).toString('base64');
  const tradingCsp = `default-src 'self'; script-src 'self' 'nonce-${nonce}'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'self' https://*.telegram.org https://telegram.org https://t.me; base-uri 'self'; form-action 'self'`;
  res.writeHead(200,{'Content-Type':mime[path.extname(file)] || 'application/octet-stream',
    // Root-level version and changelog JSON are mutable with the published
    // symlink. Browser/CDN caching them for an hour can display the previous
    // release after a safe automatic promotion. Fingerprinted JS/CSS assets
    // retain cacheability; app shell and release metadata never do.
    'Cache-Control':file.endsWith('index.html') ||
      /^\/(?:sterling-build|sterling-changelog)\.json$/.test(decoded)
      ? 'no-store'
      : (decoded.startsWith('/media/') || /^\/(tv|radio)\/.*\.css$/.test(decoded))
        // Player assets are not fingerprinted. The media document tags them
        // with the launching UI release (?v=<sha>); only a tag equal to the
        // release served right now may skip revalidation.
        ? (servedRelease && new URL(req.url,'http://localhost').searchParams.get('v') === servedRelease
          ? 'public, max-age=31536000, immutable'
          : 'no-cache')
        : decoded.startsWith('/assets/')
          ? 'public, max-age=31536000, immutable'
          : 'public, max-age=3600, must-revalidate',
    'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
    'Permissions-Policy':documentPermissionsPolicy,
    'Content-Security-Policy':tradingCsp});
  if (req.method==='HEAD') {res.end();return;}
  if (file.endsWith('.html')) {res.end(fs.readFileSync(file,'utf8').replace(/<script\b/g,`<script nonce="${nonce}"`));return;}
  fs.createReadStream(file).on('error',()=>res.destroy()).pipe(res);
});
server.on('upgrade',(req,socket,head) => {
  if (!isApi(new URL(req.url,'http://localhost').pathname)) {socket.destroy();return;}
  const upstream=net.connect(Number(backend.port || 80),backend.hostname,()=>{
    const headers=proxyHeaders(req);
    upstream.write(`${req.method} ${req.url} HTTP/${req.httpVersion}\r\n${Object.entries(headers).map(([k,v])=>`${k}: ${v}`).join('\r\n')}\r\n\r\n`);
    if (head.length) upstream.write(head);
    upstream.pipe(socket);socket.pipe(upstream);
  });
  upstream.on('error',()=>socket.destroy());socket.on('error',()=>upstream.destroy());socket.on('close',()=>upstream.destroy());
});
server.listen(port,'127.0.0.1',()=>console.log(`Sterling web ready on http://127.0.0.1:${port}`));
// Existing Kite developer apps often retain the former Vite callback port.
// Keep that loopback callback reachable without exposing another app/API origin.
const callbackPort = Number(process.env.STERLING_CALLBACK_PORT ?? 5173);
const callbackServers = [];
if (Number.isInteger(callbackPort) && callbackPort > 0 && callbackPort <= 65535 && callbackPort !== port) {
  for (const host of ['127.0.0.1', '::1']) {
    const callback = http.createServer((req, res) => {
      const incoming = new URL(req.url, 'http://localhost');
      const headers = {'Cache-Control':'no-store', 'Referrer-Policy':'no-referrer', 'X-Content-Type-Options':'nosniff'};
      if (req.method !== 'GET' || incoming.pathname !== '/api/v1/kite/callback') {
        res.writeHead(404, headers); res.end(); return;
      }
      res.writeHead(302, {...headers, Location:`http://127.0.0.1:${port}/api/v1/kite/callback${incoming.search}`});
      res.end();
    });
    callback.on('error', error => console.warn(`Kite callback listener ${host}:${callbackPort}: ${error.code}`));
    callback.listen(callbackPort, host);
    callbackServers.push(callback);
  }
}
for (const sig of ['SIGINT','SIGTERM']) process.on(sig,()=>{
  for (const callback of callbackServers) if (callback.listening) callback.close();
  server.close(()=>process.exit(0));
});
