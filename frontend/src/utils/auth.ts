export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';
export const AUTH_REQUEST_TIMEOUT_MS = 20_000;

const ACCESS_KEY = 'sterling.auth.access';
const REFRESH_KEY = 'sterling.auth.refresh';

export interface SterlingChallenge {
  challenge_token: string;
  requires_totp: true;
  setup_required: boolean;
}
export interface SterlingEnrollment {
  secret: string;
  otpauth_uri: string;
  account: string;
  issuer: string;
}
export interface SterlingEnrollmentComplete {
  session: SterlingTokens;
  recovery_codes: string[];
}
export interface SterlingTokens {
  access_token: string;
  refresh_token: string;
  token_type?: string;
}

function sessionStore(): Storage | null {
  try {
    return typeof window !== 'undefined' ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

function localStore(): Storage | null {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}

export function getAccessToken(): string {
  const sess = sessionStore()?.getItem(ACCESS_KEY);
  if (sess) return sess;
  const local = localStore()?.getItem(ACCESS_KEY);
  if (local) {
    sessionStore()?.setItem(ACCESS_KEY, local);
    return local;
  }
  return '';
}

export function getRefreshToken(): string {
  const sess = sessionStore()?.getItem(REFRESH_KEY);
  if (sess) return sess;
  const local = localStore()?.getItem(REFRESH_KEY);
  if (local) {
    sessionStore()?.setItem(REFRESH_KEY, local);
    return local;
  }
  return '';
}

export function setAuthTokens(tokens: SterlingTokens): void {
  const s = sessionStore();
  if (s) {
    s.setItem(ACCESS_KEY, tokens.access_token);
    s.setItem(REFRESH_KEY, tokens.refresh_token);
  }
  const ls = localStore();
  try {
    if (ls?.getItem('sterling.auth.remember') === '1') {
      ls.setItem(ACCESS_KEY, tokens.access_token);
      ls.setItem(REFRESH_KEY, tokens.refresh_token);
    } else { ls?.removeItem(ACCESS_KEY); ls?.removeItem(REFRESH_KEY); }
  } catch {
    // Optional persistence failure must not invalidate a completed MFA code
    // when the mandatory same-tab session was already saved successfully.
    if (!s) throw new Error('Browser storage is unavailable. Enable site storage to sign in.');
  }
}

/** Delete only the server-side navigation gate cookie; no broker state changes. */
export async function clearBrowserNavigationSession(): Promise<void> {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1500);
    try {
      await fetch('/__sterling_nav_logout', { method:'POST', credentials:'same-origin',
        cache:'no-store', signal: controller.signal });
    } finally { clearTimeout(timer); }
  } catch { /* Local access tokens are cleared independently. */ }
}

export function clearAuthTokens(): void {
  if(typeof window!=='undefined')window.dispatchEvent(new Event('sterling-edition-logout'));
  const s = sessionStore();
  if (s) {
    s.removeItem(ACCESS_KEY);
    s.removeItem(REFRESH_KEY);
  }
  const ls = localStore();
  if (ls) {
    ls.removeItem(ACCESS_KEY);
    ls.removeItem(REFRESH_KEY);
    // Keep the device preference, including an explicit shared-device opt-out.
  }
}

export function bearerHeaders(input?: HeadersInit): Headers {
  const headers = new Headers(input);
  const token = getAccessToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  return headers;
}

export function authenticatedFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  return fetch(input, { ...init, headers: bearerHeaders(init?.headers) });
}

export async function loginSterling(username: string, password: string, _remember = false): Promise<SterlingChallenge> {
  const body = new URLSearchParams({ username, password });
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), AUTH_REQUEST_TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
      cache: 'no-store',
      credentials: 'same-origin',
      signal: controller.signal,
    });
  } catch {
    throw new Error(controller.signal.aborted
      ? 'Sign-in timed out. Check the connection and try again.'
      : 'Sterling sign-in is unavailable. Check the connection and try again.');
  } finally { clearTimeout(timeout); }
  if (response.status === 429) throw new Error('Too many attempts. Please try again later.');
  if (response.status === 400 || response.status === 401 || response.status === 403)
    throw new Error('Invalid username or password');
  if (!response.ok) throw new Error('Sterling sign-in is temporarily unavailable. Please retry.');
  const challenge = await response.json() as SterlingChallenge;
  if (!challenge.requires_totp || !challenge.challenge_token) throw new Error('Sterling server did not enforce authenticator verification');
  // Never accept a legacy single-factor response, even if the server is outdated.
  return challenge;
}

/** Telegram's signed launch data when Sterling is opened from the bot as a Mini App ('' otherwise). */
export function telegramInitData(): string {
  if (typeof window === 'undefined') return '';
  const telegram = (window as unknown as { Telegram?: { WebApp?: { initData?: string } } }).Telegram;
  return String(telegram?.WebApp?.initData || '');
}

