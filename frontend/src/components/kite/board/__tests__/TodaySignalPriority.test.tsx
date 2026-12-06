import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import { istDay, stageOf, TodaySignalPriorityProvider,
  TodaySignalPriorityStatus, useTodaySignalPriority } from '../TodaySignalPriority';

const source = vi.hoisted(() => ({
  supertrend: { isError: false, isSuccess: true, dataUpdatedAt: Date.now(), data: { scanning: false } },
  snapback: { isError: false, isSuccess: true, dataUpdatedAt: Date.now(), data: { scanning: false } },
  gamma: { isError: false, isSuccess: true, dataUpdatedAt: Date.now(), data: { scan: { status: 'COMPLETED' } } },
  accountId: 'kite-account-a',
  snapbackTodayOnlyCalls: [] as boolean[],
  gammaTodayOnlyCalls: [] as boolean[],
  replay: null as number | null,
}));
vi.mock('../../../../hooks/useSterlingKiteEngine', () => ({
  useEngineSignals: () => source.supertrend,
}));
vi.mock('../../../../hooks/useSnapback', () => ({
  useSnapbackSnapshot: (todayOnly = false) => {
    source.snapbackTodayOnlyCalls.push(todayOnly);
    return source.snapback;
  },
}));
vi.mock('../../../../hooks/useGammaMove', () => ({
  useGammaMoveSnapshot: (_enabled?: boolean, _interval?: number, _day?: string, todayOnly = false) => {
    source.gammaTodayOnlyCalls.push(todayOnly);
    return source.gamma;
  },
}));
vi.mock('../../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ data: { account_id: source.accountId } }),
}));
vi.mock('../../../../hooks/useReplayStore', () => ({
  useSimNowMs: () => source.replay,
}));
vi.mock('../../../../store/useViewStore', () => ({
  useView: () => 'live',
}));
vi.mock('../../../../utils/api', () => ({
  api: { get: vi.fn(async () => ({ rows: [], scan: { status: 'COMPLETED' } })) },
}));

function Display() {
  const state = useTodaySignalPriority();
  return <div>
    <span data-testid="gate">{state.olderReady ? 'older-unlocked' : 'today-first'}</span>
    <TodaySignalPriorityStatus />
  </div>;
}
function wrap(children: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  const shell = (content: React.ReactNode) => <QueryClientProvider client={client}>
    <TodaySignalPriorityProvider>{content}</TodaySignalPriorityProvider>
  </QueryClientProvider>;
  const result = render(shell(children));
  return { ...result, rerenderWith: (content: React.ReactNode) => result.rerender(shell(content)) };
}

beforeEach(() => {
  source.supertrend = { isError: false, isSuccess: true, dataUpdatedAt: Date.now(), data: { scanning: false } };
  source.snapback = { isError: false, isSuccess: true, dataUpdatedAt: Date.now(), data: { scanning: false } };
  source.gamma = { isError: false, isSuccess: true, dataUpdatedAt: Date.now(), data: { scan: { status: 'COMPLETED' } } };
  source.accountId = 'kite-account-a';
  source.snapbackTodayOnlyCalls = [];
  source.gammaTodayOnlyCalls = [];
  source.replay = null;
});

