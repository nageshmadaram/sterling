// Production assets and API/WebSocket proxy share one loopback origin.
import http from 'node:http';
import {randomBytes} from 'node:crypto';
import net from 'node:net';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {publicStaticFile} from './public_static_asset.mjs';
import {inlineMediaDocumentAssets} from './media_document_assets.mjs';
import {verifiedNavigation, newNavigationCookie, clearedNavigationCookie} from './navigation_session.mjs';
import {initializeReleaseProbeKey, authorizedReleaseProbe} from './release_probe_auth.mjs';
const releaseProbeKey = initializeReleaseProbeKey();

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
  // The document-only JWT must not leak into backend API cookies or logs.
  // Media cookies retain their own independently validated scopes.
  if (typeof headers.cookie === 'string') {
    const kept=headers.cookie.split(';').map(value=>value.trim())
      .filter(value=>value && !value.startsWith('sterling_nav_v1='));
    if(kept.length)headers.cookie=kept.join('; ');
    else delete headers.cookie;
  }
  delete headers['x-sterling-release-probe'];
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
  if (pathname === '/__sterling_nav_logout') {
    if (req.method !== 'POST') {res.writeHead(405,{'Cache-Control':'no-store'});res.end();return;}
    res.writeHead(204, {'Set-Cookie':clearedNavigationCookie(req.headers.host),
      'Clear-Site-Data':'"cache"','Cache-Control':'no-store'});
    res.end();return;
  }
  if (pathname === '/__sterling_web_health') {
    res.writeHead(200,{
      'Content-Type':'application/json','Cache-Control':'no-store',
      'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
      'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    });
    // Loopback supervisor retains exact release identity for publication gates.
    // A public health request receives only minimal liveness/readiness data.
    const localHost = /^(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/i.test(req.headers.host || '') &&
      ['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket.remoteAddress);
    const proven = authorizedReleaseProbe(req,pathname,releaseProbeKey);
    const value=servedReleaseHealth();
    res.end(JSON.stringify({service:'sterling-web',ready:value.ready,
      ...(localHost || proven ? {release_commit:value.release_commit} : {})})); return;
  }
  if (['/tma/','/api/v1/tma/'].includes(pathname)) { res.writeHead(302, {Location:pathname.slice(0,-1), 'Cache-Control':'no-store'}); res.end(); return; }
  // The Telegram shell and operator page are app documents, not public login
  // forms. A valid signed Telegram sign-in still begins at /login?telegram=1.
  // Public liveness is intentionally minimal: no environment, broker flags,
  // version, exchange configuration, uptime or deployment details.
  if (pathname === '/health' && ['GET','HEAD'].includes(req.method)) {
    const probe=http.request({hostname:backend.hostname,port:backend.port||80,
      path:'/health',method:'GET'},upstream=>{
      upstream.resume();
      const ok=upstream.statusCode===200;
      res.writeHead(ok?200:503,{'Cache-Control':'no-store',
        'Content-Type':'application/json','X-Content-Type-Options':'nosniff'});
      res.end(req.method==='HEAD'?'':JSON.stringify({status:ok?'ok':'unavailable'}));
    });
    probe.setTimeout(2500,()=>probe.destroy());
    probe.on('error',()=>{
      if(!res.headersSent){res.writeHead(503,{'Cache-Control':'no-store'});res.end();}
    });
    probe.end();return;
  }
  if (pathname.startsWith('/health/') && !/^(?:localhost|127\.0\.0\.1)(?::\d+)?$/i.test(req.headers.host||'')) {
    res.writeHead(404,{'Cache-Control':'no-store'});res.end();return;
  }
  if (isApi(pathname)) {
    const shellPage = ['GET','HEAD'].includes(req.method) && ['/tma','/api/v1/tma','/tma/operator'].includes(pathname);
    if (shellPage) {
      // Avoid re-entering this handler; keep the existing proxy path unchanged
      // by preparing the asynchronous validation as a promise and forwarding
      // only after it has resolved.
      void verifiedNavigation(req,backend).then(allowed=>{
        if (!allowed) {
          res.writeHead(302,{'Location':'/login?telegram=1&next='+encodeURIComponent(pathname),
            'Cache-Control':'no-store'}); res.end();return;
        }
        forwardApi();
      });
      return;
    }
    forwardApi();
    return;
  }
  function forwardApi() {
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
      // Only completed MFA, verified refresh or session renewal may establish
      // the HttpOnly document-navigation cookie. Password-only and Telegram
      // challenge responses deliberately cannot establish an app session.
      const issuesTokens = req.method === 'POST' &&
        /^\/api\/v1\/auth\/(?:mfa\/(?:verify|enroll\/confirm)|refresh|remember)$/.test(pathname);
      const logsOut = req.method === 'POST' && pathname === '/api/v1/auth/logout';
      if (logsOut && response.statusCode < 500) {
        res.writeHead(response.statusCode, {...response.headers,
          'set-cookie':clearedNavigationCookie(req.headers.host),
          'clear-site-data':'"cache"', 'cache-control':'no-store'});
        response.pipe(res);return;
      }
      if (issuesTokens && response.statusCode >= 200 && response.statusCode < 300) {
        let size=0;const chunks=[];
        response.on('data', chunk=>{
          size+=chunk.length;
          if (size <= 65536) chunks.push(chunk);
          else response.destroy();
        });
        response.on('error',()=>{
          if(!res.headersSent)res.writeHead(502,{'Cache-Control':'no-store'});
          res.end();
        });
        response.on('end',()=>{
          if(size>65536)return;
          const body=Buffer.concat(chunks);
          let token;
          try {
            const data=JSON.parse(body.toString('utf8'));
            token=pathname.endsWith('/enroll/confirm')?data.session?.access_token:data.access_token;
          } catch {}
          const cookie=newNavigationCookie(token,req.headers.host);
          res.writeHead(response.statusCode, {...response.headers,
            'cache-control':'no-store',...(cookie?{'set-cookie':cookie}:{})});
          res.end(body);
        });
        return;
      }
      if (mediaDocument && response.statusCode === 200 && req.method === 'GET') {
        // The backend has already validated the finite, feature-bound media
        // cookie and rendered a nonce-protected opaque-origin player document.
        // Static assets from that same immutable frontend release are embedded
        // here, so the sandbox never needs the parent's navigation cookie.
        const contentType = String(response.headers['content-type'] || '');
        const csp = String(response.headers['content-security-policy'] || '');
        const nonce = csp.match(/script-src[^;]*'nonce-([^']+)'/)?.[1];
        const chunks=[];let length=0;let failed=false;
        response.on('data',chunk=>{
          length+=chunk.length;
          if(length>3*1024*1024){failed=true;response.destroy();}
          else chunks.push(chunk);
        });
        response.on('error',()=>{if(!res.headersSent){
          res.writeHead(502,{'Cache-Control':'no-store'});res.end();
        }});
        response.on('end',()=>{
          if(failed || !contentType.includes('text/html') ||
             !nonce || (response.headers['content-encoding'] &&
                         response.headers['content-encoding']!=='identity')) {
            res.writeHead(502,{'Cache-Control':'no-store'});res.end();return;
          }
          try {
            const served=servedReleaseHealth();
            if(!served.ready || !served.release_commit)
              throw new Error('Unavailable release identity');
            const doc=inlineMediaDocumentAssets(
              Buffer.concat(chunks).toString('utf8'),root,served.release_commit,nonce);
            const headers={...response.headers,'cache-control':'private, no-store',
              'x-content-type-options':'nosniff'};
            delete headers['content-length'];delete headers['content-encoding'];
            delete headers['etag'];
            res.writeHead(200,headers);res.end(doc);
          } catch {
            // Do not fall back to a partly rendered, unauthenticated player.
            res.writeHead(503,{'Cache-Control':'no-store',
              'Content-Type':'text/plain; charset=utf-8',
              'X-Content-Type-Options':'nosniff'});
            res.end('Media assets unavailable. Reopen this workspace.');
          }
        });
        return;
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
  // Public login has its own inert HTML and QR code implementation.
  // Never send the private SPA index, source maps, manifests, media or chunks
  // before /auth/me verifies the navigation session. Only the public login
  // document, its QR helper and the harmless favicon are exempt.
  if (pathname === '/login.html') {
    res.writeHead(302,{'Location':'/login','Cache-Control':'no-store'});res.end();return;
  }
  // Production source maps and development metadata must never be served.
  if (/(?:\.map|\.ts|\.tsx|\.jsx)(?:$|\?)/i.test(pathname)) {
    res.writeHead(404,{'Cache-Control':'no-store'});res.end();return;
  }
  const publicLogin = pathname === '/login';
  const publicFile = pathname === '/login-qr.js' || pathname === '/favicon.svg';
  const file = publicStaticFile(root,publicLogin?'/login.html':pathname);
  if (!file) {
    res.writeHead(404,{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
    res.end(); return;
  }
  // Browser navigation has no Authorization header. Before serving ANY app
  // document (including /, deep links and /index.html), validate an HttpOnly
  // navigation cookie against the backend's authoritative /auth/me endpoint.
  // The login document and non-sensitive bootstrap assets remain public.
  const serveStatic = () => {
  const nonce = randomBytes(18).toString('base64');
  const tradingCsp = `default-src 'self'; script-src 'self' 'nonce-${nonce}'${publicLogin ? ' https://telegram.org' : ''}; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'self' https://*.telegram.org https://telegram.org https://t.me; base-uri 'self'; form-action 'self'`;
  res.writeHead(200,{'Content-Type':mime[path.extname(file)] || 'application/octet-stream',
    // Root-level version and changelog JSON are mutable with the published
    // symlink. Browser/CDN caching them for an hour can display the previous
    // release after a safe automatic promotion. Fingerprinted JS/CSS assets
    // retain cacheability; app shell and release metadata never do.
    // These bytes include the entire trading client. Do not allow browsers,
    // shared proxies or CDNs to retain them after sign-out or revocation.
    'Cache-Control':'private, no-store', 'Vary':'Cookie',
    'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
    'Permissions-Policy':documentPermissionsPolicy,
    'Content-Security-Policy':tradingCsp});
  if (req.method==='HEAD') {res.end();return;}
  if (file.endsWith('.html')) {res.end(fs.readFileSync(file,'utf8').replace(/<script\b/g,`<script nonce="${nonce}"`));return;}
  fs.createReadStream(file).on('error',()=>res.destroy()).pipe(res);
  };
  // A short-lived HMAC proof unlocks ONLY release identity, never app code,
  // private APIs, media, authenticated UI, or trading data.
  const signedBuild = pathname === '/sterling-build.json' &&
    authorizedReleaseProbe(req,pathname,releaseProbeKey);
  if (publicLogin || publicFile || signedBuild) { serveStatic();return; }
  void verifiedNavigation(req,backend).then(allowed=>{
    if (!allowed) {
      // No source-map, asset name or build metadata distinction for anonymous
      // requests. Full HTML navigation gets a login redirect; everything else
      // has the same opaque 404 response.
      if (!path.extname(decoded)) {
        const next=req.url?.startsWith('/') && !req.url.startsWith('//') && req.url.length<2048
          ? req.url : '/';
        const loginQuery=new URLSearchParams({next});
        if(new URLSearchParams(new URL(req.url,'http://localhost').search).get('sterling_login')==='1')
          loginQuery.set('sterling_login','1');
        res.writeHead(302,{'Location':'/login?'+loginQuery.toString(),
          'Cache-Control':'no-store','Referrer-Policy':'no-referrer'});
      } else {
        res.writeHead(404,{'Cache-Control':'no-store',
          'Content-Type':'text/plain','X-Content-Type-Options':'nosniff'});
      }
      res.end();return;
    }
    serveStatic();
  });
});
server.on('upgrade',(req,socket,head) => {
  if (new URL(req.url,'http://localhost').pathname !== '/api/v1/stream/ws') {
    socket.destroy();return;
  }
  // WebSocket handshake cookies are only admission evidence. The backend still
  // validates the JWT in the FIRST frame and checks revocation during streams.
  void verifiedNavigation(req,backend,true).then(allowed=>{
    if (!allowed) {
      socket.end('HTTP/1.1 401 Unauthorized\r\nConnection: close\r\nCache-Control: no-store\r\n\r\n');
      return;
    }
  const upstream=net.connect(Number(backend.port || 80),backend.hostname,()=>{
    const headers=proxyHeaders(req);
    upstream.write(`${req.method} ${req.url} HTTP/${req.httpVersion}\r\n${Object.entries(headers).map(([k,v])=>`${k}: ${v}`).join('\r\n')}\r\n\r\n`);
    if (head.length) upstream.write(head);
    upstream.pipe(socket);socket.pipe(upstream);
  });
  upstream.on('error',()=>socket.destroy());socket.on('error',()=>upstream.destroy());socket.on('close',()=>upstream.destroy());
  });
});
// Keep idle sockets open longer than cloudflared's pool reuse window so Go's
// HTTP client does not race Node's 5s default close and surface Cloudflare 520.
server.keepAliveTimeout = 65_000;
server.headersTimeout = 66_000;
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
