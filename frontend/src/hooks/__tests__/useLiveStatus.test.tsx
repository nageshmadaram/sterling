/**
 * Resuming from safe mode must speak the backend's contract: the confirmation phrase
 * it names, a reason, the reviewed revision, and the investigation acknowledgement. A 404 on live-status must
 * read as "not available", never as "healthy".
 */
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const get = vi.fn();
const post = vi.fn();
vi.mock('../../utils/api', () => ({ api: { get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) } }));
vi.mock('../../store/useKiteNotifications', () => ({ notifyOrder: vi.fn() }));

import { useLiveStatus, useResumeSafeMode } from '../useLiveStatus';

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

beforeEach(() => { get.mockReset(); post.mockReset(); });

describe('useResumeSafeMode', () => {
  it('sends the reviewed revision without substituting a freshly fetched one', async () => {
    post.mockResolvedValue({ resumed: true });
    const { result } = renderHook(() => useResumeSafeMode(), { wrapper });
    await act(async () => {
      await result.current.mutateAsync({ reason: 'Stops re-placed', acknowledgeInvestigation: true, stateRevision: 'reviewed' });
    });
    expect(post).toHaveBeenCalledWith('/api/v1/ops/safe-mode/resume', {
      confirm: 'RESUME TRADING', reason: 'Stops re-placed', acknowledge_investigation: true, state_revision: 'reviewed',
    });
    expect(get).not.toHaveBeenCalled();
  });

  it('refuses to submit without a reviewed revision', async () => {
    const { result } = renderHook(() => useResumeSafeMode(), { wrapper });
    await act(async () => {
      await expect(result.current.mutateAsync({ reason: 'Operator check', stateRevision: '' })).rejects.toThrow('Refresh and review');
    });
    expect(post).not.toHaveBeenCalled();
  });
});

describe('useLiveStatus', () => {
  it('reads an unavailable endpoint (404) as not available', async () => {
    get.mockRejectedValue(Object.assign(new Error('nf'), { status: 404 }));
    const { result } = renderHook(() => useLiveStatus(), { wrapper });
    await waitFor(() => expect(result.current.data).toBeDefined());
    expect(result.current.data).toEqual({ available: false, status: null });
  });
});
