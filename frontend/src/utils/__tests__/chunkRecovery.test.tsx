import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import React, { Suspense } from 'react';
import { isChunkOrPreloadError, lazyWithPreloadRecovery, recoverFromPreloadError } from '../chunkRecovery';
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
});
