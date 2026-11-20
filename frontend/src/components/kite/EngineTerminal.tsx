import { formatInstrumentText } from '../../lib/instrument';
import {diagnosticBundle, redactDiagnostic, safeDiagnosticValue, setDiagnosticDetailCapture, useFrontendDiagnostics} from '../../lib/diagnostics';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { useSavedSelection } from '../../hooks/useSavedSelection';
import {TerminalFilterMenu} from './TerminalFilterMenu';
import { fmtTimeIST } from '../../lib/format';
import React, { useEffect, useRef, useState } from 'react';
import { k } from '../../styles/kiteUI';
import { useTheme } from '../../store/useStore';
import { useEngineActivity, useEngineServerLogs } from '../../hooks/useSterlingKiteEngine';
import type { ActivityEvent } from '../../types/kiteEngine';

type Theme = 'dark' | 'light';
type TerminalEvent = ActivityEvent & { entryId: string; detail: Record<string,unknown> };

// Match the application theme; terminal-specific dark overrides were making
// the console unreadable when the operator selected Light or Europe.
const THEME = {
  dark: { bg: 'var(--k-bg)', headerBg: 'var(--k-surface)', border: 'var(--k-border)', text: 'var(--k-ink-1)', dim: 'var(--k-ink-5)', headTxt: 'var(--k-ink-1)', headDim: 'var(--k-ink-4)' },
  light: { bg: 'var(--k-bg)', headerBg: 'var(--k-surface)', border: 'var(--k-border)', text: 'var(--k-ink-1)', dim: 'var(--k-ink-5)', headTxt: 'var(--kite-europe-terminal-title, var(--k-ink-1))', headDim: 'var(--k-ink-4)' },
};

// One monospace stack for the whole terminal so log lines read like real logs.
const MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';

// ── Log levels (color-coded) ────────────────────────────────────────────────
// Standard severity ladder. `color` is resolved against app tokens; DEBUG falls
// back to the theme's dim grey so it recedes.
type Level = 'DEBUG' | 'INFO' | 'SUCCESS' | 'WARN' | 'ERROR';

const LEVEL_META: Record<Level, { color: string }> = {
  DEBUG:   { color: k.dim },
  INFO:    { color: k.blue },
  SUCCESS: { color: k.green },
  WARN:    { color: 'var(--k-warn-ink)' },
  ERROR:   { color: k.red },
};

