import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { RefreshScope, usePaneRefresh } from '../RefreshScope';

afterEach(cleanup);

function Data({ name, fetcher }: { name: string; fetcher: () => Promise<string> }) {
  const { data } = useQuery({ queryKey: [name], queryFn: fetcher, staleTime: Infinity });
  return <span>{name}:{data ?? '…'}</span>;
}
let refreshA: (() => Promise<void>) | undefined;
function Probe() {
  const pane = usePaneRefresh();
  refreshA = pane?.refresh;
  return <output data-testid="fresh">{pane ? `${pane.updatedAt > 0}:${pane.fetching}` : 'none'}</output>;
}

describe('RefreshScope', () => {
  it('refreshes only the queries used inside the section', async () => {
    const client = new QueryClient();
    const pcr = vi.fn(async () => 'pcr'), shared = vi.fn(async () => 'ltp'), watch = vi.fn(async () => 'watch');
    render(
      <QueryClientProvider client={client}>
        <RefreshScope id="pcr"><Data name="pcr" fetcher={pcr} /><Data name="ltp" fetcher={shared} /><Probe /></RefreshScope>
        <RefreshScope id="watchlist"><Data name="watch" fetcher={watch} /><Data name="ltp" fetcher={shared} /></RefreshScope>
      </QueryClientProvider>,
    );
    await screen.findByText('pcr:pcr');
    await screen.findByText('watch:watch');
    expect(screen.getByTestId('fresh')).toHaveTextContent('true:false');
    const before = { pcr: pcr.mock.calls.length, shared: shared.mock.calls.length, watch: watch.mock.calls.length };
    await act(async () => { await refreshA!(); });
    expect(pcr.mock.calls.length).toBe(before.pcr + 1);
    expect(shared.mock.calls.length).toBe(before.shared + 1);
    expect(watch.mock.calls.length).toBe(before.watch);
  });

  it('reports fetching while a refresh is in flight', async () => {
    const client = new QueryClient();
    let resolve!: (v: string) => void;
    let first = true;
    const slow = vi.fn(() => first ? (first = false, Promise.resolve('a')) : new Promise<string>(r => { resolve = r; }));
    render(<QueryClientProvider client={client}><RefreshScope id="p"><Data name="slow" fetcher={slow} /><Probe /></RefreshScope></QueryClientProvider>);
    await screen.findByText('slow:a');
    let done!: Promise<void>;
    act(() => { done = refreshA!(); });
    await waitFor(() => expect(screen.getByTestId('fresh')).toHaveTextContent('true:true'));
    await act(async () => { resolve('b'); await done; });
    expect(screen.getByTestId('fresh')).toHaveTextContent('true:false');
  });

  it('is null outside a section', () => {
    render(<QueryClientProvider client={new QueryClient()}><Probe /></QueryClientProvider>);
    expect(screen.getByTestId('fresh')).toHaveTextContent('none');
  });
});
