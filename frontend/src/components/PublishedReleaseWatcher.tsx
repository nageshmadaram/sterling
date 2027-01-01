/** Follow the build actually served by this origin, with a bounded idle refresh. */
import { useEffect, useRef, useState } from 'react';
import { hasUnsavedDraft } from './kite/config/unsavedDraftGuard';
import { hasPendingApiWrites } from '../utils/api';
import { useSwipeDismiss } from '../hooks/useSwipeDismiss';

const RELEASE_RE = /^[a-f0-9]{40}$/i;
// Poll every 60s when visible (6× fewer requests than 10s), plus immediate check on focus/online.
const PERIOD_MS = 60_000;
const IDLE_MS = 15_000;

export function isNewPublishedRelease(current: string, offered: unknown): offered is string {
  return RELEASE_RE.test(current) && typeof offered === 'string' && RELEASE_RE.test(offered) && current.toLowerCase() !== offered.toLowerCase();
}

export function canAutoRefreshPublishedRelease(path: string, unsaved: boolean, blocked: boolean, _mediaActive = true): boolean {
  return !unsaved && !blocked && !['/tv', '/radio'].includes(path);
}

function interactionBlocksReload() {
  const focused = document.activeElement;
  return Boolean(focused?.closest('input,textarea,select,[contenteditable=true]'))
    || document.querySelector('dialog[open],[role=dialog][aria-modal=true],form[aria-busy=true],[data-operation-pending=true]') !== null;
}

export function PublishedReleaseWatcher({ reload = () => window.location.reload() }: { reload?: () => void } = {}) {
  const built = String(import.meta.env.VITE_BUILD_SHA || '');
  const [available, setAvailable] = useState('');
  const availableRef = useRef('');
  const dismissedRef = useRef('');
  const reloadRef = useRef(reload);
  reloadRef.current = reload;

  useEffect(() => {
    if (import.meta.env.DEV || !RELEASE_RE.test(built)) return;
    let cancelled = false;
    let checking = false;
    let reloaded = false;
    let active: AbortController | undefined;
    let lastInteraction = Date.now();
    let media: { kind: string; playing: boolean; blocked: boolean; at: number } | null = null;
    const interacted = () => { lastInteraction = Date.now(); };
    const onMedia = (event: Event) => {
      const data = (event as CustomEvent).detail;
      if (!data || !['tv', 'radio'].includes(data.kind) || typeof data.playing !== 'boolean' || typeof data.blocked !== 'boolean') return;
      media = { ...data, at: Date.now() };
      if (data.interacted) interacted();
    };
    const refresh = () => {
      const path = window.location.pathname;
      const feature = path.slice(1);
      const mediaPath = ['tv', 'radio'].includes(feature);
      const mediaActive = mediaPath && (!media || media.kind !== feature || Date.now() - media.at > 10_000 || media.playing || media.blocked);
      if (cancelled || reloaded || document.hidden || !availableRef.current || Date.now() - lastInteraction < IDLE_MS || !canAutoRefreshPublishedRelease(path, hasUnsavedDraft(), interactionBlocksReload() || hasPendingApiWrites(), mediaActive)) return;
      try {
        const key = 'sterling.release.reload.v1';
        const prior = JSON.parse(sessionStorage.getItem(key) || 'null');
        if (prior?.sha === availableRef.current && Date.now() - prior.at < 300_000) return;
        sessionStorage.setItem(key, JSON.stringify({ sha: availableRef.current, at: Date.now() }));
      } catch { /* Storage is optional. */ }
      reloaded = true;
      reloadRef.current();
    };
    let lastCheckAt = 0;
    let lastCheckFailed = false;
    async function check(force = false) {
      if (cancelled || checking || document.hidden) return;
      const now = Date.now();
      if (!force && !lastCheckFailed && lastCheckAt > 0 && now - lastCheckAt < PERIOD_MS) return;
      checking = true;
      lastCheckAt = now;
      lastCheckFailed = false;
      const controller = new AbortController();
      active = controller;
      const timeout = setTimeout(() => controller.abort(), 5000);
      try {
        const response = await fetch('/sterling-build.json', { cache: 'no-store', credentials: 'same-origin', signal: controller.signal });
        if (!response.ok) {
          lastCheckFailed = true;
          return;
        }
        const value = await response.json();
        if (cancelled || !isNewPublishedRelease(built, value?.sha)) return;
        availableRef.current = value.sha;
        if (dismissedRef.current !== value.sha) setAvailable(value.sha);
        refresh();
      } catch {
        // An outage or aborted probe is not a new release; retry on the next 10s tick.
        lastCheckFailed = true;
      } finally {
        clearTimeout(timeout);
        checking = false;
      }
    }
    const visible = () => { if (!document.hidden) void check(true); };
    const interval = window.setInterval(() => { refresh(); void check(false); }, 10_000);
    for (const type of ['pointerdown', 'keydown', 'input']) document.addEventListener(type, interacted, { passive: true });
    document.addEventListener('visibilitychange', visible);
    window.addEventListener('focus', visible);
    window.addEventListener('pageshow', visible);
    window.addEventListener('online', visible);
    window.addEventListener('sterling-media-activity', onMedia);
    void check();
    return () => {
      cancelled = true;
      active?.abort();
      window.clearInterval(interval);
      for (const type of ['pointerdown', 'keydown', 'input']) document.removeEventListener(type, interacted);
      document.removeEventListener('visibilitychange', visible);
      window.removeEventListener('focus', visible);
      window.removeEventListener('pageshow', visible);
      window.removeEventListener('online', visible);
      window.removeEventListener('sterling-media-activity', onMedia);
    };
  }, [built]);

  const dismiss = () => {
    dismissedRef.current = available;
    setAvailable('');
  };
  const swipe = useSwipeDismiss(available ? dismiss : undefined);

  if (!available) return null;
  return (
    <aside
      data-testid="sterling-release-update"
      role="status"
      aria-live="polite"
      className="sterling-release-update"
      style={swipe.style}
      {...swipe.handlers}
    >
      <span>Update ready</span>
      <button
        type="button"
        className="sterling-release-update-btn"
        onClick={() => {
          if (hasPendingApiWrites()) return;
          if (hasUnsavedDraft() && !window.confirm('You have unsaved settings changes. Reload Sterling and discard them?')) return;
          reloadRef.current();
        }}
      >
        Update
      </button>
      <button
        type="button"
        className="sterling-release-update-close"
        aria-label="Dismiss update notice"
        onClick={dismiss}
      >
        ×
      </button>
    </aside>
  );
}