// Preserve legacy severity/category metadata while rendering every kind as a
// consistent compact row; scanning transitions no longer consume wide banners.
const KIND_META: Record<string, { level: Level; emoji: string; label: string; banner?: boolean }> = {
  scan_start:    { level: 'INFO',    emoji: '🔍', label: 'SCAN START', banner: true },
  scan_done:     { level: 'SUCCESS', emoji: '🏁', label: 'SCAN DONE',  banner: true },
  order_placed:  { level: 'SUCCESS', emoji: '🟢', label: 'ORDER PLACED' },
  order_blocked: { level: 'WARN',    emoji: '🚧', label: 'ORDER BLOCKED' },
  order_failed:  { level: 'ERROR',   emoji: '❌', label: 'ORDER FAILED' },
  error:         { level: 'ERROR',   emoji: '💥', label: 'ERROR' },
  info:          { level: 'INFO',    emoji: '',  label: 'INFO' },
  // ATM Premium Imbalance. This strategy makes one decision a day in the first
  // seconds of the session, so its lines are transitions rather than a stream:
  // the premium comparison, the two orders, and where the stop has moved to.
  api_armed:       { level: 'INFO',    emoji: '🎯', label: 'ATM ARMED', banner: true },
  api_replay:      { level: 'INFO',    emoji: '⏪', label: 'ATM REPLAY', banner: true },
  api_replay_done: { level: 'INFO',    emoji: '⏹', label: 'REPLAY END', banner: true },
  api_signal:      { level: 'INFO',    emoji: '⚖️', label: 'ATM SIGNAL' },
  api_waiting:     { level: 'INFO',    emoji: '⏸', label: 'ATM WAITING' },
  api_entry:       { level: 'SUCCESS', emoji: '🟢', label: 'ATM ENTRY' },
  api_filled:      { level: 'SUCCESS', emoji: '✅', label: 'ATM FILLED' },
  api_stop:        { level: 'INFO',    emoji: '🪜', label: 'ATM STOP' },
  api_exit:        { level: 'SUCCESS', emoji: '🔴', label: 'ATM EXIT' },
  api_done:        { level: 'SUCCESS', emoji: '🏁', label: 'ATM DONE', banner: true },
  api_halt:        { level: 'ERROR',   emoji: '🛑', label: 'ATM HALT', banner: true },
  api_blocked:     { level: 'WARN',    emoji: '🚧', label: 'ATM BLOCKED' },
  api_adopted:     { level: 'WARN',    emoji: '🤝', label: 'ATM ADOPTED', banner: true },
  api_order_failed: { level: 'ERROR',  emoji: '❌', label: 'ATM ORDER FAILED' },

  // Real backend server logs, one kind per severity so the level token + colour
  // stay accurate while the 🖧 glyph marks them apart from engine activity.
  ui_debug: {level:'DEBUG',emoji:'',label:'FRONTEND'},
  ui_info: {level:'INFO',emoji:'',label:'FRONTEND'},
  ui_warn: {level:'WARN',emoji:'',label:'FRONTEND'},
  ui_error: {level:'ERROR',emoji:'',label:'FRONTEND'},
  net_debug: { level: 'DEBUG', emoji: '', label: 'NETWORK' },
  net_info: { level: 'INFO', emoji: '', label: 'NETWORK' },
  net_warn: { level: 'WARN', emoji: '', label: 'NETWORK' },
  net_error: { level: 'ERROR', emoji: '', label: 'NETWORK' },
  srv_debug:     { level: 'DEBUG',   emoji: '🖧', label: 'SERVER' },
  srv_info:      { level: 'INFO',    emoji: '🖧', label: 'SERVER' },
  srv_warn:      { level: 'WARN',    emoji: '🖧', label: 'SERVER' },
  srv_error:     { level: 'ERROR',   emoji: '🖧', label: 'SERVER' },
};

// Map a Python log level name to the matching server log `kind`.
const SERVER_KIND: Record<string, string> = {
  DEBUG: 'srv_debug', INFO: 'srv_info', WARNING: 'srv_warn',
  ERROR: 'srv_error', CRITICAL: 'srv_error',
};