/** Sign in with Telegram launch data; the server maps the Telegram account to its linked Sterling user. */
export async function loginWithTelegram(initData: string): Promise<{ ok: true; challenge: SterlingChallenge } | { ok: false; message: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/auth/telegram`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ init_data: initData }),
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({})) as { detail?: unknown };
      return { ok: false, message: typeof detail.detail === 'string' ? detail.detail
        : response.status === 429 ? 'Too many attempts. Please try again later.' : 'Telegram sign-in is unavailable. Sign in with your password.' };
    }
    const challenge = await response.json() as SterlingChallenge;
    if (!challenge.requires_totp || !challenge.challenge_token) return {ok:false, message:'Sterling server did not enforce authenticator verification'};
    return { ok: true, challenge };
  } catch {
    return { ok: false, message: 'Telegram sign-in is unavailable. Sign in with your password.' };
  }
}


async function mfaPost<T>(path: string, body: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    cache: 'no-store', body: JSON.stringify(body), signal,
  });
  if (!response.ok) {
    const reason = await response.json().catch(() => ({})) as {detail?: string};
    throw new Error(reason.detail || 'Authenticator verification failed');
  }
  const payload = await response.json() as T;
  // A cancelled verifier must never install a newly returned session token.
  if (signal?.aborted) throw new DOMException('Verification cancelled', 'AbortError');
  return payload;
}

export async function beginSterlingEnrollment(challenge_token: string): Promise<SterlingEnrollment> {
  return mfaPost('/api/v1/auth/mfa/enroll/start', {challenge_token});
}

export async function confirmSterlingEnrollment(challenge_token: string, code: string, signal?: AbortSignal): Promise<SterlingEnrollmentComplete> {
  const result = await mfaPost<SterlingEnrollmentComplete>('/api/v1/auth/mfa/enroll/confirm', {challenge_token, code}, signal);
  if (signal?.aborted) throw new DOMException('Verification cancelled', 'AbortError');
  setAuthTokens(result.session);
  return result;
}

export async function verifySterlingTotp(challenge_token: string, code: string, signal?: AbortSignal): Promise<void> {
  const tokens = await mfaPost<SterlingTokens>('/api/v1/auth/mfa/verify', {challenge_token, code}, signal);
  if (signal?.aborted) throw new DOMException('Verification cancelled', 'AbortError');
  setAuthTokens(tokens);
}

let refreshInFlight: Promise<boolean> | null = null;
export async function refreshSterlingAccess(): Promise<boolean> {
 if(refreshInFlight)return refreshInFlight;
 refreshInFlight=(async()=>{
  const refresh=getRefreshToken();if(!refresh)return false;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), AUTH_REQUEST_TIMEOUT_MS);
  try {
   const response=await fetch(`${API_BASE_URL}/api/v1/auth/refresh`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({refresh_token:refresh}),signal:controller.signal});
   if(!response.ok){if(response.status===401||response.status===403)clearAuthTokens();return false;}
   setAuthTokens(await response.json() as SterlingTokens);return true;
  }catch{return false;}
  finally { clearTimeout(timeout); }
 })();
 try{return await refreshInFlight;}finally{refreshInFlight=null;}
}

export async function rememberSterlingSession(): Promise<void> {
 try {const response=await authenticatedFetch(`${API_BASE_URL}/api/v1/auth/remember`,{method:'POST'});if(response.ok)setAuthTokens(await response.json() as SterlingTokens);}catch{/* Existing sign-in survives an unavailable backend. */}
}

const NAV_KEEPALIVE_WINDOW_MS = 150_000;

export function getAccessTokenExpiryMs(token = getAccessToken()): number | null {
  if (!token) return null;
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  try {
    const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const pad = b64 + '='.repeat((4 - (b64.length % 4)) % 4);
    const payload = JSON.parse(atob(pad)) as { exp?: unknown };
    return typeof payload.exp === 'number' && Number.isFinite(payload.exp)
      ? payload.exp * 1000
      : null;
  } catch {
    return null;
  }
}

/** Proactively renew before 10-minute access/navigation cookie expires mid-session. */
export async function ensureFreshNavigationSession(windowMs = NAV_KEEPALIVE_WINDOW_MS): Promise<boolean> {
  if (!getRefreshToken()) return false;
  const expMs = getAccessTokenExpiryMs();
  if (expMs !== null && expMs - Date.now() > windowMs) return false;
  return refreshSterlingAccess();
}

export function authenticatedWebSocketUrl(url: string): string {
  // Kept as a compatibility helper for callers that only need URL resolution.
  // Authentication is sent as the first WebSocket frame; never place bearer
  // tokens in a URL where proxies/access logs may capture them.
  return url;
}
