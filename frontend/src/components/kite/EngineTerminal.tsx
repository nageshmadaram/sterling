import { formatInstrumentText } from '../../lib/instrument';
import {diagnosticBundle, redactDiagnostic, useFrontendDiagnostics} from '../../lib/diagnostics';
import { useSavedSelection } from '../../hooks/useSavedSelection';
import { fmtTimeIST } from '../../lib/format';
import React, { useEffect, useRef, useState } from 'react';
import { k } from '../../styles/kiteUI';
import { useEngineActivity, useEngineServerLogs } from '../../hooks/useSterlingKiteEngine';
import type { ActivityEvent } from '../../types/kiteEngine';
import './engineTerminal.css';

type Theme = 'dark' | 'light';

const THEME = {
  dark: { bg: '#0b0b0b', headerBg: '#111', border: '#1f1f1f', text: '#d8d8d8', dim: 'var(--k-ink-5)', headTxt: 'var(--k-hairline-3)', headDim: 'var(--k-faint-3)' },
  light: { bg: 'var(--k-bg)', headerBg: 'var(--k-surface)', border: 'var(--k-border)', text: 'var(--k-ink-1)', dim: 'var(--k-dim)', headTxt: '#222', headDim: 'var(--k-ink-4)' },
};

// One monospace stack for the whole terminal so log lines read like real logs.
// ── Log levels (color-coded) ────────────────────────────────────────────────
// Standard severity ladder. `color` is resolved against app tokens; DEBUG falls
// back to the theme's dim grey so it recedes.
type Level = 'DEBUG' | 'INFO' | 'SUCCESS' | 'WARN' | 'ERROR';

// Each event `kind` maps to a level + a kind-specific emoji/label. `banner: true`
// kinds render as full-width section dividers rather than ordinary log lines.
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