// Terminal surface: logs own the available height; all operator controls live in one footer.
const KT_CSS = `
.kt-console { display:flex; flex-direction:column; min-height:0; min-width:0; height:100%; container-type:inline-size; background:var(--k-bg); color:var(--k-ink-1); font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:11px; }
.kt-console-action { color:var(--k-ink-3); background:transparent; border:0; border-radius:4px; padding:6px 8px; font:600 11px/1.2 system-ui,sans-serif; cursor:pointer; }
.kt-console-action:hover { background:var(--k-surface-2); color:var(--k-ink-1); }
.kt-console-list { min-height:0; flex:1 1 auto; overflow:auto; container-type:inline-size; scrollbar-gutter:stable; }
.kt-console-row { display:grid; grid-template-columns:94px 69px 59px minmax(0,1fr) 12px; align-items:start; gap:9px; min-height:31px; width:100%; padding:5px 9px; background:transparent; border:0; border-bottom:1px solid var(--k-border); color:var(--k-ink-2); font:inherit; text-align:left; cursor:pointer; line-height:1.6; }
.kt-console-row:hover,.kt-console-row[aria-expanded='true'] { background:var(--k-surface-2); }
.kt-console-row[data-level='WARN'] .kt-console-message { color:var(--k-ink-1); }
.kt-console-row[data-level='ERROR'] .kt-console-message { color:var(--k-red,#d84545); }
.kt-console-time { color:var(--k-ink-5); font-size:10px; font-variant-numeric:tabular-nums; white-space:nowrap; }
.kt-console-tag { display:inline-block; width:max-content; max-width:100%; border-radius:3px; padding:1px 5px; font:600 10px/1.45 system-ui,sans-serif; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; background:var(--k-surface-2); color:var(--k-ink-3); }
.kt-console-tag--source { background:color-mix(in srgb, var(--k-blue,#4779d3) 12%, var(--k-bg)); color:var(--k-blue,#4779d3); }
.kt-console-tag--level[data-level='WARN'] { background:color-mix(in srgb, var(--k-warning,#d09a36) 15%, var(--k-bg)); color:var(--k-ink-1); }
.kt-console-tag--level[data-level='ERROR'] { background:color-mix(in srgb, var(--k-red,#d84545) 14%, var(--k-bg)); color:var(--k-red,#d84545); }
.kt-console-message { min-width:0; overflow-wrap:anywhere; white-space:pre-wrap; color:var(--k-ink-1); }
.kt-console-footer { display:flex; align-items:center; flex-wrap:nowrap; gap:7px; flex-shrink:0; min-width:0; width:100%; box-sizing:border-box; padding:5px 8px; background:var(--k-surface); border-top:1px solid var(--k-border); font:11px/1.3 system-ui,sans-serif; overflow-x:auto; overflow-y:hidden; scrollbar-width:thin; overscroll-behavior-x:contain; }
.kt-console-footer-summary { display:flex; align-items:center; flex:1 0 auto; min-width:0; gap:5px; white-space:nowrap; color:var(--k-ink-3); }
.kt-console-status-label { min-width:0; overflow:hidden; text-overflow:ellipsis; }
.kt-console-count { color:var(--k-ink-5); font-variant-numeric:tabular-nums; flex-shrink:0; }
.kt-console-footer-actions { display:flex; align-items:center; flex-wrap:nowrap; gap:4px; flex:0 0 auto; min-width:max-content; margin-left:auto; }
.kt-console-button,.kt-console-filter-chip { background:transparent; color:var(--k-ink-2); border:1px solid var(--k-border); border-radius:4px; min-height:26px; font:600 10px/1.2 system-ui,sans-serif; }
.kt-console-filter-chip { display:inline-flex; align-items:center; justify-content:space-between; gap:5px; padding:0 7px; max-width:125px; white-space:nowrap; cursor:pointer; }
.kt-console-filter-value { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.kt-console-button { padding:4px 8px; white-space:nowrap; cursor:pointer; }
.kt-console-button:hover,.kt-console-filter-chip:hover { background:var(--k-surface-2); color:var(--k-ink-1); }
.kt-console-button[aria-pressed='true'] { background:color-mix(in srgb, var(--k-blue,#4779d3) 9%, var(--k-surface)); border-color:var(--k-blue,#4779d3); color:var(--k-blue,#4779d3); }
.kt-console-button:disabled { opacity:.45; cursor:default; }
.kt-console-action:focus-visible,.kt-console-button:focus-visible,.kt-console-filter-chip:focus-visible { outline:2px solid var(--k-brand); outline-offset:2px; }

.kt-console-notice { padding:8px 10px; font:12px/1.5 system-ui,sans-serif; background:var(--k-surface); color:var(--k-ink-3); border-bottom:1px solid var(--k-border); }
.kt-console-chevron { color:var(--k-ink-5); font-size:12px; }
.kt-console-inspector { padding:10px 12px 12px; background:var(--k-surface); border-bottom:1px solid var(--k-border); color:var(--k-ink-2); font:12px/1.5 system-ui,sans-serif; }
.kt-console-inspector-heading { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:10px; }
.kt-console-inspector-heading strong { font-size:12px; color:var(--k-ink-1); }
.kt-console-inspector-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr)); gap:12px; }
.kt-console-inspector-panel { min-width:0; }
.kt-console-inspector-panel h4 { margin:0 0 5px; font:600 11px/1.4 system-ui,sans-serif; color:var(--k-ink-3); }
.kt-console-inspector-panel pre { margin:0; padding:8px; max-height:240px; overflow:auto; background:var(--k-bg); border:1px solid var(--k-border); border-radius:5px; color:var(--k-ink-1); font:11px/1.5 ui-monospace,monospace; overflow-wrap:anywhere; white-space:pre-wrap; }
.kt-console-inspector-note { margin:8px 0 0; font-size:11px; color:var(--k-ink-4); }
.kt-console-row:focus-visible,.kt-console-button:focus-visible,.kt-console-filter-chip:focus-visible { outline:2px solid var(--k-blue,#4779d3); outline-offset:-2px; }
@container (max-width:700px) { .kt-console-row { grid-template-columns:90px 62px 52px minmax(0,1fr) 12px; gap:6px; } .kt-console-footer { flex-wrap:nowrap; padding:5px 8px; } .kt-console-footer-summary { flex:0 0 auto; } .kt-console-footer-actions { width:auto; margin-left:auto; flex-wrap:nowrap; } }
@container (max-width:420px) { .kt-console-row { grid-template-columns:75px 52px minmax(0,1fr) 12px; gap:5px; padding:5px 7px; } .kt-console-time { font-size:9px; } .kt-console-tag--level { display:none; } .kt-console-filter-chip { max-width:105px; padding:0 5px; } .kt-console-button { padding:5px 6px; } }
`;

