import { filterKitePayload } from './kiteExchanges';
import { API_BASE_URL, AUTH_REQUEST_TIMEOUT_MS, bearerHeaders, getRefreshToken, refreshSterlingAccess } from './auth';
import { notifyAuthExpired, notifyWriteSettled } from './liveSync';
import { VIEW_HEADER, getView } from '../store/useViewStore';

/**
 * Every non-GET request funnels through here, so this is where "a write
 * happened" is observed. It fires whether the request succeeded or failed: a
 * timed-out order POST may have reached the broker, and the screen must re-read
 * the book rather than assume nothing changed.
 */
let pendingApiWrites=0;
export const hasPendingApiWrites=()=>pendingApiWrites>0;
const writeActivityListeners=new Set<()=>void>();
export const subscribeApiWriteActivity=(listener:()=>void)=>{writeActivityListeners.add(listener);return()=>{writeActivityListeners.delete(listener);};};
function notifyWriteActivity(){for(const listener of writeActivityListeners)try{listener();}catch{/* Presentation observers cannot interrupt a request. */}}

export type ApiRequestOptions = { signal?: AbortSignal };
export type ApiWriteOptions = ApiRequestOptions & { keepalive?: boolean };

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const method = (options?.method || 'GET').toUpperCase();
  const writing=!['GET','HEAD','OPTIONS'].includes(method);
  if(writing){pendingApiWrites++;if(pendingApiWrites===1)notifyWriteActivity();}
  try {
    return await perform<T>(path, options);
  } finally {
    if(writing){pendingApiWrites--;if(pendingApiWrites===0)notifyWriteActivity();}
    if (writing) notifyWriteSettled(method, path);
  }
}

let sterlingSessionProbe: Promise<boolean | null> | null = null;

async function sterlingSessionIsValid(): Promise<boolean | null> {
  if (sterlingSessionProbe) return sterlingSessionProbe;
  sterlingSessionProbe = (async () => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), AUTH_REQUEST_TIMEOUT_MS);
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
        method: 'GET',
        headers: bearerHeaders(),
        signal: controller.signal,
      });
      if (response.ok) return true;
      if (response.status === 401) return false;
      // Backend/network errors are not proof that the operator session expired.
      return null;
    } catch {
      return null;
    } finally {
      clearTimeout(timeout);
    }
  })();
  try {
    return await sterlingSessionProbe;
  } finally {
    sterlingSessionProbe = null;
  }
}

function isKitePath(path: string): boolean {
  return path === '/api/v1/kite' || path.startsWith('/api/v1/kite/');
}

