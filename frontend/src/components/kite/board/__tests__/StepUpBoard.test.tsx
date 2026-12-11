import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StepUpBoard } from '../StepUpBoard';
import { StepUpNextPane } from '../StepUpNextPane';

const mockResync = vi.fn();
const sampleResponse = {
  mode: 'SIGNALS' as const,
  live_execution: false as const,
  account_id: 'acc-1',
  session_date: '2026-12-09',
  session_phase: 'closed',
  market_open: false,
  updated_time: '17:07:49',
  hydrated_count: 42,
  total_count: 42,
  hydrating: false,
  reason: null,
  hydrate_error: null,
  provenance: {
    source: 'zerodha_kite',
    synthetic: false,
    ticker_subscribed: true,
    live_open_symbols: 42,
    live_tick_symbols: 42,
    recorded_ticks_replayed: 1200,
    live_ticks_applied: 50,
    backfill_1m_bars: 42,
  },
  next_strategy: {
    policy: 'stepup-next-v1',
    research_only: true as const,
    live_execution: false as const,
    option_economics_verified: false as const,
    profitability_verified: false as const,
    observed_symbols: 1,
    watch_count: 1,
    rows: [{ symbol: 'NIFTY', status: 'WATCH' as const, direction: 'BUY' as const,
      watch_side: 'CE' as const, ltp: 25963.35, entry: 25937.9, target: 25998,
      stop: 25912.9, reward_risk: 1.7, momentum_r: 0.5, efficiency: 0.7,
      trigger_price: 25963.35, trigger_time: '15:25:20', received_at: '2026-12-09T15:25:20+05:30',
      transitions: 1, reason: 'Underlying watch only' }],
  },
  buy_count: 1,
  sell_count: 1,
  abstained_count: 0,
  buy_rows: [
    {
      rank: 1,
      side_table: 'BUY' as const,
      symbol: 'NIFTY',
      exchange: 'NSE',
      tradingsymbol: 'NIFTY 50',
      instrument_type: 'index' as const,
      ltp: 25963.35,
      chg: 28,
      pct_chg: 0.11,
      open: 25937.9,
      high: 26041.85,
      low: 25840.2,
      direction: 'BUY' as const,
      signal_time: '15:30:00',
      signal_time_note: 'Completed candle close proxy',
      entry: 25937.9,
      entry_level: 'open',
      exit: 25998,
      exit_level: 'high1',
      stoploss: 25912.9,
      last_signal: 'sell/stoploss at25963.35',
      active: true,
      unavailable_reason: null,
    },
  ],
  sell_rows: [
    {
      rank: 1,
      side_table: 'SELL' as const,
      symbol: 'ADANIENSOL',
      exchange: 'NSE',
      tradingsymbol: 'ADANIENSOL',
      instrument_type: 'stock' as const,
      ltp: 1290,
      chg: -54.2,
      pct_chg: -4.2,
      open: 1343.4,
      high: 1343.4,
      low: 1286.3,
      direction: 'SELL' as const,
      signal_time: '15:25:20',
      entry: 1294,
      entry_level: 'low4',
      exit: 1280,
      exit_level: 'low5',
      stoploss: 1300,
      last_signal: 'buy/stoploss at1288',
      active: true,
      unavailable_reason: null,
    },
  ],
  pending_rows: [{ symbol: 'PAYTM', unavailable_reason: 'Missing completed symbol candles', data_source: 'incomplete_history' }],
};

let currentSim = false;
vi.mock('../../../../store/useViewStore', () => ({
  useIsSimulation: () => currentSim,
}));
vi.mock('../../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ isSuccess: true, data: { connected: true, account_id: 'acc-1' } }),
}));
vi.mock('../../../../hooks/useStepUp', () => ({
  useStepUpPaperHistory: () => ({isFetching:false,isError:false,data:undefined,refetch:vi.fn()}),
  useStepUpHistory: () => ({ isFetching: false, isError: false, data: undefined, refetch: vi.fn() }),
  useStepUpSignals: () => ({ isSuccess: true, isLoading: false, isError: false, data: sampleResponse }),
  resyncStepUpSignals: (...args: unknown[]) => mockResync(...args),
}));

function renderBoard(onOpenChart = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <StepUpBoard onOpenChart={onOpenChart} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  currentSim = false;
  mockResync.mockReset().mockResolvedValue(sampleResponse);
});
afterEach(cleanup);