// Injected once — keyframes for the indeterminate progress stripe and the
// banner sheen. Inline styles can't express @keyframes.
const KT_CSS = `
@keyframes kt-indet { 0% { transform: translateX(-100%); } 100% { transform: translateX(300%); } }
@keyframes kt-banner-in { from { opacity: 0; } to { opacity: 1; } }
@keyframes kt-spinner { to { transform: rotate(360deg); } }
.kt-spin-glyph { display: inline-block; animation: kt-spinner .9s linear infinite; }
@media (prefers-reduced-motion: reduce) { .kt-spin-glyph { animation: none; } }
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

// The event-console reference uses one consistent row grammar for all events.
// Source and severity are semantic; there are no decorative emoji in the log.
function eventSource(ev: ActivityEvent): 'engine' | 'backend' | 'frontend' | 'network' {
  if (ev.kind.startsWith('srv_')) return 'backend';
  if (ev.kind.startsWith('ui_')) return 'frontend';
  if (ev.kind.startsWith('net_')) return 'network';
  return 'engine';
}
type EventCategory = 'activity' | 'orders' | 'issues';
function isOrderEvent(ev: ActivityEvent): boolean {
  return /^(order_|api_(entry|filled|exit|stop|order_failed|blocked|adopted))/.test(ev.kind);
}
function isIssueEvent(ev: ActivityEvent): boolean {
  const level = KIND_META[ev.kind]?.level;
  return level === 'WARN' || level === 'ERROR';
}
function eventCategory(ev: ActivityEvent): EventCategory {
  if (isIssueEvent(ev)) return 'issues';
  return isOrderEvent(ev) ? 'orders' : 'activity';
}
function matchesEventType(ev: ActivityEvent, type: 'all' | EventCategory): boolean {
  if (type === 'all') return true;
  if (type === 'orders') return isOrderEvent(ev);
  if (type === 'issues') return isIssueEvent(ev);
  return !isOrderEvent(ev) && !isIssueEvent(ev);
}
function eventTime(ms: number): string {
  return `${hhmmss(ms)}.${new Date(ms).getMilliseconds().toString().padStart(3, '0')}`;
}
function EventRow({ ev, expandDetails }: { ev: ActivityEvent; expandDetails: boolean }) {
  const meta: { level: Level; label: string; banner?: boolean } = KIND_META[ev.kind] ?? { level: 'INFO', label: ev.kind.toUpperCase() };
  const source = eventSource(ev);
  const sourceLabel = source === 'engine' ? 'Engine' : source === 'backend' ? 'Backend' : source === 'frontend' ? 'Frontend' : 'Network';
  const category = eventCategory(ev);
  const typeLabel = category === 'orders' ? 'Order' : meta.banner ? 'Event' : meta.level === 'ERROR' ? 'Error' : meta.level === 'WARN' ? 'Warning' : 'Log';
  const formatted = formatInstrumentText(ev.message);
  const showKind = meta.banner || category === 'orders' || ev.kind.startsWith('api_');
  const [heading, ...detailLines] = formatted.split(/\r?\n/);
  return (
    <div className="etc-row" role="listitem" data-level={meta.level} data-event-kind={ev.kind}>
      <time className="etc-time" dateTime={new Date(ev.ts_ms).toISOString()}>{eventTime(ev.ts_ms)}</time>
      <span className="etc-source" data-source={source}>{sourceLabel}</span>
      <span className="etc-kind" data-level={meta.level} title={meta.label}>{typeLabel}</span>
      <div className="etc-message">
        {showKind && <strong className="etc-message-kind">{meta.label} · </strong>}
        <span className="etc-title">{heading}</span>
        {detailLines.length > 0 && <details key={expandDetails ? 'expanded' : 'collapsed'} open={expandDetails}>
          <summary>{detailLines.length} additional {detailLines.length === 1 ? 'line' : 'lines'}</summary>
          <pre>{detailLines.join('\n')}</pre>
        </details>}
      </div>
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
  const [logSource,setLogSource]=useSavedSelection<string>('terminal.source','all');
  const [showLogViews,setShowLogViews]=useState(false);
  const [eventType, setEventType] = useState<'all' | EventCategory>('all');
  const [expandDetails, setExpandDetails] = useState(true);
  const [logLevel,setLogLevel]=useSavedSelection<string>('terminal.severity','all');
  const scrollRef = useRef<HTMLDivElement>(null);
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem('kite_terminal_theme');
    if (saved === 'dark' || saved === 'light') return saved;
    const base = document.documentElement.dataset.theme;
    return base === 'dark' || base === 'grey' ? 'dark' : 'light';
  });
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
  const sourceOf = eventSource;
  const events = [...(data?.events ?? []), ...diagnosticEvents]
    .filter(ev => !showServerLogs || logSource === 'all' || sourceOf(ev) === logSource)
    .filter(ev => !showServerLogs || logLevel === 'all' || (KIND_META[ev.kind]?.level || 'INFO') === logLevel)
    .filter(ev => matchesEventType(ev, eventType))
    .filter(ev => ev.ts_ms > clearedBefore)
    .sort((a, b) => a.ts_ms - b.ts_ms);
  const olderLogCount = Math.max(0, events.length - visibleLogLimit);
  const displayedEvents = olderLogCount ? events.slice(-visibleLogLimit) : events;
  const activeLogSource = showServerLogs ? logSource : 'engine';
  const selectLogSource = (source: string) => {
    if (source !== 'engine' && !showServerLogs) setCaptureStart(Date.now());
    setShowServerLogs(source !== 'engine');
    setLogSource(source);
    setLogLevel('all');
  };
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

  useEffect(() => { localStorage.setItem('kite_terminal_theme', theme); }, [theme]);
  useEffect(() => { localStorage.setItem('kite_terminal_server_logs', showServerLogs ? '1' : '0'); }, [showServerLogs]);
  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [events.length]);

  const dot = scanning ? k.green : data?.auto_scan ? k.blue : t.dim;
  const btnStyle = { background: 'none', border: 'none', color: t.headDim, cursor: 'pointer', padding: '2px 6px', display: 'flex', alignItems: 'center', justifyContent: 'center' };

  return (
    <div className="sterling-event-console" data-console-theme={theme} style={{
      height: mode === 'minimized' ? 'auto' : '100%',
      flexShrink: 0,
    }}>
      <style>{KT_CSS}</style>
      {mode !== 'minimized' && (
        <div className="kite-terminal-window-header" style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '6px 14px', borderBottom: `1px solid ${t.border}`, background: t.headerBg, fontSize: 11, color: t.headDim, flexShrink: 0 }}>
          <span style={{ fontWeight: 600, color: t.headTxt, display: 'inline-flex', alignItems: 'center', gap: 6 }}><span>🖥️</span> STERLING KITE TERMINAL</span>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginLeft: 'auto' }}>
            <button onClick={() => setMode('minimized')} title="Minimize" style={btnStyle}><svg width="12" height="12" viewBox="0 0 24 24"><line x1="4" y1="12" x2="20" y2="12" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg></button>
            <button onClick={() => setMode(mode === 'partial' ? 'normal' : 'partial')} title="Partial Full Screen" style={btnStyle}><svg width="12" height="12" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" rx="2"/></svg></button>
            <button onClick={() => setMode(mode === 'full' ? 'normal' : 'full')} title="Full Screen" style={btnStyle}><svg width="12" height="12" viewBox="0 0 24 24"><path d="M4 8V4h4m8 0h4v4m0 8v4h-4m-8 0H4v-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg></button>
          </div>
        </div>
      )}
      {/* PROGRESS BAR — visible only while scanning */}
      {mode !== 'minimized' && scanning && <ProgressBar label={data?.scanning_label} t={t} />}

      {mode !== 'minimized' && <div className="etc-toolbar" role="toolbar" aria-label="Terminal event actions">
        <strong className="etc-toolbar-label">Event log</strong>
        <button className="etc-action etc-dismiss" type="button" onClick={clearLog} disabled={events.length === 0} title="Dismiss visible events; new events will continue arriving">Dismiss all</button>
        <span className="etc-toolbar-spacer" />
        <span className="etc-count" role="status">{events.length} {events.length === 1 ? 'event' : 'events'}</span>
        <button type="button" className="etc-action" aria-pressed={!expandDetails} onClick={() => setExpandDetails(value => !value)}>{expandDetails ? 'Collapse details' : 'Expand details'}</button>
      </div>}
      {mode !== 'minimized' && showLogViews && <div role="group" aria-label="Terminal log views" className="etc-diagnostics">
        {[['engine','Engine activity'],['backend','Backend logs'],['frontend','Frontend logs'],['network','Network logs'],['all','All logs']].map(([source,label])=><button key={source} type="button" aria-pressed={(showServerLogs?logSource:'engine')===source} onClick={()=>{if(source!=='engine'&&!showServerLogs)setCaptureStart(Date.now());setShowServerLogs(source!=='engine');setLogSource(source);setLogLevel('all');}} style={{border:`1px solid ${t.border}`,borderRadius:4,background:(showServerLogs?logSource:'engine')===source?`${k.blue}1f`:'none',color:t.text,padding:'4px 8px',cursor:'pointer'}}>{label}</button>)}
      </div>}
      {/* LOG AREA */}
      {mode !== 'minimized' && showServerLogs && <div className="etc-diagnostics">
        <strong>Diagnostics</strong>
        <select aria-label="Log source" value={logSource} onChange={e=>setLogSource(e.target.value)}><option value="all">All sources</option><option value="engine">Engine</option><option value="network">Network / streams</option><option value="frontend">Frontend</option><option value="backend">Backend</option></select>
        <select aria-label="Log severity" value={logLevel} onChange={e=>setLogLevel(e.target.value)}>{['all','DEBUG','INFO','WARN','ERROR'].map(l=><option key={l} value={l}>{l==='all'?'All levels':l}</option>)}</select>
        <button type="button" onClick={exportLogs}>Download capture</button><span style={{color:t.dim}}>Bounded capture · backend uses its configured log level</span>
      </div>}
      {mode !== 'minimized' && <div ref={scrollRef} className="etc-log-area" role="region" aria-label="Terminal event history">
        {olderLogCount > 0 && <button className="etc-load-more" type="button" onClick={() => setVisibleLogLimit(n => n + 120)}>
          Show older logs ({olderLogCount} available)
        </button>}
        {events.length === 0 ? (
          <div className="etc-empty">{showServerLogs ? 'No diagnostics match these filters.' : 'Waiting for background scan…'}</div>
        ) : (
          <div className="etc-log-list" role="list" aria-label="Terminal events">
            {displayedEvents.map((ev, i) => <EventRow key={`${ev.ts_ms}:${i}`} ev={ev} expandDetails={expandDetails} />)}
          </div>
        )}
      </div>}
      {mode !== 'minimized' && <div className="etc-filterbar" aria-label="Terminal event filters">
        <div className="etc-filter-group" role="group" aria-label="Event types">
          <span className="etc-filter-title">Types:</span>
          {([['all','All'],['activity','Activity'],['orders','Orders'],['issues','Issues']] as const).map(([value,label]) =>
            <button key={value} type="button" className="etc-filter" aria-pressed={eventType===value}
              onClick={() => setEventType(value)}>{label}</button>)}
        </div>
        <span className="etc-divider" aria-hidden="true" />
        <div className="etc-filter-group" role="group" aria-label="Event sources">
          <span className="etc-filter-title">Sources:</span>
          {([['engine','Engine'],['all','All'],['backend','Backend'],['frontend','Frontend'],['network','Network']] as const).map(([value,label]) =>
            <button key={value} type="button" className="etc-filter" aria-pressed={activeLogSource===value}
              onClick={() => selectLogSource(value)}>{label}</button>)}
        </div>
      </div>}

      {/* FOOTER */}
      <div
        onClick={() => setMode(mode === 'minimized' ? 'normal' : 'minimized')}
        title={mode === 'minimized' ? 'Expand terminal' : 'Minimize terminal'}
        className="etc-statusbar" style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '5px 14px', color: 'var(--etc-muted)', marginTop: 'auto', cursor: 'pointer', fontSize: 11 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 600, color: t.headTxt }}>
          <span style={{ width: 7, height: 7, borderRadius: '50%', background: dot, boxShadow: scanning ? `0 0 5px ${k.green}` : 'none', flexShrink: 0 }} />
          TERMINAL
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: scanning ? k.green : data?.auto_scan ? k.orange : t.headDim, fontWeight: scanning ? 600 : 400 }}>
          {scanning && <span className="kt-spin-glyph" aria-hidden="true" style={{ fontSize: 12, lineHeight: 1 }}>◌</span>}
          {scanning ? data?.scanning_label || 'scanning…' : data?.auto_scan ? '🤖 auto' : '💤 idle'}
        </span>
        {!scanning && <span style={{ color: t.dim }}>🕐 last {data?.last_scan_ms ? hhmmss(data.last_scan_ms) : '—'}</span>}
        {!scanning && data?.auto_scan && <span style={{ color: t.dim }}>⏭️ next {fmtCountdown(data?.next_scan_ms ?? 0)}</span>}
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 10 }}>
          {/* Theme toggle — icon only (shows the mode you'll switch to) */}
          <button
            onClick={(e) => { e.stopPropagation(); setTheme(theme === 'dark' ? 'light' : 'dark'); }}
            title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
            style={{ background: 'none', border: `1px solid ${t.border}`, color: t.headDim, borderRadius: 4, padding: '2px 6px', cursor: 'pointer', display: 'flex', alignItems: 'center' }}
          >
            {theme === 'dark' ? (
              // sun
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
              </svg>
            ) : (
              // moon
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
              </svg>
            )}
          </button>
          <button type="button" aria-label="Terminal log views" aria-expanded={showLogViews} title="Engine, backend, frontend and network log views" onClick={e=>{e.stopPropagation();setShowLogViews(v=>!v);setMode('normal');}} style={{background:showLogViews?`${k.blue}1f`:'none',border:`1px solid ${t.border}`,color:showLogViews?k.blue:t.headDim,borderRadius:4,padding:'2px 6px',cursor:'pointer',display:'flex',alignItems:'center'}}>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 5h16M4 10h16M4 15h10M4 20h10"/><path d="m18 15 3 2.5-3 2.5"/></svg>
          </button>
          {/* Server logs toggle — interleave real backend logs into the terminal */}
          <button
            onClick={(e) => { e.stopPropagation(); if (!showServerLogs) setCaptureStart(Date.now()); setShowServerLogs((v) => !v); setLogSource('all');setLogLevel('all');setMode('normal'); }}
            aria-label="Toggle diagnostics"
            title={showServerLogs ? 'Stop diagnostic capture' : 'Capture frontend, backend and network diagnostics'}
            aria-pressed={showServerLogs}
            style={{
              background: showServerLogs ? `${k.blue}1f` : 'none',
              border: `1px solid ${showServerLogs ? k.blue : t.border}`,
              color: showServerLogs ? k.blue : t.headDim,
              borderRadius: 4, padding: '2px 6px', cursor: 'pointer', display: 'flex', alignItems: 'center',
            }}
          >
            {/* server / stacked-disks icon */}
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="4" width="18" height="6" rx="1.5" />
              <rect x="3" y="14" width="18" height="6" rx="1.5" />
              <line x1="6.5" y1="7" x2="6.5" y2="7" /><line x1="6.5" y1="17" x2="6.5" y2="17" />
            </svg>
          </button>
          {/* Clear terminal — clear/eraser icon (not delete) */}
          <button
            onClick={(e) => { e.stopPropagation(); clearLog(); }}
            title="Clear terminal"
            disabled={events.length === 0}
            style={{ background: 'none', border: `1px solid ${t.border}`, color: t.headDim, borderRadius: 4, padding: '2px 6px', cursor: events.length === 0 ? 'default' : 'pointer', opacity: events.length === 0 ? 0.4 : 1, display: 'flex', alignItems: 'center' }}
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20 20H7L3 16a1.5 1.5 0 0 1 0-2.1l8-8a1.5 1.5 0 0 1 2.1 0l6 6a1.5 1.5 0 0 1 0 2.1L13.5 20" />
              <line x1="7" y1="20" x2="20" y2="20" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}

export default EngineTerminal;
