/**
 * The address an operator copies into the broker's site.
 *
 * It must never imply an address is registered when none is, and never present
 * a value Sterling has not recorded as if it had been verified.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';

import { EgressAddressRow, readEgressStatus, EGRESS_PATH, type EgressStatus } from '../EgressAddressRow';

const get = vi.fn();
// Failures bypass the vi.fn: Vitest 5 tracks a mock's returned promise and
// reports a rejection there as a test error even though the component handles it.
let failure: ((path: string) => Error | null) | null = null;
const requested: string[] = [];
vi.mock('../../../utils/api', () => ({ api: { get: (...args: unknown[]) => {
  requested.push(String(args[0]));
  const error = failure?.(String(args[0]));
  return error ? Promise.reject(error) : get(...args);
} } }));

function status(overrides: Partial<EgressStatus> = {}): EgressStatus {
  return {
    expected_ip: '203.0.113.7',
    observed_ip: '203.0.113.7',
    observed_at: '2026-09-18T12:00:00Z',
    router_generation: null,
    verified: true,
    reason: '203.0.113.7 matches the registered address',
    changed_from: null,
    record_command: 'sterlingctl egress record <ip>',
    ...overrides,
  };
}

function renderRow(initialError?: Error) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryOnMount: false } },
    // The offline case deliberately rejects. Without a sink the rejection is
    // reported as unhandled and fails the run for the wrong reason.
    queryCache: new QueryCache({ onError: () => undefined }),
  });
  // Inject a settled error state without starting an intentionally rejected
  // fetch. This tests the unavailable UI deterministically, including in
  // Vitest versions that report React Query rejections as unhandled.
  if (initialError) {
    const query = client.getQueryCache().build(client, {
      queryKey: ['operations-egress'],
      queryFn: async () => status(),
    });
    query.setState({ status: 'error', fetchStatus: 'idle', error: initialError, errorUpdatedAt: Date.now() });
  }
  return render(
    <QueryClientProvider client={client}>
      <EgressAddressRow />
    </QueryClientProvider>,
  );
}

const reject = (error: Error) => { failure = () => error; };

beforeEach(() => { get.mockReset(); failure = null; requested.length = 0; });

describe('EgressAddressRow', () => {
  it('shows the observed address with a copy control', async () => {
    get.mockResolvedValue(status());
    renderRow();
    await waitFor(() => expect(screen.getAllByText('203.0.113.7').length).toBeGreaterThan(0));
    expect(screen.getByLabelText('copy observed outbound IP')).toBeTruthy();
    expect(screen.getByLabelText('egress VERIFIED')).toBeTruthy();
  });

  it('says NOT RECORDED rather than showing a blank', async () => {
    get.mockResolvedValue(status({ observed_ip: null, verified: null, reason: 'never observed' }));
    renderRow();
    await waitFor(() => expect(screen.getByText(/Not recorded/)).toBeTruthy());
    expect(screen.queryByText(/sterlingctl/)).toBeNull();
  });

  it('says UNSET when no address is registered with the broker', async () => {
    get.mockResolvedValue(status({ expected_ip: null, verified: null }));
    renderRow();
    await waitFor(() => expect(screen.getByText(/Not recorded/)).toBeTruthy());
  });

  it('an unverified address is never labelled verified', async () => {
    get.mockResolvedValue(status({ verified: null }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress UNVERIFIED')).toBeTruthy());
  });

  it('offers the exact Kite developer profile link for manual IP editing', async () => {
    get.mockResolvedValue(status({
      observed_ip: '198.51.100.9',
      expected_ip: '203.0.113.7',
      verified: false,
    }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress MISMATCH')).toBeTruthy());
    const link = screen.getByRole('link', { name: /update kite ip in developer portal/i });
    expect(link.getAttribute('href')).toBe('https://developers.kite.trade/profile');
    expect(link.getAttribute('target')).toBe('_blank');
    expect(link.getAttribute('rel')?.split(' ')).toEqual(expect.arrayContaining(['noopener', 'noreferrer']));
  });

  it('keeps the manual Kite developer link accessible when the status API fails', async () => {
    reject(Object.assign(new Error('IP status unavailable'), { status: 503 }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress UNAVAILABLE')).toBeTruthy());
    expect(screen.getByRole('link', { name: /update kite ip in developer portal/i }).getAttribute('href'))
      .toBe('https://developers.kite.trade/profile');
    expect(screen.queryByText('Not recorded')).toBeNull();
  });

  it('also offers manual IP access when the saved addresses already match', async () => {
    get.mockResolvedValue(status());
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress VERIFIED')).toBeTruthy());
    expect(screen.getByRole('link', { name: /update kite ip in developer portal/i })).toBeTruthy();
  });

  it('a mismatch is called out, not softened', async () => {
    get.mockResolvedValue(
      status({ observed_ip: '198.51.100.9', verified: false, reason: 'does not match' }),
    );
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress MISMATCH')).toBeTruthy());
  });

  it('never shows VERIFIED when admin response contradicts its own address fields', async () => {
    get.mockResolvedValue(status({
      observed_ip: '198.51.100.9',
      expected_ip: '203.0.113.7',
      verified: true,
    }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress MISMATCH')).toBeTruthy());
    expect(screen.queryByLabelText('egress VERIFIED')).toBeNull();
  });

  it('never shows VERIFIED when a response omits its recorded addresses', async () => {
    get.mockResolvedValue(status({ observed_ip: null, verified: true }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress UNVERIFIED')).toBeTruthy());
    expect(screen.queryByLabelText('egress VERIFIED')).toBeNull();
  });

  it('a changed address tells the operator to re-approve it', async () => {
    get.mockResolvedValue(status({ changed_from: '198.51.100.9', verified: false }));
    renderRow();
    await waitFor(() => expect(screen.getByText(/Your IP changed. Update your Kite IP settings./)).toBeTruthy());
  });

  it('falls back to the existing authenticated continuity report when a non-admin gets 403', async () => {
    get.mockImplementation((path: string) => path === '/api/v1/operations/egress'
      ? Promise.reject(Object.assign(new Error('Administrator privileges required'), { status: 403 }))
      : Promise.resolve({ egress: {
          expected: '203.0.113.7',
          observed: '203.0.113.7',
          observed_at: '2026-09-18T12:00:00Z',
          verified: true,
          reason: 'recorded identity verified',
        } }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress VERIFIED')).toBeTruthy());
    expect(get).toHaveBeenCalledWith('/api/v1/continuity/status');
    expect(screen.getAllByText('203.0.113.7')).toHaveLength(2);
  });

  it('does not trust a contradictory verified flag from continuity fallback', async () => {
    get.mockImplementation((path: string) => path === '/api/v1/operations/egress'
      ? Promise.reject(Object.assign(new Error('Forbidden'), { status: 403 }))
      : Promise.resolve({ egress: {
          expected: '203.0.113.7',
          observed: '198.51.100.9',
          observed_at: '2026-11-01T00:00:00Z',
          verified: true,
          reason: 'inconsistent backend evidence',
        } }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress MISMATCH')).toBeTruthy());
    expect(screen.queryByLabelText('egress VERIFIED')).toBeNull();
  });

  it('preserves unknown when the continuity report has no registered IP', async () => {
    get.mockImplementation((path: string) => path === '/api/v1/operations/egress'
      ? Promise.reject(Object.assign(new Error('Not found'), { status: 404 }))
      : Promise.resolve({ egress: {
          expected: null, observed: '198.51.100.9',
          observed_at: '2026-11-01T00:00:00Z',
          verified: false,
          reason: 'no static address is registered for this deployment',
        } }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress UNVERIFIED')).toBeTruthy());
    expect(screen.getByText('198.51.100.9')).toBeTruthy();
    expect(screen.getByText('Not recorded')).toBeTruthy();
    expect(screen.getByText(/no static address is registered/i)).toBeTruthy();
  });

  it('does not mislabel a failed request as two unrecorded IP addresses', async () => {
    reject(Object.assign(new Error('Service unavailable'), { status: 503 }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress UNAVAILABLE')).toBeTruthy());
    expect(screen.queryByText('Not recorded')).toBeNull();
    expect(screen.getByText('Retry IP check')).toBeTruthy();
    expect(requested).toEqual(['/api/v1/operations/egress']);
  });

  it('does not retry under a different scope after authentication failure', async () => {
    reject(Object.assign(new Error('Unauthenticated'), { status: 401 }));
    renderRow();
    await waitFor(() => expect(screen.getByLabelText('egress UNAVAILABLE')).toBeTruthy());
    expect(requested).toEqual(['/api/v1/operations/egress']);   // no continuity fallback on 401
    expect(screen.getByText(/Sign in to Sterling and retry/)).toBeTruthy();
  });

  it('rejects unavailable and unauthenticated API status without probing a second scope', async () => {
    for (const code of [503, 401]) {
      get.mockReset();
      const failure = Object.assign(new Error('IP status unavailable'), { status: code });
      get.mockRejectedValueOnce(failure);
      await expect(readEgressStatus()).rejects.toBe(failure);
      expect(get).toHaveBeenCalledTimes(1);
      expect(get).toHaveBeenCalledWith(EGRESS_PATH);
    }
  });
});
