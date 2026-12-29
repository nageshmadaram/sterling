import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import React, { Suspense } from 'react';
import { isChunkOrPreloadError, lazyNamedWithPreloadRecovery, lazyWithPreloadRecovery, recoverFromPreloadError, reloadAppWithFreshSession } from '../chunkRecovery';
import { ErrorBoundary } from '../../components/ErrorBoundary';
import { ensureFreshNavigationSession, getAccessTokenExpiryMs, setAuthTokens, clearAuthTokens } from '../auth';

function encodeJwt(expSec: number): string {
  const b64 = btoa(JSON.stringify({ sub: 'u1', exp: expSec })).replace(/=/g, '').replace(/\+/g, '-').replace(/\//g, '_');
  return `hdr.${b64}.sig`;
}

describe('chunkRecovery & proactive nav keepalive', () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    clearAuthTokens();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.head.querySelectorAll('link[rel="stylesheet"]').forEach((el) => el.remove());
  });

  it('detects Unable to preload CSS alongside dynamic module chunk failures', () => {
    expect(isChunkOrPreloadError(new Error('Unable to preload CSS for https://www.sterlinghq.me/assets/StepUpBoard-CFNr70_j.css'))).toBe(true);
    expect(isChunkOrPreloadError(new Error('Failed to fetch dynamically imported module: /assets/foo.js'))).toBe(true);
    expect(isChunkOrPreloadError(new Error('Ordinary React render failure'))).toBe(false);
  });

  it('removes failed stylesheet link element and retries lazy import after CSS preload error', async () => {
    const failedHref = `${window.location.origin}/assets/StepUpBoard-CFNr70_j.css`;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = failedHref;
    document.head.appendChild(link);

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      access_token: encodeJwt(Math.floor(Date.now() / 1000) + 600),
      refresh_token: 'ref-2',
    }), { status: 200 })));
    setAuthTokens({ access_token: encodeJwt(Math.floor(Date.now() / 1000) + 10), refresh_token: 'ref-1' });

    let attempts = 0;
    const RecoveringComp = lazyWithPreloadRecovery(async () => {
      attempts += 1;
      if (attempts === 1) {
        throw new Error(`Unable to preload CSS for ${failedHref}`);
      }
      return { default: () => <div>Recovered pane</div> };
    });

    render(
      <Suspense fallback={<div>Loading</div>}>
        <RecoveringComp />
      </Suspense>,
    );

    await waitFor(() => expect(screen.getByText('Recovered pane')).toBeInTheDocument());
    expect(attempts).toBe(2);
    expect(document.head.querySelector(`link[href="${failedHref}"]`)).toBeNull();
  });

  it('proactively refreshes near-expiry tokens to keep the 10m navigation cookie valid', async () => {
    const nowSec = Math.floor(Date.now() / 1000);
    setAuthTokens({ access_token: encodeJwt(nowSec + 60), refresh_token: 'ref-old' });
    expect(getAccessTokenExpiryMs()).toBe((nowSec + 60) * 1000);

    const fetchSpy = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      access_token: encodeJwt(nowSec + 600),
      refresh_token: 'ref-new',
    }), { status: 200 }));
    vi.stubGlobal('fetch', fetchSpy);

    const refreshed = await ensureFreshNavigationSession();
    expect(refreshed).toBe(true);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    // Subsequent call sees fresh 600s token (>150s remaining) and skips network call
    expect(await ensureFreshNavigationSession()).toBe(false);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it('guards recoverFromPreloadError against unsaved drafts and rapid reload loops', () => {
    const evt = new Event('vite:preloadError', { cancelable: true });
    expect(recoverFromPreloadError(evt, () => true)).toBe(false);
    expect(evt.defaultPrevented).toBe(false);
  });

  it('keeps defaultPrevented false on preload errors and bounds refresh timeout before reloading', async () => {
    vi.useFakeTimers();
    const reload = vi.fn();
    const originalLocation = window.location;
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...originalLocation, reload },
    });
    let rejectFetch!: (err: Error) => void;
    try {
      setAuthTokens({ access_token: encodeJwt(Math.floor(Date.now() / 1000) + 10), refresh_token: 'ref-1' });
      vi.stubGlobal('fetch', vi.fn(() => new Promise((_res, rej) => { rejectFetch = rej; })));

      const evt = new Event('vite:preloadError', { cancelable: true });
      expect(recoverFromPreloadError(evt, () => false)).toBe(true);
      expect(evt.defaultPrevented).toBe(false);

      // Cooldown prevents duplicate reload within 15s
      expect(recoverFromPreloadError(evt, () => false)).toBe(false);

      await vi.advanceTimersByTimeAsync(2_600);
      expect(reload).toHaveBeenCalledTimes(1);

      reload.mockClear();
      reloadAppWithFreshSession();
      await vi.advanceTimersByTimeAsync(2_600);
      expect(reload).toHaveBeenCalledTimes(1);
    } finally {
      rejectFetch?.(new Error('cleanup'));
      await vi.advanceTimersByTimeAsync(0);
      vi.useRealTimers();
      Object.defineProperty(window, 'location', { configurable: true, value: originalLocation });
    }
  });

  it('recovers when lazyNamedWithPreloadRecovery initially gets undefined and shows APP UPDATE AVAILABLE on persistent failure', async () => {
    const fetchSpy = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      access_token: encodeJwt(Math.floor(Date.now() / 1000) + 600),
      refresh_token: 'ref-2',
    }), { status: 200 }));
    vi.stubGlobal('fetch', fetchSpy);
    setAuthTokens({ access_token: encodeJwt(Math.floor(Date.now() / 1000) + 10), refresh_token: 'ref-1' });

    let attempts = 0;
    const RecoveringRouter = lazyNamedWithPreloadRecovery(async () => {
      attempts += 1;
      if (attempts === 1) return undefined as unknown as { WorkspaceRouter: () => React.JSX.Element };
      return { WorkspaceRouter: () => <div>Workspace ready</div> };
    }, 'WorkspaceRouter');

    const { unmount } = render(
      <ErrorBoundary>
        <Suspense fallback={<div>Loading</div>}>
          <RecoveringRouter />
        </Suspense>
      </ErrorBoundary>,
    );
    await waitFor(() => expect(screen.getByText('Workspace ready')).toBeInTheDocument());
    expect(attempts).toBe(2);
    unmount();

    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const BrokenRouter = lazyNamedWithPreloadRecovery(async () => {
      return undefined as unknown as { WorkspaceRouter: () => React.JSX.Element };
    }, 'WorkspaceRouter');

    render(
      <ErrorBoundary>
        <Suspense fallback={<div>Loading</div>}>
          <BrokenRouter />
        </Suspense>
      </ErrorBoundary>,
    );
    await waitFor(() => expect(screen.getByText('APP UPDATE AVAILABLE')).toBeInTheDocument());
    expect(screen.queryByText('RUNTIME ERROR')).toBeNull();
    errorSpy.mockRestore();
  });
});
