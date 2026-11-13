import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';

/**
 * EngineTerminal subscribes to the session-policy query (owned by WorkspaceRouter) only to read it.
 * With no queryFn on that subscription, TanStack Query logged "No queryFn was passed" and retried in
 * a loop whenever the shared query was refetched, which flooded the console and kept the app from
 * finishing startup in the interface-guidelines e2e suite.
 */
const get = vi.hoisted(() => vi.fn(async () => ({ administrator: true, user_id: 'u1' })));
vi.mock('../../../utils/api', () => ({ api: { get } }));
vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineActivity: () => ({ data: { scanning: false, auto_scan: true, events: [] } }),
  useEngineServerLogs: () => ({ data: { logs: [] }, error: null }),
}));
vi.mock('../../../lib/diagnostics', () => ({
  useFrontendDiagnostics: () => [], diagnosticBundle: () => '{}', redactDiagnostic: (v: string) => v,
  safeDiagnosticValue: (v: unknown) => v, setDiagnosticDetailCapture: vi.fn(),
}));
vi.mock('../../../hooks/useSavedSelection', () => ({ useSavedSelection: (_k: string, initial: string) => React.useState(initial) }));
vi.mock('../../../store/useStore', () => ({ useTheme: () => 'light' }));

import { EngineTerminal } from '../EngineTerminal';

/** Stands in for WorkspaceRouter: the owner of the key, refetching on an interval. */
function PolicyOwner() {
  useQuery({ queryKey: ['sterling-session-policy'], queryFn: () => get(), refetchInterval: 20, staleTime: 0 });
  return null;
}

beforeEach(() => { localStorage.clear(); get.mockClear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('EngineTerminal session-policy subscription', () => {
  it('never logs a missing queryFn while the shared query refetches', async () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><EngineTerminal /><PolicyOwner /></QueryClientProvider>);
    await new Promise(resolve => setTimeout(resolve, 250));
    const missing = spy.mock.calls.filter(call => String(call[0] ?? '').includes('No queryFn'));
    expect(missing).toHaveLength(0);
    expect(get).toHaveBeenCalled();
  });

  it('does not start the session request by itself', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><EngineTerminal /></QueryClientProvider>);
    await new Promise(resolve => setTimeout(resolve, 100));
    expect(get).not.toHaveBeenCalled();
  });

  it('reads the administrator flag once the owner has loaded the policy', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(['sterling-session-policy'], { administrator: true });
    const { container } = render(<QueryClientProvider client={client}><EngineTerminal /></QueryClientProvider>);
    expect(container.firstChild).not.toBeNull();
  });
});