describe('StepUpBoard', () => {
  it('renders dual BUY and SELL PHP-compatible 8-column tables and controls', () => {
    const onOpenChart = vi.fn();
    const { container } = renderBoard(onOpenChart);

    expect(screen.getByRole('table', { name: 'NIFTY & WEIGHTAGE STOCKS' })).toBeTruthy();
    expect(screen.getByRole('table', { name: 'BANKNIFTY & WEIGHTAGE STOCKS' })).toBeTruthy();
    for (const hdr of ['Indices', 'Ltp', 'signal', 'Entry', 'Exit', 'stoploss', 'OHL', 'Last signal']) {
      expect(screen.getAllByRole('columnheader', { name: hdr })).toHaveLength(2);
    }
    expect(screen.getByText('O-H same')).toBeTruthy();
    expect(screen.getByText('1m close proxy + observed quotes')).toBeTruthy();
    expect(screen.getByText('PAYTM')).toBeTruthy();
    expect(screen.getByText('Missing completed symbol candles')).toBeTruthy();
    expect(screen.getByText('15:30:00').closest('td')?.getAttribute('title')).toContain('Completed candle');

    fireEvent.click(screen.getByRole('button', { name: '1.NIFTY' }));
    expect(onOpenChart).toHaveBeenCalledWith('NSE:NIFTY 50');

    const htmlLink = screen.getByRole('link', { name: 'HTML View' });
    expect(htmlLink.getAttribute('href')).toBe('/stepup-signals.html');
    expect(htmlLink.getAttribute('target')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /Sterling Theme/i }));
    expect(container.querySelector('.stepup-board')?.getAttribute('data-php-theme')).toBe('true');

    fireEvent.change(screen.getByRole('searchbox', { name: 'Filter StepUp symbols' }), {
      target: { value: 'ADANI' },
    });
    expect(screen.queryByRole('button', { name: '1.NIFTY' })).toBeNull();
    expect(screen.getByRole('button', { name: '1.ADANIENSOL' })).toBeTruthy();
  });

  it('keeps the classic tab as default and shows a separate New challenger with closed-market suppression', () => {
    renderBoard();
    expect(screen.getByRole('tab', { name: 'StepUp PHP' }).getAttribute('aria-selected')).toBe('true');
    const next = screen.getByRole('tab', { name: /StepUp Next New/ });
    fireEvent.click(next);
    expect(next.getAttribute('aria-selected')).toBe('true');
    expect(screen.getByRole('tab', { name: 'History' }).getAttribute('aria-selected')).toBe('true');
    expect(screen.getByRole('table', { name: 'RECORDED AND TICK-REPLAY SIGNALS' })).toBeTruthy();
    expect(screen.queryByRole('table', { name: 'NIFTY & WEIGHTAGE STOCKS' })).toBeNull();
    expect(screen.queryByRole('table', { name: 'Original StepUp reference levels' })).toBeNull();
    expect(screen.queryByText('WATCH CE')).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: 'Live' }));
    expect(screen.getByRole('table', { name: 'StepUp Next research signals' })).toBeTruthy();
    expect(screen.getByText('No live qualified watches.')).toBeTruthy();
    expect(screen.getByText(/no order execution/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'StepUp PHP' }));
    expect(screen.getByRole('table', { name: 'NIFTY & WEIGHTAGE STOCKS' })).toBeTruthy();
  });

  it('shows retained observations after close without treating them as actionable watches', () => {
    const data = {...sampleResponse.next_strategy,
      watch_count: 0,
      historical_watches: [{...sampleResponse.next_strategy.rows[0],
        status: 'HISTORICAL' as const, qualified_at: '2026-12-09T15:25:20+05:30', replayed: true}],
    };
    render(<StepUpNextPane data={data} sessionDate="2026-12-09" loading={false} marketOpen={false} />);
    expect(screen.getByRole('table', {name: 'RECORDED AND TICK-REPLAY SIGNALS'})).toBeTruthy();
    expect(screen.getByText(/Recorded ticker replay/)).toBeTruthy();
    expect(screen.queryByText('WATCH CE')).toBeNull();
  });

  it('displays failed resync and removes cached actionable rows', async () => {
    mockResync.mockRejectedValueOnce(new Error('network unavailable'));
    renderBoard();
    fireEvent.click(screen.getByRole('button', { name: 'Resync 09:15' }));
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('network unavailable'));
    expect(screen.queryByRole('button', { name: '1.NIFTY' })).toBeNull();
    expect(screen.getByText('PAYTM')).toBeTruthy();
  });

  it('refuses live broker quotes inside simulation workspace', () => {
    currentSim = true;
    renderBoard();
    expect(screen.getByRole('status').textContent).toContain('Switch to Broker book');
  });
});


describe('StepUp Next date navigation', () => {
  it('navigates prior dates and returns to the current session', () => {
    render(<StepUpNextPane data={sampleResponse.next_strategy} sessionDate="2026-12-09" loading={false} marketOpen={false}/>);
    const dateInput=screen.getByLabelText('History session date') as HTMLInputElement;
    fireEvent.click(screen.getByRole('button',{name:'Previous date'}));
    expect(dateInput.value).toBe('2026-12-08');
    fireEvent.click(screen.getByRole('button',{name:'Next date'}));
    expect(dateInput.value).toBe('2026-12-09');
    fireEvent.change(dateInput,{target:{value:'2026-11-20'}});
    fireEvent.click(screen.getByRole('button',{name:'Load history'}));
    expect(dateInput.value).toBe('2026-11-20');
    fireEvent.click(screen.getByRole('button',{name:'Current session'}));
    expect(dateInput.value).toBe('2026-12-09');
  });
});


it('keeps historical dates selectable without a live quote session date', () => {
  render(<StepUpNextPane loading={false} marketOpen={false} blocked="Reconnect Kite" />);
  const input = screen.getByLabelText('History session date') as HTMLInputElement;
  expect(input.value).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  const current = input.value;
  fireEvent.click(screen.getByRole('button', {name: 'Previous date'}));
  expect(input.value < current).toBe(true);
  fireEvent.click(screen.getByRole('button', {name: 'Current session'}));
  expect(input.value).toBe(current);
});

it('keeps paper evidence separate from actionable watches and ordinary history', () => {
  render(<StepUpNextPane data={sampleResponse.next_strategy} sessionDate="2026-12-09" loading={false} marketOpen={false}/>);
  fireEvent.click(screen.getByRole('tab', {name: 'Paper history'}));
  expect(screen.getByRole('button', {name: 'Load paper history'})).toBeTruthy();
  expect(screen.queryByRole('table', {name: 'StepUp Next research signals'})).toBeNull();
  expect(screen.queryByText('WATCH CE')).toBeNull();
});
