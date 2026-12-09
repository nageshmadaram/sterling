import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StepUpBoard } from '../StepUpBoard';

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
    backfill_1m_bars: 0,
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
      signal_time: '15:30+ Close',
      signal_time_note: 'Settled after 15:30 market close (Kite index feed 17:35:05)',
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
  pending_rows: [],
};

let currentSim = false;
vi.mock('../../../../store/useViewStore', () => ({
  useIsSimulation: () => currentSim,
}));
vi.mock('../../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ isSuccess: true, data: { connected: true, account_id: 'acc-1' } }),
}));
vi.mock('../../../../hooks/useStepUp', () => ({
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
    expect(screen.getByText('42/42 Live')).toBeTruthy();
    expect(screen.getByText('15:30+ Close').closest('td')?.getAttribute('title')).toContain('17:35:05');

    fireEvent.click(screen.getByRole('button', { name: '1.NIFTY' }));
    expect(onOpenChart).toHaveBeenCalledWith('NSE:NIFTY 50');

    const htmlLink = screen.getByRole('link', { name: 'HTML View' });
    expect(htmlLink.getAttribute('href')).toBe('/stepup-signals.html');

    fireEvent.click(screen.getByRole('button', { name: /Sterling Theme/i }));
    expect(container.querySelector('.stepup-board')?.getAttribute('data-php-theme')).toBe('true');

    fireEvent.change(screen.getByRole('searchbox', { name: 'Filter StepUp symbols' }), {
      target: { value: 'ADANI' },
    });
    expect(screen.queryByRole('button', { name: '1.NIFTY' })).toBeNull();
    expect(screen.getByRole('button', { name: '1.ADANIENSOL' })).toBeTruthy();
  });

  it('refuses live broker quotes inside simulation workspace', () => {
    currentSim = true;
    renderBoard();
    expect(screen.getByRole('status').textContent).toContain('Switch to Broker book');
  });
});