function hhmmss(ms: number): string {
  return fmtTimeIST(ms);
}

// A compact console row, modeled on the reference screenshot. All labels
// derive from real backend/engine diagnostic kinds, never synthetic events.
export function terminalEventPresentation(ev: ActivityEvent) {
  const meta = KIND_META[ev.kind] ?? { level: 'INFO' as Level, emoji: '', label: ev.kind.toUpperCase() };
  const source = ev.kind.startsWith('ui_') ? 'App'
    : ev.kind.startsWith('net_') ? 'Network'
    : ev.kind.startsWith('srv_') ? 'Backend' : 'System';
  const category = ev.kind.startsWith('scan_') ? 'Scan'
    : ev.kind.startsWith('order_') ? 'Order'
    : ev.kind.startsWith('api_') ? 'ATM'
    : ev.kind.startsWith('srv_') ? 'Server'
    : ev.kind.startsWith('net_') ? 'Request'
    : ev.kind.startsWith('ui_') ? 'Console' : meta.label === 'INFO' ? 'Activity' : meta.label;
  const type = meta.level === 'WARN' ? 'Warn'
    : meta.level === 'ERROR' ? 'Error'
    : meta.level === 'SUCCESS' ? 'Success'
    : meta.level === 'DEBUG' ? 'Debug' : 'Log';
  return { source, category, type, level: meta.level };
}

function Line({ ev, t }: { ev: TerminalEvent; t: typeof THEME.dark }) {
  const view = terminalEventPresentation(ev);
  const [expanded,setExpanded] = useState(false);
  const [copied,setCopied] = useState('');
  const validTime = Number.isFinite(ev.ts_ms);
  const timestamp = validTime ? hhmmss(ev.ts_ms) + '.' + String(Math.abs(ev.ts_ms) % 1000).padStart(3, '0') : '—';
  const details = safeDiagnosticValue(ev.detail) as Record<string, unknown>;
  const overview = { timestamp_ist: timestamp, source: view.source, kind: ev.kind,
    severity: view.level, category: view.category, message: redactDiagnostic(ev.message) };
  const request = details.method ? { method: details.method, path: details.path,
    headers: details.request_headers ?? 'Not recorded',
    payload: details.request_payload ?? 'Not recorded' } : 'No request data recorded for this event.';
  const response = details.status !== undefined ? { status: details.status, duration_ms: details.duration_ms,
    correlation_id: details.correlation_id ?? 'Not recorded',
    headers: details.response_headers ?? 'Not recorded',
    payload: details.response_payload ?? details.payload_notice ?? 'Not recorded' }
    : 'No response data recorded for this event.';
  const sections = [
    ['Event', overview], ['Request · headers and payload', request],
    ['Response · headers and payload', response], ['Other metadata', details],
  ] as const;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(safeDiagnosticValue({ event: overview, details }), null, 2));
      setCopied('Copied');
    } catch { setCopied('Copy unavailable'); }
  };
  return <div className="kt-console-item">
    <button type="button" className="kt-console-row" data-level={view.level} data-source={view.source}
      aria-expanded={expanded} aria-label={'Inspect '+view.source+' event: '+redactDiagnostic(ev.message).slice(0,120)}
      onClick={() => setExpanded(value => !value)}>
      <time className="kt-console-time" dateTime={validTime ? new Date(ev.ts_ms).toISOString() : undefined}
        title="Event time (IST)">{timestamp}</time>
      <span className="kt-console-tag kt-console-tag--source">{view.source}</span>
      <span className="kt-console-tag kt-console-tag--level" data-level={view.level}>{view.type}</span>
      <span className="kt-console-message" style={{ color: view.level === 'ERROR' ? LEVEL_META.ERROR.color : t.text }}>
        {formatInstrumentText(redactDiagnostic(ev.message))}
      </span>
      <span className="kt-console-chevron" aria-hidden="true">{expanded ? '⌃' : '⌄'}</span>
    </button>
    {expanded && <section className="kt-console-inspector" aria-label="Terminal event details">
      <div className="kt-console-inspector-heading"><strong>Event details · {view.source}</strong>
        <button type="button" className="kt-console-button" aria-label="Copy event details JSON" onClick={copy}>
          {copied || 'Copy JSON'}
        </button>
      </div>
      <div className="kt-console-inspector-grid">
        {sections.map(([heading, value]) => <div className="kt-console-inspector-panel" key={heading}>
          <h4>{heading}</h4>
          <pre>{typeof value === 'string' ? value : JSON.stringify(value, null, 2)}</pre>
        </div>)}
      </div>
      <p className="kt-console-inspector-note">Only recorded fields are shown. Secret fields are redacted; only approved headers and bounded JSON payloads are captured.</p>
    </section>}
  </div>;
}

