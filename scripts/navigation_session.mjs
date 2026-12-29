// The cookie is ONLY a navigation-document gate, never an API or WebSocket
// credential. The backend remains the sole authority for JWT/MFA/revocation.
import http from 'node:http';

const NAME = 'sterling_nav_v1';
const MAX_COOKIE_SECONDS = 600;
const MAX_TOKEN_BYTES = 3800;

function isLocalHost(host) {
  return /^(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/i.test(host || '');
}

function cookieAttributes(host) {
  return `Path=/; HttpOnly; SameSite=Strict${isLocalHost(host) ? '' : '; Secure'}`;
}

export function navigationToken(req) {
  const raw = req.headers.cookie || '';
  if (typeof raw !== 'string' || raw.length > 8192) return '';
  const matches = raw.split(';').map(value => value.trim())
    .filter(value => value.startsWith(`${NAME}=`));
  if (matches.length !== 1) return '';
  const token = matches[0].slice(NAME.length + 1);
  return token.length <= MAX_TOKEN_BYTES && /^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)
    ? token : '';
}

export function newNavigationCookie(token, host) {
  if (typeof token !== 'string' || token.length > MAX_TOKEN_BYTES ||
      !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)) return null;
  try {
    // Expiry parsed here is only a browser cookie upper bound, NOT proof of
    // authenticity. Every protected document still requires backend /auth/me.
    const payload = JSON.parse(Buffer.from(token.split('.')[1], 'base64url').toString('utf8'));
    if (payload.mfa !== true || !Number.isFinite(payload.exp)) return null;
    const seconds = Math.min(MAX_COOKIE_SECONDS, Math.floor(payload.exp - Date.now() / 1000));
    if (seconds <= 0) return null;
    return `${NAME}=${token}; ${cookieAttributes(host)}; Max-Age=${seconds}`;
  } catch { return null; }
}

export function clearedNavigationCookie(host) {
  return `${NAME}=; ${cookieAttributes(host)}; Max-Age=0`;
}

const pendingProbes = new WeakMap();
const PROBE_TIMEOUT_MS = 8000;
const TRANSIENT_RETRY_DELAY_MS = 150;

function probeBackendAuth(token, backend, timeoutMs) {
  return new Promise(resolve => {
    let settled = false;
    const finish = (ok, transient = false) => {
      if (!settled) { settled = true; resolve({ok, transient}); }
    };
    const probe = http.request({
      hostname: backend.hostname, port: backend.port || 80,
      path: '/api/v1/auth/me', method: 'GET',
      headers: {authorization: `Bearer ${token}`, accept: 'application/json',
        'cache-control': 'no-store'},
    }, response => {
      response.resume();
      response.on('end', () => {
        const status = response.statusCode || 0;
        if (status === 200) return finish(true, false);
        // Never retry or delay authoritative revocation/auth refusals.
        if (status === 401 || status === 403 || (status >= 400 && status < 500)) return finish(false, false);
        return finish(false, true);
      });
      response.on('error', () => finish(false, true));
    });
    probe.setTimeout(timeoutMs, () => {
      probe.destroy();
      finish(false, true);
    });
    probe.on('error', () => finish(false, true));
    probe.end();
  });
}

export function verifiedNavigation(req, backend, allowHeader = false) {
  // Non-browser clients may authenticate a WebSocket with an explicit Bearer
  // header. This option MUST NOT be used for static document navigation.
  const header = allowHeader && typeof req.headers.authorization === 'string'
    ? /^Bearer ([\w-]+\.[\w-]+\.[\w-]+)$/i.exec(req.headers.authorization)?.[1]
    : '';
  const token = navigationToken(req) || header;
  if (!token) return Promise.resolve(false);
  let pending = pendingProbes.get(backend);
  if (!pending) {
    pending = new Map();
    pendingProbes.set(backend, pending);
  }
  if (pending.has(token)) return pending.get(token);
  const timeoutMs = Number(process.env.STERLING_NAV_PROBE_TIMEOUT_MS || PROBE_TIMEOUT_MS);
  const check = (async () => {
    const first = await probeBackendAuth(token, backend, timeoutMs);
    if (first.ok) return true;
    if (!first.transient) return false;
    await new Promise(resolve => setTimeout(resolve, TRANSIENT_RETRY_DELAY_MS));
    return (await probeBackendAuth(token, backend, timeoutMs)).ok;
  })().finally(() => pending.delete(token));
  pending.set(token, check);
  return check;
}
