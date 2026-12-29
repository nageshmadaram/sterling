import React, { ComponentType } from 'react';
import { hasPendingApiWrites } from './api';
import { refreshSterlingAccess } from './auth';

const CHUNK_OR_PRELOAD_RE =
  /Failed to fetch dynamically imported module|Importing a module script failed|Loading (?:CSS )?chunk|Unable to preload CSS|Failed to load module script/i;

const PRELOAD_RELOAD_KEY = 'sterling.preloadReloadAt';
const PRELOAD_RELOAD_COOLDOWN_MS = 15_000;
const RELOAD_REFRESH_TIMEOUT_MS = 2_500;

export function isChunkOrPreloadError(errorOrMessage: unknown): boolean {
  const msg = errorOrMessage instanceof Error ? errorOrMessage.message : String(errorOrMessage ?? '');
  return CHUNK_OR_PRELOAD_RE.test(msg);
}

export function reloadAppWithFreshSession(): void {
  if (typeof window === 'undefined') return;
  let reloaded = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const finish = () => {
    if (reloaded) return;
    reloaded = true;
    if (timer !== undefined) {
      clearTimeout(timer);
      timer = undefined;
    }
    window.location.reload();
  };
  timer = setTimeout(finish, RELOAD_REFRESH_TIMEOUT_MS);
  void refreshSterlingAccess()
    .catch(() => false)
    .finally(finish);
}

function removeFailedStylesheet(message: string): void {
  if (typeof document === 'undefined') return;
  const match = /Unable to preload CSS for ([^\s]+)/i.exec(message);
  if (!match?.[1]) return;
  try {
    const failedHref = new URL(match[1], window.location.href).href;
    for (const link of Array.from(document.querySelectorAll('link[rel="stylesheet"]'))) {
      if ((link as HTMLLinkElement).href === failedHref) {
        link.remove();
      }
    }
  } catch {
    // Ignore malformed preload URL strings.
  }
}

export function lazyWithPreloadRecovery<T extends ComponentType<any>>(
  factory: () => Promise<{ default: T }>,
): React.LazyExoticComponent<T> {
  return React.lazy(async () => {
    try {
      return await factory();
    } catch (err) {
      if (!isChunkOrPreloadError(err)) throw err;
      const msg = err instanceof Error ? err.message : String(err ?? '');
      removeFailedStylesheet(msg);
      await refreshSterlingAccess().catch(() => false);
      return await factory();
    }
  });
}

export function lazyNamedWithPreloadRecovery<M, K extends keyof M>(
  loader: () => Promise<M>,
  exportName: K,
): React.LazyExoticComponent<Extract<M[K], ComponentType<any>>> {
  return lazyWithPreloadRecovery(async () => {
    const module = await loader();
    const Component = module?.[exportName];
    if (!Component) {
      throw new Error(`Failed to fetch dynamically imported module: ${String(exportName)}`);
    }
    return { default: Component as Extract<M[K], ComponentType<any>> };
  });
}

export function recoverFromPreloadError(_event?: Event, hasUnsavedChanges?: () => boolean): boolean {
  if (typeof window === 'undefined' || hasPendingApiWrites() || hasUnsavedChanges?.()) return false;
  try {
    const last = Number(window.sessionStorage.getItem(PRELOAD_RELOAD_KEY) || 0);
    const now = Date.now();
    if (Number.isFinite(last) && now - last < PRELOAD_RELOAD_COOLDOWN_MS) {
      return false;
    }
    window.sessionStorage.setItem(PRELOAD_RELOAD_KEY, String(now));
  } catch {
    // Proceed even when sessionStorage is blocked in embedded contexts.
  }
  // Keep defaultPrevented=false so Vite rejects failed preloads instead of resolving them to undefined.
  reloadAppWithFreshSession();
  return true;
}