async function performResponse(
  path: string,
  options?: RequestInit,
  retainAbortSignal = false,
): Promise<Response> {
  // The view is fixed when the request begins, so a retry after a token refresh asks the same
  // tenant the first try did even if the operator flips the switch in between.
  const view = getView();
  // Sign-in, refresh and /auth/me say who the operator is, not which book is open. Scoping them
  // would make a non-owner who inherits a remembered Simulation view unable to sign in at all.
  const identityPath = path.startsWith('/api/v1/auth/') || path.startsWith('/api/v1/settings/') || path.startsWith('/api/v1/admin/') || path.startsWith('/api/v1/media/');
  const scoped = view === 'simulation' && !identityPath;
  const send = async () => {
    const headers = bearerHeaders(options?.headers);
    if (scoped) headers.set(VIEW_HEADER, 'simulation');
    // A suspended mobile request can otherwise keep a query fetching forever.
    // Bound reads only; an order timeout must not imply the broker rejected it.
    const historicalRecovery = path.startsWith('/api/v1/stepup/dynamic-minute-history/recover?') && options?.method?.toUpperCase()==='POST';
    const controller = (!options?.method || options.method.toUpperCase() === 'GET' || historicalRecovery) ? new AbortController() : null;
    let timedOut = false;
    const cancel = () => controller?.abort(options?.signal?.reason);
    if(controller && options?.signal){
      if(options.signal.aborted)cancel();
      else options.signal.addEventListener('abort',cancel,{once:true});
    }
    // XMLTV may require a bounded remote feed download plus parsing (35s server fetch budget).
    // Explicit historical StepUp research may fetch all 42 legacy candle series.
    // Bound that read separately; ordinary live trading reads remain at 20s.
    // A stalled preferences read must not block the entire verified app for
    // 20 seconds; the preference gate can use same-owner cache and retry later.
    const timeoutMs = historicalRecovery ? 120_000 : path.startsWith('/api/v1/media/tv/epg?') ? 50_000
      : path.startsWith('/api/v1/stepup/signals?') && new URLSearchParams(path.split('?')[1]).has('history_date') ? 90_000
      : path === '/api/v1/auth/preferences' ? 6_000 : 20_000;
    const timer = controller ? setTimeout(() => {timedOut=true;controller.abort();}, timeoutMs) : null;
    let response: Response | undefined;
    try {
      response = await fetch(`${API_BASE_URL}${path}`, {
        cache: 'no-store',
        ...options,
        headers,
        ...(controller ? { signal: controller.signal } : {}),
      });
      return response;
    } catch (error) {
      if(timedOut){
        const failure=Object.assign(new Error('Sterling took too long to respond. Please retry the connection.'),{name:'RequestTimeoutError',status:408,code:'READ_TIMEOUT'});
        throw failure;
      }
      throw error;
    } finally {
      if(timer!=null)clearTimeout(timer);
      if (!retainAbortSignal || !response?.ok) options?.signal?.removeEventListener('abort',cancel);
    }
  };

  let resp = await send();
  let refreshDeferred = false;
  const authPath = path.split('?')[0];
  const credentialEndpoint = authPath === '/api/v1/auth/login' || authPath === '/api/v1/auth/refresh';
  if (resp.status === 401 && !credentialEndpoint) {
    // /auth/me is the startup session check and needs renewal too. Excluding it
    // leaves an expired mobile access token stuck behind the reconnect screen.
    // Kite uses its own broker session. A Kite token rejection must never be
    // interpreted as an expired Sterling operator JWT. Prove the operator
    // session independently before refreshing/clearing Sterling credentials.
    //
    // For non-Kite endpoints a 401 already means the Sterling bearer was
    // rejected, so the existing refresh path remains unchanged.
    const operatorStillValid = isKitePath(path)
      ? await sterlingSessionIsValid()
      : false;

    if (operatorStillValid === false) {
      const refreshed = await refreshSterlingAccess();
      if (refreshed) resp = await send();
      else refreshDeferred = Boolean(getRefreshToken());
      // Still unauthorised after a refresh attempt. Tell the app only when the
      // session is genuinely over. If /auth/me could not be reached, preserve
      // the tokens rather than turning a network problem into a forced logout.
      if (
        resp.status === 401
        && !(refreshed && isKitePath(path))
        && !refreshDeferred
      ) {
        notifyAuthExpired();
      }
    }
  }

  if (resp.status === 401 && !isKitePath(path) && refreshDeferred) {
    const failure = new Error('Sterling is reconnecting to renew your saved session.') as Error & {status?:number}; failure.status=503; throw failure;
  }
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: resp.statusText }));
    let msg = `HTTP ${resp.status}`;
    let objectDetail: Record<string, unknown> | undefined;
    if (err && typeof err === 'object' && 'detail' in err) {
      if (typeof err.detail === 'string') {
        msg = err.detail;
      } else if (typeof err.detail === 'object' && err.detail !== null) {
        const detail = err.detail;
        objectDetail = detail;
        const description = detail.reason_text || detail.message;
        msg = Array.isArray(description) ? description.join('; ')
          : typeof description === 'string' && description ? description : JSON.stringify(detail);
        // A readiness refusal (409) carries the plain reasons the user must fix; keep
        // them in the message so every toast shows them, not just the headline.
        const reasons = Array.isArray(detail.reasons)
          ? detail.reasons.filter((r: unknown): r is string => typeof r === 'string' && r.trim() !== '')
          : [];
        if (reasons.length > 0 && typeof description === 'string' && description) {
          msg = `${description} ${reasons.join(' ')}`;
        }
      }
    }
    const failure = new Error(msg) as Error & { status?: number; detail?: Record<string, unknown> };
    failure.status = resp.status;
    if (objectDetail) failure.detail = objectDetail;
    throw failure;
  }
  return resp;
}

async function perform<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await performResponse(path, options);
  if (response.status === 204) return undefined as T;
  const payload = await response.json() as T;
  return filterKitePayload(path, payload);
}

const json = (body: unknown) => ({
  headers: { 'Content-Type': 'application/json' },
  body: body !== undefined ? JSON.stringify(body) : undefined,
});

export const api = {
  get: <T>(path: string, options?: ApiRequestOptions) => request<T>(path,options),
  getResponse: (path: string, options?: ApiRequestOptions & { headers?: HeadersInit }) =>
    performResponse(path, { ...options, method: 'GET' }, true),
  // `keepalive: true` lets a POST outlive a page unload (tab close / refresh /
  // navigation) — a normal fetch is cancelled by the unload and the body never
  // leaves. Used by the chart-state unload flush. Routing it through the same
  // request() keeps the URL and headers identical to a regular save.
  post: <T>(path: string, body?: unknown, opts?: ApiWriteOptions) =>
    request<T>(path, { method: 'POST', ...json(body), ...(opts?.signal ? {signal:opts.signal} : {}), ...(opts?.keepalive ? { keepalive: true } : {}) }),
  put: <T>(path: string, body?: unknown, opts?: ApiRequestOptions) =>
    request<T>(path, { method: 'PUT', ...json(body), ...(opts?.signal ? {signal:opts.signal} : {}) }),
  patch: <T>(path: string, body?: unknown, opts?: ApiRequestOptions) =>
    request<T>(path, { method: 'PATCH', ...json(body), ...(opts?.signal ? {signal:opts.signal} : {}) }),
  delete: <T>(path: string, body?: unknown, opts?: ApiRequestOptions) =>
    request<T>(path, { method: 'DELETE', ...(body !== undefined ? json(body) : {}), ...(opts?.signal ? {signal:opts.signal} : {}) }),
};