// Retain the terminal's legacy window controls for Mac Stage mode. The standard
// docked workspace hides this header via `.kite-terminal-window-header` because
// its shared pane chrome owns minimize/maximize/fullscreen there.
export const TERMINAL_MODE_KEY = 'kite_terminal_mode';
type TerminalMode = 'minimized' | 'normal' | 'partial' | 'full';
function readTerminalMode(): TerminalMode {
  const value = localStorage.getItem(TERMINAL_MODE_KEY);
  return value === 'minimized' || value === 'partial' || value === 'full' || value === 'normal' ? value : 'normal';
}

export function EngineTerminal({embedded = false}: {embedded?: boolean} = {}) {
  const { data } = useEngineActivity();
  // Subscribe to the verified /auth/me query without initiating another request.
  // getQueryData() is not reactive: an initially missing policy could permanently
  // hide administrator logs even after the signed-in session becomes available.
  // It carries the same queryFn as the owner of this key (WorkspaceRouter): a subscription with no
  // queryFn makes TanStack Query log "No queryFn was passed" and retry whenever the shared query is
  // refetched while this observer's options are the ones in force. enabled:false still means this
  // component never starts the request itself.
  const sessionPolicy = useQuery<{administrator?: boolean}>({
    queryKey: ['sterling-session-policy'],
    queryFn: () => api.get<{administrator?: boolean}>('/api/v1/auth/me'),
    enabled: false,
  });
  const isAdministrator = sessionPolicy.data?.administrator === true;
  // Server logs are opt-in (persisted) and only polled while enabled.
  const [showServerLogs, setShowServerLogs] = useState<boolean>(
    () => localStorage.getItem('kite_terminal_server_logs') === '1');
  const { data: serverLogs, error: serverLogError } = useEngineServerLogs(showServerLogs && isAdministrator);
  const frontendLogs=useFrontendDiagnostics();
  const [captureStart, setCaptureStart] = useState(Date.now());
  useEffect(() => {
    setDiagnosticDetailCapture(showServerLogs);
    return () => setDiagnosticDetailCapture(false);
  }, [showServerLogs]);
  const [logSource,setLogSource]=useSavedSelection<string>('terminal.source','engine');
  const [logLevel,setLogLevel]=useSavedSelection<string>('terminal.severity','all');
  const scrollRef = useRef<HTMLDivElement>(null);
  const appTheme = useTheme();
  const theme: Theme = appTheme === 'light' ? 'light' : 'dark';
  const followTail = useRef(true);
  // Read storage on every mount. The dock removes a minimized terminal from the
  // React tree, so a module-level snapshot can otherwise resurrect stale state
  // after a preset or Restore all has already switched it back to normal.
  const [mode, setModeState] = useState<TerminalMode>(readTerminalMode);
  // Client-side clear: hide every event up to this timestamp. New events still
  // stream in (server is the source of truth) — this just clears the view.
  const [clearedBefore, setClearedBefore] = useState(0);
  // Mount only recent console lines. The full event history remains in memory
  // for the signed diagnostics download, and older lines are user-accessible.
  const [visibleLogLimit, setVisibleLogLimit] = useState(120);

  const setMode = (next: TerminalMode) => {
    localStorage.setItem(TERMINAL_MODE_KEY, next);
    setModeState(next);
    window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: next }));
  };

  useEffect(() => {
    const syncMode = (event: Event) => {
      const next = (event as CustomEvent<TerminalMode>).detail;
      if (!['minimized', 'normal', 'partial', 'full'].includes(next)) return;
      localStorage.setItem(TERMINAL_MODE_KEY, next);
      setModeState(next);
    };
    window.addEventListener('kite-terminal-mode', syncMode);
    return () => window.removeEventListener('kite-terminal-mode', syncMode);
  }, []);

  const t = THEME[theme];

  // Preserve structured evidence; engine activity has no associated HTTP transaction.
  const serverEvents: TerminalEvent[] = showServerLogs && isAdministrator
    ? (serverLogs?.logs ?? []).map((l,i)=>({
      ts_ms:l.ts_ms,kind:SERVER_KIND[l.level] ?? 'srv_info',
      message:`${l.name}: ${l.message}`, entryId:`srv-${l.id ?? l.ts_ms}-${i}`,detail:{...l},
    })) : [];
  const diagnosticEvents: TerminalEvent[] = showServerLogs ? frontendLogs.map(l=>({
    ts_ms:l.ts_ms,
    kind:(SERVER_KIND[l.level === 'WARN' ? 'WARNING' : l.level] || 'srv_info')
      .replace('srv_',l.source === 'network' ? 'net_' : 'ui_'),
    message:l.message,entryId:`${l.source}-${l.id}`,detail:{...l},
  })) : [];
  const engineEvents: TerminalEvent[] = (data?.events ?? []).map((ev,i)=>({
    ...ev,entryId:`engine-${ev.ts_ms}-${i}`,
    detail:{kind:ev.kind,timestamp_ms:ev.ts_ms,
      availability:'Engine activity provides timestamp, kind and message; HTTP payload not recorded.'},
  }));
  const sourceOf = (ev:ActivityEvent) => ev.kind.startsWith('ui_') ? 'frontend'
    : ev.kind.startsWith('net_') ? 'network' : ev.kind.startsWith('srv_') ? 'backend' : 'engine';
  const events = [...engineEvents,...serverEvents,...diagnosticEvents]
    .filter(ev => (showServerLogs || sourceOf(ev) === 'engine') && (logSource === 'all' || sourceOf(ev) === logSource))
    .filter(ev => logLevel === 'all' || (KIND_META[ev.kind]?.level || 'INFO') === logLevel)
    .filter(ev => ev.ts_ms > clearedBefore)
    .sort((x,y)=>x.ts_ms-y.ts_ms);
  const olderLogCount = Math.max(0, events.length - visibleLogLimit);
  const displayedEvents = olderLogCount ? events.slice(-visibleLogLimit) : events;
  const exportLogs = () => {
    const content = diagnosticBundle(isAdministrator ? serverLogs?.logs : undefined, data?.events,
      isAdministrator ? serverLogError : 'administrator access required', captureStart);
    const url = URL.createObjectURL(new Blob([content], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url;
    link.download = `sterling-diagnostics-${new Date().toISOString().replace(/[:.]/g, '-')}.json`;
    link.click(); URL.revokeObjectURL(url);
  };
  const scanning = !!data?.scanning;

  const clearLog = () => {
    const latest = [...engineEvents, ...serverEvents, ...diagnosticEvents].reduce((m, ev) => Math.max(m, ev.ts_ms), 0);
    setClearedBefore(latest || clearedBefore + 1);
  };

  useEffect(() => { localStorage.setItem('kite_terminal_server_logs', showServerLogs ? '1' : '0'); }, [showServerLogs]);
  useEffect(() => {
    if (followTail.current && scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [events.length]);

  const dot = scanning ? k.green : data?.auto_scan ? k.blue : t.dim;
  const selectSource = (source: string) => {
    if (source !== 'engine' && !showServerLogs) {
      setCaptureStart(Date.now());
      setShowServerLogs(true);
    }
    setLogSource(source);
    setLogLevel('all');
  };

  return (
    <div className="kt-console" data-testid="sterling-terminal-console"
      style={{ height: !embedded && mode === 'minimized' ? 'auto' : '100%', fontFamily: MONO }}>
      <style>{KT_CSS}</style>
      {!embedded && mode === 'minimized' ? (
        <button type="button" className="kt-console-action" title="Expand terminal"
          style={{ minHeight: 30, textAlign: 'left' }} onClick={() => setMode('normal')}>
          <span className="kt-terminal-beacon" style={{ backgroundColor: dot, color: dot, marginRight: 6 }} aria-hidden="true">●</span> Terminal · {events.length} entries · Expand
        </button>
      ) : (
        <>
          <div ref={scrollRef} className="kt-console-list" role="log"
            aria-label="SterlingHQ terminal events" aria-live="off" onScroll={e => {
              const el = e.currentTarget;
              followTail.current = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
            }}>
            {showServerLogs && (!isAdministrator || serverLogError) && (
              <div className="kt-console-notice" role="status">
                {!isAdministrator ? 'Backend logs require an administrator account. System, app and network diagnostics remain available.'
                  : (serverLogError as Error & {status?:number})?.status === 403
                    ? 'Backend logs are restricted for this session. Administrator permission must be verified.'
                    : 'Backend log source temporarily unavailable. Other diagnostics remain active.'}
              </div>
            )}
            {events.length === 0
              ? <div style={{ padding: 12, color: t.dim }}>{showServerLogs ? 'No diagnostics match these filters.' : 'Waiting for background scan…'}</div>
              : displayedEvents.map(ev => <Line key={ev.entryId} ev={ev} t={t} />)}
          </div>
          <footer className="kt-console-footer" aria-label="Terminal controls">
            <div className="kt-console-footer-summary" title={scanning ? data?.scanning_label || 'Scanning' : data?.auto_scan ? 'Automatic scan enabled' : 'Scanner idle'}>
              <span className="kt-terminal-beacon" aria-hidden="true" style={{ backgroundColor: dot, color: dot, marginRight: 6 }}>●</span>
              <span className="kt-console-status-label">
                {scanning ? data?.scanning_label || 'Scanning…' : data?.auto_scan ? 'Auto scan' : 'Idle'}
              </span>
              <span className="kt-console-cursor" aria-hidden="true" style={{ marginLeft: 6, marginRight: 6 }} />
              <span className="kt-console-count" aria-label={events.length + ' matching terminal entries'}>{events.length} entries</span>
            </div>
            <div className="kt-console-footer-actions">
              <TerminalFilterMenu label="Log source" value={logSource} onChange={selectSource}
                choices={[
                  {value:'engine',label:'System'},{value:'frontend',label:'App'},
                  {value:'backend',label:'Backend'},{value:'network',label:'Network'},
                  {value:'all',label:'All sources'},
                ]}/>
              <TerminalFilterMenu label="Log severity" value={logLevel} onChange={setLogLevel}
                choices={[
                  {value:'all',label:'All levels'},{value:'DEBUG',label:'Debug'},
                  {value:'INFO',label:'Log'},{value:'SUCCESS',label:'Success'},
                  {value:'WARN',label:'Warnings'},{value:'ERROR',label:'Errors'},
                ]}/>
              <button type="button" className="kt-console-button" aria-label="Toggle diagnostics capture"
                title={showServerLogs ? 'Disable backend, app and network diagnostics' : 'Enable backend, app and network diagnostics'}
                aria-pressed={showServerLogs} onClick={() => {
                  if (!showServerLogs) setCaptureStart(Date.now());
                  setShowServerLogs(value => !value);
                  setLogSource(showServerLogs ? 'engine' : 'all');
                  setLogLevel('all');
                }}>{showServerLogs ? 'Capture on' : 'Capture'}</button>
              <button type="button" className="kt-console-button" aria-label="Download diagnostics capture"
                title="Export a bounded, redacted JSON diagnostic report" onClick={exportLogs}>Export</button>
              <button type="button" className="kt-console-button" aria-label="Clear terminal display"
                title="Hide displayed entries; does not delete server or trade records"
                onClick={clearLog} disabled={events.length === 0}>Clear</button>
              {olderLogCount > 0 && (
                <button type="button" className="kt-console-button" aria-label="Show older terminal entries"
                  title={olderLogCount + ' older entries are available'} onClick={() => {
                    followTail.current = false;
                    setVisibleLogLimit(n => n + 120);
                  }}>Older</button>
              )}
            </div>
          </footer>
        </>
      )}
    </div>
  );
}

export default EngineTerminal;
