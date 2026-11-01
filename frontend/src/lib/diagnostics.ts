import { useSyncExternalStore } from 'react';
export type DiagnosticSource = 'frontend' | 'network';
export type Diagnostic = { id: number; ts_ms: number; source: DiagnosticSource; level: string; message: string;
  method?: string; path?: string; status?: number; duration_ms?: number; correlation_id?: string;
  request_headers?: Record<string, string>; response_headers?: Record<string, string>;
  request_payload?: unknown; response_payload?: unknown; payload_notice?: string };
let entries: Diagnostic[] = [];
let sequence = 0;
const listeners = new Set<() => void>();
let installed = false;
// Explicit opt-in: the network interceptor does not retain bodies by default.
let detailCaptureEnabled = false;
export function setDiagnosticDetailCapture(enabled: boolean) { detailCaptureEnabled = enabled; }
const CAPTURE_LIMIT = 16 * 1024;
const SECRET_FIELD = /(?:password|authorization|cookie|secret|token|api[_-]?key|checksum|enctoken|credential|session|otp|pin|account[_-]?id|client[_-]?id|phone|mobile|email|address)/i;
const SAFE_HEADER = new Set(['accept','content-type','cache-control','x-correlation-id','x-request-id','x-sterling-view']);
export function safeDiagnosticHeaders(input?: HeadersInit | null): Record<string,string> {
  const out: Record<string,string> = {};
  if (!input) return out;
  try {
    new Headers(input).forEach((value,key) => {
      if (SAFE_HEADER.has(key.toLowerCase())) out[key.toLowerCase()] = redactDiagnostic(value).slice(0,512);
    });
  } catch { /* An unreadable header set is not a reason to fail the original request. */ }
  return out;
}
export function safeDiagnosticValue(value: unknown, depth = 0): unknown {
  if (depth > 8) return '[truncated nesting]';
  if (typeof value === 'string') return redactDiagnostic(value.slice(0,CAPTURE_LIMIT));
  if (Array.isArray(value)) return value.slice(0,50).map(v => safeDiagnosticValue(v,depth+1));
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).slice(0,100).map(([key,v]) =>
      [key, SECRET_FIELD.test(key) ? '[redacted]' : safeDiagnosticValue(v,depth+1)]));
  }
  return value;
}
function safeRequestPayload(body: BodyInit | null | undefined): unknown {
  if (!body) return undefined;
  if (typeof body !== 'string') return '[not captured: non-text request]';
  if (body.length > CAPTURE_LIMIT) return '[not captured: oversized request]';
  try { return safeDiagnosticValue(JSON.parse(body)); }
  catch { return safeDiagnosticValue(body); }
}
async function safeResponsePayload(response: Response): Promise<unknown> {
  const type = response.headers.get('content-type') || '';
  if (!/\b(application\/json|[^;\s]+\+json)\b/i.test(type))
    return '[not captured: non-JSON response]';
  const size = Number(response.headers.get('content-length'));
  if (size > CAPTURE_LIMIT) return '[not captured: oversized response]';
  const reader = response.clone().body?.getReader();
  if (!reader) return '[not captured: empty response]';
  const chunks: Uint8Array[] = [];
  let bytes = 0;
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > CAPTURE_LIMIT) {
        await reader.cancel().catch(()=>{});
        return '[not captured: response exceeded 16 KiB]';
      }
      chunks.push(value);
    }
    const joined = new Uint8Array(bytes);
    let offset = 0;
    for (const chunk of chunks) { joined.set(chunk,offset); offset += chunk.length; }
    return safeDiagnosticValue(JSON.parse(new TextDecoder().decode(joined)));
  } catch {
    return '[not captured: unreadable JSON response]';
  } finally { reader.releaseLock(); }
}
// Auth, account administration and callback traffic never retain bodies.
function restrictedPayloadPath(path: string) {
  return /^\/api\/v1\/(?:auth|admin|settings)(?:\/|$)/.test(path)
    || /\/(?:callback|login|logout|refresh|token|session)(?:\/|$)/.test(path);
}
export function redactDiagnostic(text: string): string {
  return text.replace(/bot\d+:[\w-]+/g, 'bot[redacted]')
    .replace(/\bBearer\s+[\w.~+\/-]+=*/gi, 'Bearer [redacted]')
    .replace(/([?&](?:access_token|refresh_token|request_token|api_key|token|secret|password)=)[^&\s]+/gi, '$1[redacted]')
    .replace(/(["']?(?:password|authorization|cookie|set-cookie|api[_-]?key|api[_-]?secret|access[_-]?token|request[_-]?token|refresh[_-]?token|secret|enctoken|checksum)["']?\s*[:=]\s*)(?:"[^"\n]*"|'[^'\n]*'|[^\s,"'&}]+)/gi, (match, prefix: string) => {
      const value = match.slice(prefix.length);
      return prefix + (value.startsWith('"') ? '"[redacted]"' : value.startsWith("'") ? "'[redacted]'" : '[redacted]');
    });
}
export function recordDiagnostic(level: string, message: string, meta: Partial<Omit<Diagnostic, 'id' | 'ts_ms' | 'level' | 'message'>> = {}) {
  entries = [...entries, { ...(safeDiagnosticValue(meta) as typeof meta), source: meta.source || 'frontend', id: ++sequence, ts_ms: Date.now(),
    level: level === 'WARNING' ? 'WARN' : level, message: redactDiagnostic(message).slice(0, 4000) }].slice(-1000);
  listeners.forEach(fn => fn());
}
export function diagnosticSnapshot() { return entries; }
export function diagnosticBundle(backend: unknown, engine: unknown, backendError: unknown, startedAt: number) {
  // Sanitize values before JSON serialization: regex replacement on encoded
  // JSON can corrupt escaped quotes in an exception message.
  const sensitive = SECRET_FIELD;
  const sanitize = (value: unknown): unknown => {
    if (typeof value === 'string') return redactDiagnostic(value);
    if (Array.isArray(value)) return value.map(sanitize);
    if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, entry]) => [key, sensitive.test(key) ? '[redacted]' : sanitize(entry)]));
    return value;
  };
  return JSON.stringify(sanitize({ version: 1, started_at: new Date(startedAt).toISOString(),
    exported_at: new Date().toISOString(), sources: { frontend: 'available', network: 'available',
      backend: backendError ? 'unavailable: ' + String(backendError) : backend ? 'available' : 'not received' },
    client: entries.filter(e => e.ts_ms >= startedAt), backend, engine }), null, 2);
}
function pathname(url: string) { try { return redactDiagnostic(new URL(url, location.href).pathname); } catch { return 'request'; } }
export function installDiagnostics() {
  if (installed) return;
  installed = true;
  for (const method of ['debug', 'info', 'log', 'warn', 'error'] as const) {
    const original = console[method].bind(console);
    console[method] = (...args: unknown[]) => {
      original(...args);
      const message = args.map(value => { try { return value instanceof Error ? `${value.message}\n${value.stack || ''}`
        : typeof value === 'string' ? value : JSON.stringify(value); } catch { return '[unserializable]'; } }).join(' ');
      recordDiagnostic(method === 'log' ? 'INFO' : method.toUpperCase(), message);
    };
  }
  window.addEventListener('error', e => {
    if (e instanceof ErrorEvent) recordDiagnostic('ERROR', e.error instanceof Error ? e.error.stack || e.message : e.message);
    else { const resource = (e as Event).target as HTMLScriptElement | HTMLLinkElement;
      recordDiagnostic('ERROR', `Resource failed: ${pathname(('src' in resource ? resource.src : resource.href) || '')}`, { source: 'network' }); }
  }, true);
  window.addEventListener('unhandledrejection', e => recordDiagnostic('ERROR',
    e.reason instanceof Error ? e.reason.stack || e.reason.message : String(e.reason)));
  const originalFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const start = performance.now();
    const request = args[0];
    const path = pathname(request instanceof Request ? request.url : String(request));
    const method = (args[1]?.method || (request instanceof Request ? request.method : 'GET')).toUpperCase();
    // Polling the log ring is deliberately excluded; otherwise observing logs creates logs forever.
    const observer = path.endsWith('/engine/server-logs');
    try {
      const response = await originalFetch(...args);
      const duration_ms = Math.round(performance.now() - start);
      const correlation_id = redactDiagnostic(response.headers.get('x-correlation-id') || '').slice(0, 64);
      if (!observer) {
        const level = response.ok ? 'DEBUG' : response.status >= 500 ? 'ERROR' : 'WARN';
        const message = `${method} ${response.status} ${path} (${duration_ms} ms)${correlation_id ? ` · ${correlation_id}` : ''}`;
        const basic = { source: 'network' as const, method, path, status: response.status, duration_ms, correlation_id };
        if (detailCaptureEnabled) {
          const restricted = restrictedPayloadPath(path);
          const request_headers = safeDiagnosticHeaders(args[1]?.headers || (request instanceof Request ? request.headers : undefined));
          const response_headers = safeDiagnosticHeaders(response.headers);
          const request_payload = restricted ? '[not captured: protected endpoint]' : safeRequestPayload(args[1]?.body);
          // Read a bounded clone asynchronously: do not delay the application request.
          if (!restricted && response.body && !/text\/event-stream|image\/|video\/|octet-stream/i.test(response.headers.get('content-type') || '')) {
            void safeResponsePayload(response).then(response_payload =>
              recordDiagnostic(level, message, {...basic, request_headers, response_headers, request_payload, response_payload}))
              .catch(() => recordDiagnostic(level, message, {...basic, request_headers, response_headers, request_payload,
                payload_notice:'Response inspection unavailable'}));
          } else {
            recordDiagnostic(level,message,{...basic,request_headers,response_headers,request_payload,
              payload_notice:restricted ? 'Payload intentionally excluded for a protected endpoint' : 'Response body not captured'});
          }
        } else recordDiagnostic(level,message,basic);
      }
      return response;
    } catch (error) {
      if (!observer) recordDiagnostic('ERROR', `${method} ${path}: ${error instanceof Error ? error.message : String(error)}`,
        { source: 'network', method, path, duration_ms: Math.round(performance.now() - start) });
      throw error;
    }
  };
  if (window.EventSource) {
    const Original = window.EventSource;
    window.EventSource = class extends Original {
      constructor(url: string | URL, options?: EventSourceInit) {
        super(url, options);
        const path = pathname(String(url));
        this.addEventListener('open', () => recordDiagnostic('DEBUG', `Stream connected ${path}`, { source: 'network', path }));
        this.addEventListener('error', () => recordDiagnostic('WARN', `Stream disconnected ${path}`, { source: 'network', path }));
      }
    };
  }
  recordDiagnostic('INFO', 'Diagnostic capture ready');
}
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };
export function useFrontendDiagnostics() { return useSyncExternalStore(subscribe, () => entries); }