describe('cross-strategy today priority', () => {
  it('uses YYYY-MM-DD and the IST trading date, regardless of test timezone', () => {
    expect(istDay(new Date('2026-10-26T18:40:00Z'))).toBe('2026-10-27');
    expect(istDay(new Date('2026-10-27T18:29:00Z'))).toBe('2026-10-27');
    expect(istDay(new Date('2026-10-27T18:31:00Z'))).toBe('2026-10-28');
  });

  it('distinguishes failed, running, stale and current-day completed sources', () => {
    const fresh = { isError: false, isSuccess: true, dataUpdatedAt: 20 };
    expect(stageOf(fresh, false, 10)).toBe('ready');
    expect(stageOf(fresh, true, 10)).toBe('scanning');
    expect(stageOf(fresh, false, 21)).toBe('loading');
    expect(stageOf({ ...fresh, isSuccess: false }, false, 10)).toBe('loading');
    expect(stageOf({ ...fresh, isError: true }, false, 10)).toBe('error');
    expect(stageOf(fresh, false, 10, true)).toBe('error');
  });

  it('releases active history and retains four-source diagnostics', async () => {
    wrap(<Display />);
    // The shared first-load Snapback request must explicitly select its
    // smaller today-only response, not eagerly load closed/historical rows.
    expect(source.snapbackTodayOnlyCalls).toContain(true);
    expect(source.gammaTodayOnlyCalls).toContain(true);
    await waitFor(() => expect(screen.getByTestId('gate')).toHaveTextContent('older-unlocked'));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Today · 4/4 API responses · history ready'));
    expect(screen.getByRole('status')).toHaveTextContent('EMA Trend: response received');
    expect(screen.getByRole('status')).toHaveTextContent('▾');
    expect(screen.getByRole('status')).toHaveTextContent('A response only confirms that the API responded');
    expect(screen.getByRole('status')).toHaveTextContent(/IST \d{4}-\d{2}-\d{2}/);
  });

  it('keeps the current-day API explanation collapsed until explicitly expanded', async () => {
    wrap(<Display />);
    const summary = screen.getByLabelText('Expand current-day strategy loading details');
    expect(summary.tagName).toBe('SUMMARY');
    expect(summary.closest('details')).not.toHaveAttribute('open');
    // A single compact summary remains visible, with full facts available.
    expect(summary).toHaveTextContent('Today ·');
    summary.click();
    expect(summary.closest('details')).toHaveAttribute('open');
  });

  it('keeps older history deferred when one current-day scan is running', async () => {
    source.snapback = { ...source.snapback, data: { scanning: true } };
    wrap(<Display />);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Snapback: scanning today'));
    // Scan-in-progress has already returned an API response; do not falsely
    // report only 3/4 responses while still correctly queuing older history.
    await waitFor(()=>expect(screen.getByRole('status')).toHaveTextContent('Today · 4/4 API responses'));
    expect(screen.getByTestId('gate')).toHaveTextContent('today-first');
    expect(screen.getByRole('status')).toHaveTextContent('older history queued');
  });

  it('restarts the today-first barrier when a different Kite account is selected', async () => {
    const screenView = wrap(<Display />);
    await waitFor(() => expect(screen.getByTestId('gate')).toHaveTextContent('older-unlocked'));

    // The account mutation resets cached strategy queries while the next
    // account's current-day snapshots are still pending.
    source.accountId = 'kite-account-b';
    source.snapback = { ...source.snapback, isSuccess: false, dataUpdatedAt: 0 };
    screenView.rerenderWith(<Display />);
    expect(screen.getByTestId('gate')).toHaveTextContent('today-first');
    expect(screen.getByRole('status')).toHaveTextContent('older history queued');

    source.snapback = { ...source.snapback, isSuccess: true, dataUpdatedAt: Date.now() };
    screenView.rerenderWith(<Display />);
    await waitFor(() => expect(screen.getByTestId('gate')).toHaveTextContent('older-unlocked'));
  });

  it('releases active history even when the archived Gamma scan is still running', async () => {
    source.gamma = { ...source.gamma, data: { scan: { status: 'RUNNING' } } };
    wrap(<Display />);
    await waitFor(() => expect(screen.getByTestId('gate')).toHaveTextContent('older-unlocked'));
    expect(screen.getByRole('status')).toHaveTextContent('Gamma-Unwind: scanning today');
    expect(screen.getByRole('status')).toHaveTextContent('history ready');
  });

  it('releases active history when an archived source has not responded', async () => {
    source.gamma = { ...source.gamma, isSuccess: false, dataUpdatedAt: 0 };
    wrap(<Display />);
    await waitFor(() => expect(screen.getByTestId('gate')).toHaveTextContent('older-unlocked'));
    expect(screen.getByRole('status')).toHaveTextContent('Gamma-Unwind: loading today');
  });

  it("releases older read-only history after active checks settle, while showing the failed archived strategy", async () => {
    source.gamma = { ...source.gamma, isError: true };
    wrap(<Display />);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Gamma-Unwind: unavailable'));
    await waitFor(() => expect(screen.getByTestId('gate')).toHaveTextContent('older-unlocked'));
    expect(screen.getByRole('status')).toHaveTextContent('1 unavailable');
    expect(screen.getByRole('status')).toHaveTextContent('Gamma-Unwind: unavailable');
  });
});

it('classifies repeated signal timestamps without rebuilding locale formatters',()=>{
 const constructor=vi.spyOn(Intl,'DateTimeFormat');
 try{for(let i=0;i<1000;i++){
  expect(istDay(new Date(Date.UTC(2026,9,28,18,29,59)))).toBe('2026-10-28');
  expect(istDay(new Date(Date.UTC(2026,9,28,18,30)))).toBe('2026-10-29');
 }expect(constructor).not.toHaveBeenCalled();}finally{constructor.mockRestore();}
});

it('does not invalidate strategy consumers for unchanged readiness during polling',async()=>{
 let renders=0;
 const Probe=React.memo(()=>{const state=useTodaySignalPriority();renders++;return <div data-testid="priority-render-probe">{String(state.olderReady)}:{state.stages.SuperTrend}</div>;});
 const child=<Probe/>;const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 const tree=()=> <QueryClientProvider client={client}><TodaySignalPriorityProvider>{child}</TodaySignalPriorityProvider></QueryClientProvider>;
 const ui=render(tree());await waitFor(()=>expect(screen.getByTestId('priority-render-probe')).toHaveTextContent('true:ready'));
 const count=renders;source.supertrend.dataUpdatedAt+=1000;source.snapback.dataUpdatedAt+=1000;source.gamma.dataUpdatedAt+=1000;
 ui.rerender(tree());expect(renders).toBe(count);
 source.supertrend.isError=true;ui.rerender(tree());expect(screen.getByTestId('priority-render-probe')).toHaveTextContent('true:error');expect(renders).toBeGreaterThan(count);
});
