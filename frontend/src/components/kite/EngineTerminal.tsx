import { formatInstrumentText } from '../../lib/instrument';
import {diagnosticBundle, redactDiagnostic, useFrontendDiagnostics} from '../../lib/diagnostics';
import { useSavedSelection } from '../../hooks/useSavedSelection';
import { fmtTimeIST } from '../../lib/format';
import React, { useEffect, useRef, useState } from 'react';
import { k } from '../../styles/kiteUI';
import { useTheme } from '../../store/useStore';
import { useEngineActivity, useEngineServerLogs } from '../../hooks/useSterlingKiteEngine';
import type { ActivityEvent } from '../../types/kiteEngine';

type Theme = 'dark' | 'light';

// Match the application theme; terminal-specific dark overrides were making
// the console unreadable when the operator selected Light or Europe.
const THEME = {
  dark: { bg: 'var(--k-bg)', headerBg: 'var(--k-surface)', border: 'var(--k-border)', text: 'var(--k-ink-1)', dim: 'var(--k-ink-5)', headTxt: 'var(--k-ink-1)', headDim: 'var(--k-ink-4)' },
  light: { bg: 'var(--k-bg)', headerBg: 'var(--k-surface)', border: 'var(--k-border)', text: 'var(--k-ink-1)', dim: 'var(--k-ink-5)', headTxt: 'var(--k-ink-1)', headDim: 'var(--k-ink-4)' },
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
  WARN:    { color: k.amber },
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


// Console styles and the indeterminate progress animation are scoped to the dock.
const KT_CSS = `
@keyframes kt-indet { 0% { transform: translateX(-100%); } 100% { transform: translateX(300%); } }
@keyframes kt-spinner { to { transform: rotate(360deg); } }
.kt-spin-glyph { display:inline-block; animation:kt-spinner .9s linear infinite; }
.kt-console { display:flex; flex-direction:column; min-height:0; min-width:0; height:100%; background:var(--k-bg); color:var(--k-ink-1); font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:11px; }
.kt-console-toolbar { display:flex; align-items:center; gap:10px; min-height:32px; padding:0 11px; background:var(--k-surface); border-bottom:1px solid var(--k-border); flex-shrink:0; }
.kt-console-action { color:var(--k-ink-3); background:transparent; border:0; border-radius:3px; padding:5px 6px; font:600 11px/1.15 system-ui,sans-serif; cursor:pointer; white-space:nowrap; }
.kt-console-action:hover { background:var(--k-surface-2); color:var(--k-ink-1); }
.kt-console-action:focus-visible,.kt-console-filter:focus-visible { outline:2px solid var(--k-brand); outline-offset:1px; }
.kt-console-list { min-height:0; flex:1 1 auto; overflow:auto; container-type:inline-size; scrollbar-gutter:stable; }
.kt-console-row { display:grid; grid-template-columns:94px 69px 59px 100px minmax(0,1fr); align-items:start; gap:9px; min-height:31px; padding:5px 9px; border-bottom:1px solid var(--k-border); color:var(--k-ink-2); line-height:1.6; }
.kt-console-row:hover { background:var(--k-surface-2); }
.kt-console-row[data-level="WARN"] { background:color-mix(in srgb, var(--k-warning,#d09a36) 6%, var(--k-bg)); }
.kt-console-row[data-level="ERROR"] { background:color-mix(in srgb, var(--k-red,#d84545) 7%, var(--k-bg)); }
.kt-console-time { color:var(--k-ink-5); font-size:10px; font-variant-numeric:tabular-nums; white-space:nowrap; }
.kt-console-tag { display:inline-block; width:max-content; max-width:100%; border-radius:3px; padding:1px 5px; font:600 10px/1.45 system-ui,sans-serif; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; background:var(--k-surface-2); color:var(--k-ink-3); }
.kt-console-tag--source { background:color-mix(in srgb, var(--k-blue,#4779d3) 12%, var(--k-bg)); color:var(--k-blue,#4779d3); }
.kt-console-tag--level[data-level="WARN"] { background:color-mix(in srgb, var(--k-warning,#d09a36) 15%, var(--k-bg)); color:var(--k-ink-1); }
.kt-console-tag--level[data-level="ERROR"] { background:color-mix(in srgb, var(--k-red,#d84545) 14%, var(--k-bg)); color:var(--k-red,#d84545); }
.kt-console-message { min-width:0; overflow-wrap:anywhere; white-space:pre-wrap; color:var(--k-ink-1); }
.kt-console-filters { display:flex; align-items:center; flex-wrap:wrap; column-gap:10px; row-gap:3px; min-height:30px; padding:3px 8px; flex-shrink:0; background:var(--k-surface); border-top:1px solid var(--k-border); font:11px/1.4 system-ui,sans-serif; }
.kt-console-filtergroup { display:flex; align-items:center; gap:3px; min-width:0; }
.kt-console-filterlabel { font-weight:600; font-size:10px; color:var(--k-ink-4); margin-right:2px; }
.kt-console-filter { padding:3px 6px; border:1px solid transparent; border-radius:3px; background:transparent; color:var(--k-ink-4); cursor:pointer; font:500 10px/1.2 system-ui,sans-serif; white-space:nowrap; }
.kt-console-filter[aria-pressed="true"] { color:var(--k-ink-1); background:var(--k-bg); border-color:var(--k-border-strong-3); font-weight:700; }
.kt-console-filter:hover { color:var(--k-ink-1); }
.kt-console-advanced { display:flex; gap:7px; align-items:center; flex-wrap:wrap; flex-shrink:0; padding:6px 9px; border-bottom:1px solid var(--k-border); color:var(--k-ink-3); font:11px/1.4 system-ui,sans-serif; background:var(--k-surface); }
.kt-console-advanced select,.kt-console-advanced button { background:var(--k-bg); color:var(--k-ink-1); border:1px solid var(--k-border-strong-3); border-radius:4px; padding:3px 7px; font:inherit; }
@container (max-width:700px) { .kt-console-row { grid-template-columns:90px 62px 52px minmax(0,1fr); gap:6px; } .kt-console-category { display:none; } }
@container (max-width:420px) { .kt-console-row { grid-template-columns:75px 52px minmax(0,1fr); gap:5px; padding:5px 7px; } .kt-console-time { font-size:9px; } .kt-console-tag--level { display:none; } }
@media (prefers-reduced-motion:reduce) { .kt-spin-glyph { animation:none; } }
`;

function hhmmss(ms: number): string {
  return fmtTimeIST(ms);
}

function fmtCountdown(nextMs: number): string {
  if (!nextMs) return '—';
  const s = Math.max(0, Math.round((nextMs - Date.now()) / 1000));
  if (s <= 0) return 'due now';
  return s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`;
}

// Pull an "x / y" fraction out of the scanning label (e.g. "Scanning 12/50…")
// for a determinate progress bar. Returns null when no fraction is present.
function parseProgress(label?: string): { done: number; total: number; pct: number } | null {
  if (!label) return null;
  const m = label.match(/(\d+)\s*\/\s*(\d+)/);
  if (!m) return null;
  const done = Number(m[1]);
  const total = Number(m[2]);
  if (!total || total < done) return null;
  return { done, total, pct: Math.min(100, Math.round((done / total) * 100)) };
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

function Line({ ev, t }: { ev: ActivityEvent; t: typeof THEME.dark }) {
  const view = terminalEventPresentation(ev);
  const validTime = Number.isFinite(ev.ts_ms);
  const timestamp = validTime
    ? hhmmss(ev.ts_ms) + '.' + String(Math.abs(ev.ts_ms) % 1000).padStart(3, '0')
    : '—';
  return (
    <div className="kt-console-row" data-level={view.level} data-source={view.source}>
      <time className="kt-console-time" dateTime={validTime ? new Date(ev.ts_ms).toISOString() : undefined}
        title="Event time (IST)">{timestamp}</time>
      <span className="kt-console-tag kt-console-tag--source">{view.source}</span>
      <span className="kt-console-tag kt-console-tag--level" data-level={view.level}>{view.type}</span>
      <span className="kt-console-tag kt-console-category" title={view.category}>{view.category}</span>
      <span className="kt-console-message" style={{ color: view.level === 'ERROR' ? LEVEL_META.ERROR.color : t.text }}>
        {formatInstrumentText(ev.message)}
      </span>
    </div>
  );
}

// ── Progress bar ─────────────────────────────────────────────────────────────
function ProgressBar({ label, t }: { label?: string; t: typeof THEME.dark }) {
  const prog = parseProgress(label);
  return (
    <div style={{ position: 'relative', height: 3, background: t.border, overflow: 'hidden', flexShrink: 0 }}>
      {prog ? (
        <div style={{
          height: '100%', width: `${prog.pct}%`, background: k.green,
          boxShadow: `0 0 6px ${k.green}`, transition: 'width .35s ease',
        }} />
      ) : (
        // Indeterminate: a travelling stripe.
        <div style={{
          position: 'absolute', top: 0, left: 0, height: '100%', width: '35%',
          background: `linear-gradient(90deg, transparent, ${k.green}, transparent)`,
          animation: 'kt-indet 1.1s linear infinite',
        }} />
      )}
    </div>
  );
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

export function EngineTerminal() {
  const { data } = useEngineActivity();
  // Server logs are opt-in (persisted) and only polled while enabled.
  const [showServerLogs, setShowServerLogs] = useState<boolean>(
    () => localStorage.getItem('kite_terminal_server_logs') === '1');
  const { data: serverLogs, error: serverLogError } = useEngineServerLogs(showServerLogs);
  const frontendLogs=useFrontendDiagnostics();
  const [captureStart, setCaptureStart] = useState(Date.now());
  const [backendFailure, setBackendFailure] = useState<ActivityEvent | null>(null);
  useEffect(() => {
    setBackendFailure(serverLogError ? { ts_ms: Date.now(), kind: 'srv_error',
      message: 'Backend logs unavailable: ' + redactDiagnostic(String(serverLogError)) } : null);
  }, [serverLogError]);
  const [logSource,setLogSource]=useSavedSelection<string>('terminal.source','engine');
  const [typeFilter,setTypeFilter]=useState<'all' | 'WARN' | 'ERROR'>('all');
  const [showLogViews,setShowLogViews]=useState(false);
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
  // Merge engine activity with real server logs (when enabled), ordered by time.
  const serverEvents: ActivityEvent[] = showServerLogs
    ? (serverLogs?.logs ?? []).map((l) => ({
        ts_ms: l.ts_ms,
        kind: SERVER_KIND[l.level] ?? 'srv_info',
        message: `Backend · ${l.name}: ${l.message}`,
      }))
    : [];
  const diagnosticEvents: ActivityEvent[] = showServerLogs ? [...serverEvents, ...frontendLogs.map(l => ({
    ts_ms: l.ts_ms,
    kind: (SERVER_KIND[l.level === 'WARN' ? 'WARNING' : l.level] || 'srv_info').replace('srv_', l.source === 'network' ? 'net_' : 'ui_'),
    message: `${l.source === 'network' ? 'Network' : 'Frontend'}: ${l.message}`,
  })), ...(backendFailure ? [backendFailure] : [])] : [];
  const sourceOf = (ev: ActivityEvent) => ev.kind.startsWith('ui_') ? 'frontend' : ev.kind.startsWith('net_') ? 'network' : ev.kind.startsWith('srv_') ? 'backend' : 'engine';
  const events = [...(data?.events ?? []), ...diagnosticEvents]
    .filter(ev => (showServerLogs || sourceOf(ev) === 'engine') && (logSource === 'all' || sourceOf(ev) === logSource))
    .filter(ev => logLevel === 'all' || (KIND_META[ev.kind]?.level || 'INFO') === logLevel)
    .filter(ev => typeFilter === 'all' || (KIND_META[ev.kind]?.level || 'INFO') === typeFilter)
    .filter(ev => ev.ts_ms > clearedBefore)
    .sort((a, b) => a.ts_ms - b.ts_ms);
  const olderLogCount = Math.max(0, events.length - visibleLogLimit);
  const displayedEvents = olderLogCount ? events.slice(-visibleLogLimit) : events;
  const exportLogs = () => {
    const content = diagnosticBundle(serverLogs?.logs, data?.events, serverLogError, captureStart);
    const url = URL.createObjectURL(new Blob([content], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url;
    link.download = `sterling-diagnostics-${new Date().toISOString().replace(/[:.]/g, '-')}.json`;
    link.click(); URL.revokeObjectURL(url);
  };
  const scanning = !!data?.scanning;

  const clearLog = () => {
    const latest = [...(data?.events ?? []), ...diagnosticEvents].reduce((m, ev) => Math.max(m, ev.ts_ms), 0);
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
      style={{ height: mode === 'minimized' ? 'auto' : '100%', fontFamily: MONO }}>
      <style>{KT_CSS}</style>
      {mode === 'minimized' ? (
        <button type="button" className="kt-console-action" title="Expand terminal"
          style={{ minHeight: 30, textAlign: 'left' }} onClick={() => setMode('normal')}>
          <span style={{ color: dot }}>●</span> Terminal · {events.length} entries · Expand
        </button>
      ) : (
        <>
          <div className="kt-console-toolbar" aria-label="Terminal event actions">
            <button type="button" className="kt-console-action" onClick={clearLog}
              title="Hide displayed entries; does not delete server or trade records"
              disabled={events.length === 0} style={{ opacity: events.length ? 1 : .55 }}>
              Dismiss all
            </button>
            <span style={{ height: 14, borderLeft: '1px solid var(--k-border)' }} aria-hidden="true" />
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, minWidth: 0, overflow: 'hidden', whiteSpace: 'nowrap', color: t.dim, fontSize: 10 }}>
              <span aria-hidden="true" style={{ color: dot }}>●</span>
              {scanning ? data?.scanning_label || 'Scanning…' : data?.auto_scan ? 'Auto scan' : 'Idle'}
              {!scanning && data?.last_scan_ms ? ' · Last ' + hhmmss(data.last_scan_ms) : ''}
              {!scanning && data?.auto_scan && data?.next_scan_ms ? ' · Next ' + fmtCountdown(data.next_scan_ms) : ''}
            </span>
            <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', flexShrink: 0, gap: 8 }}>
              <span title="Visible entries" style={{ color: t.dim, fontVariantNumeric: 'tabular-nums' }} aria-label={events.length + ' visible terminal events'}>
                <span aria-hidden="true" style={{ color: k.blue }}>ⓘ</span> {events.length}
              </span>
              <button type="button" className="kt-console-action" onClick={() => setMode('minimized')}
                title="Minimize terminal" aria-label="Minimize terminal">⌄</button>
            </div>
          </div>
          {scanning && <ProgressBar label={data?.scanning_label} t={t} />}
          {showLogViews && (
            <div className="kt-console-advanced" role="group" aria-label="Terminal log views">
              {([['engine','Engine activity'],['backend','Backend logs'],['frontend','Frontend logs'],
                ['network','Network logs'],['all','All logs']] as const).map(([source,label]) => (
                <button key={source} type="button" aria-pressed={logSource === source}
                  onClick={() => selectSource(source)}>{label}</button>
              ))}
            </div>
          )}
          {showServerLogs && (
            <div className="kt-console-advanced" role="group" aria-label="Diagnostics controls">
              <strong>Diagnostics</strong>
              <select aria-label="Log source" value={logSource} onChange={e => setLogSource(e.target.value)}>
                <option value="all">All sources</option><option value="engine">System</option>
                <option value="frontend">App</option><option value="backend">Backend</option>
                <option value="network">Network</option>
              </select>
              <select aria-label="Log severity" value={logLevel} onChange={e => { setLogLevel(e.target.value); setTypeFilter('all'); }}>
                {['all','DEBUG','INFO','SUCCESS','WARN','ERROR'].map(level => <option key={level} value={level}>
                  {level === 'all' ? 'All levels' : level}
                </option>)}
              </select>
              <button type="button" onClick={exportLogs}>Download capture</button>
              <span style={{ color: t.dim }}>Read-only · bounded capture</span>
            </div>
          )}
          <div ref={scrollRef} className="kt-console-list" role="log"
            aria-label="Sterling terminal events" aria-live="off" onScroll={e => {
              const el = e.currentTarget;
              followTail.current = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
            }}>
            {olderLogCount > 0 && (
              <button type="button" className="kt-console-action" onClick={() => {
                followTail.current = false;
                setVisibleLogLimit(n => n + 120);
              }}>Show older logs ({olderLogCount} available)</button>
            )}
            {events.length === 0
              ? <div style={{ padding: 12, color: t.dim }}>{showServerLogs ? 'No diagnostics match these filters.' : 'Waiting for background scan…'}</div>
              : displayedEvents.map((ev, i) => <Line key={ev.ts_ms + ':' + i} ev={ev} t={t} />)}
          </div>
          <div className="kt-console-filters" aria-label="Terminal filters">
            <div className="kt-console-filtergroup" role="group" aria-label="Filter event type">
              <span className="kt-console-filterlabel">Types:</span>
              {([['all','Log'],['WARN','Warnings'],['ERROR','Errors']] as const).map(([value,label]) => (
                <button key={value} type="button" className="kt-console-filter" aria-pressed={typeFilter === value}
                  onClick={() => { setTypeFilter(value); setLogLevel('all'); }}>{label}</button>
              ))}
            </div>
            <span style={{ height: 13, borderLeft: '1px solid var(--k-border)' }} aria-hidden="true" />
            <div className="kt-console-filtergroup" role="group" aria-label="Filter event source">
              <span className="kt-console-filterlabel">Sources:</span>
              {([['engine','System'],['frontend','App'],['backend','Backend'],
                ['network','Network'],['all','All']] as const).map(([source,label]) => (
                <button key={source} type="button" className="kt-console-filter"
                  aria-pressed={logSource === source}
                  onClick={() => selectSource(source)}>{label}</button>
              ))}
            </div>
            <div style={{ marginLeft: 'auto', display: 'flex', gap: 4, alignItems: 'center' }}>
              <button type="button" className="kt-console-filter" aria-label="Terminal log views"
                title="Engine, backend, frontend and network log views" aria-expanded={showLogViews}
                onClick={() => setShowLogViews(v => !v)}>Views</button>
              <button type="button" className="kt-console-filter" aria-label="Toggle diagnostics"
                title={showServerLogs ? 'Stop diagnostic capture' : 'Capture backend, app and network logs'}
                aria-pressed={showServerLogs} onClick={() => {
                  if (!showServerLogs) setCaptureStart(Date.now());
                  setShowServerLogs(v => !v);
                  setLogSource(showServerLogs ? 'engine' : 'all');
                  setLogLevel('all');
                }}>{showServerLogs ? 'Capture on' : 'Capture'}</button>
              <button type="button" className="kt-console-filter" title="Clear terminal" onClick={clearLog}
                disabled={events.length === 0}>Clear</button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default EngineTerminal;
