import { useEffect, useRef, useState, type RefObject } from 'react';
import { usePaneRefresh } from './RefreshScope';
import './refresh.css';

/** Data older than this offers a refresh instead of just showing its age. */
export const STALE_AFTER_MS = 60_000;
const PULL_THRESHOLD = 64;

export function ageLabel(updatedAt: number, now: number): string {
  if (!updatedAt) return '';
  const s = Math.max(0, Math.round((now - updatedAt) / 1000));
  if (s < 5) return 'now';
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h`;
}

function useNow(intervalMs = 10_000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), intervalMs); return () => window.clearInterval(t); }, [intervalMs]);
  return now;
}

/**
 * Pane-header freshness: a quiet age that becomes a one-tap Refresh only when the
 * section's data is stale or failed. No permanent refresh icons.
 */
export function PaneFreshness({ title }: { title: string }) {
  const pane = usePaneRefresh();
  const now = useNow();
  if (!pane || (!pane.updatedAt && !pane.fetching && !pane.error)) return null;
  const stale = pane.updatedAt > 0 && now - pane.updatedAt > STALE_AFTER_MS;
  const state = pane.fetching ? 'fetching' : pane.error ? 'error' : stale ? 'stale' : 'fresh';
  const label = state === 'fetching' ? 'Updating' : state === 'error' ? 'Retry' : state === 'stale' ? 'Refresh' : ageLabel(pane.updatedAt, now);
  const updated = pane.updatedAt ? new Date(pane.updatedAt).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : 'not yet';
  return (
    <button type="button" className="pane-freshness" data-state={state} disabled={pane.fetching}
      aria-label={`Refresh ${title}. Last updated ${updated}`} title={`Updated ${updated} · press R to refresh this pane`}
      onMouseDown={event => event.stopPropagation()}
      onClick={event => { event.stopPropagation(); void pane.refresh(); }}>
      <span className="pane-freshness__dot" aria-hidden="true" />
      {label}
    </button>
  );
}

const editable = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

/** Press R anywhere inside the section (not while typing) to refresh just it. */
export function usePaneRefreshKey(ref: RefObject<HTMLElement | null>) {
  const pane = usePaneRefresh();
  const refresh = pane?.refresh;
  useEffect(() => {
    const node = ref.current;
    if (!node || !refresh) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== 'r' || event.metaKey || event.ctrlKey || event.altKey || event.repeat || editable(event.target)) return;
      event.preventDefault();
      void refresh();
    };
    node.addEventListener('keydown', onKey);
    return () => node.removeEventListener('keydown', onKey);
  }, [ref, refresh]);
}

/** Respect the outer page as well as the pane when Studio owns scrolling. */
function atTop(target: EventTarget | null) {
  for (let el = target instanceof HTMLElement ? target : null; el; el = el.parentElement) {
    if (el.scrollTop > 0) return false;
  }
  return true;
}

/**
 * Pull down at the top of a section (touch only) to refresh just that section.
 * The indicator shows the data's age while pulling; release past the threshold
 * to refresh. Replaces the browser's whole-page pull-to-refresh inside panes.
 */
export function PullToRefresh({ target }: { target: RefObject<HTMLElement | null> }) {
  const pane = usePaneRefresh();
  const now = useNow(5_000);
  const [pull, setPull] = useState(0);
  const [busy, setBusy] = useState(false);
  const gesture = useRef<{ x:number; y: number; active: boolean } | null>(null);
  const pulled = useRef(0);
  const refresh = pane?.refresh;

  useEffect(() => {
    const node = target.current;
    if (!node || !refresh) return;
    const cancel = () => {
      gesture.current = null;
      pulled.current = 0;
      setPull(0);
    };
    const start = (event: TouchEvent) => {
      cancel();
      if (event.touches.length !== 1 || busy) return;
      const target = event.target as HTMLElement;
      const blocked = target.closest?.('input,textarea,select,button,summary,a,[contenteditable=true],canvas,[role=dialog]');
      if (blocked && !(blocked.matches('button,summary') && blocked.hasAttribute('data-pull-surface'))) return;
      gesture.current = atTop(event.target) ? { x:event.touches[0].clientX,y: event.touches[0].clientY, active: false } : null;
    };
    const move = (event: TouchEvent) => {
      if (event.touches.length !== 1) { cancel(); return; }
      const g = gesture.current;
      if (!g) return;
      const dy = event.touches[0].clientY - g.y;
      if(Math.abs(event.touches[0].clientX-g.x)>Math.max(24,Math.abs(dy))){cancel();return;}
      if (dy <= 0) { if (g.active) { pulled.current = 0; setPull(0); } gesture.current = g.active ? g : null; return; }
      g.active = true;
      if (event.cancelable) event.preventDefault(); // this pull belongs to the section, not the page
      pulled.current = Math.min(PULL_THRESHOLD * 1.6, dy * 0.5);
      setPull(pulled.current);
    };
    const end = () => {
      const g = gesture.current;
      gesture.current = null;
      if (!g?.active) return;
      const release = pulled.current;
      pulled.current = 0;
      setPull(0);
      if (release < PULL_THRESHOLD) return;
      setBusy(true);
      const started = Date.now();
      void refresh().finally(() => window.setTimeout(() => setBusy(false), Math.max(0, 450 - (Date.now() - started))));
    };
    node.addEventListener('touchstart', start, { passive: true });
    node.addEventListener('touchmove', move, { passive: false });
    node.addEventListener('touchend', end);
    node.addEventListener('touchcancel', cancel);
    return () => {
      node.removeEventListener('touchstart', start);
      node.removeEventListener('touchmove', move);
      node.removeEventListener('touchend', end);
      node.removeEventListener('touchcancel', cancel);
    };
  }, [target, refresh, busy]);

  if (!pane) return null;
  const shown = busy ? PULL_THRESHOLD : pull;
  const ready = pull >= PULL_THRESHOLD;
  const age = ageLabel(pane.updatedAt, now);
  return (
    <div className="pane-pull" aria-hidden={!busy} role={busy ? 'status' : undefined}
      style={{ height: shown, opacity: shown ? 1 : 0 }} data-ready={ready || undefined} data-busy={busy || undefined}>
      <span className="pane-pull__icon" style={{ transform: busy ? undefined : `rotate(${Math.min(1, pull / PULL_THRESHOLD) * 270}deg)` }} />
      <span className="pane-pull__text">{busy ? 'Updating…' : ready ? 'Release to refresh' : age && age !== 'now' ? `Updated ${age} ago` : 'Pull to refresh'}</span>
    </div>
  );
}
