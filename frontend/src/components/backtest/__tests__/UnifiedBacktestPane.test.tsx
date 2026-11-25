import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { UnifiedBacktestPane } from '../UnifiedBacktestPane';

const mockStrategies = [
  { id: 'adaptive_edge', name: 'Adaptive Edge', category: 'Microstructure' },
  { id: 'supertrend', name: 'Triple SuperTrend', category: 'Trend' },
  { id: 'navigator', name: 'Value-Flow Navigator', category: 'Volatility' },
];

const mockPresets = [
  {
    name: 'NIFTY 50 • SuperTrend Intraday',
    strategy: 'supertrend',
    symbol: 'NIFTY 50',
    timeframe: '5m',
    lookback_days: 30,
    lot_size: 25,
    num_lots: 2,
    starting_capital: 150000.0,
    stop_points: 40.0,
    target_points: 80.0,
    trail_points: 25.0,
    slippage_points: 0.5,
  },
];

const mockMutate = vi.fn();

vi.mock('../../../hooks/useUnifiedBacktest', () => ({
  useUnifiedStrategies: () => ({ data: mockStrategies, isLoading: false }),
  useUnifiedPresets: () => ({ data: mockPresets, isLoading: false }),
  useRunUnifiedBacktest: () => ({
    mutate: mockMutate,
    isPending: false,
  }),
}));

function renderComponent() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <UnifiedBacktestPane />
    </QueryClientProvider>
  );
}

describe('UnifiedBacktestPane', () => {
  beforeEach(() => mockMutate.mockClear());

  it('renders strategy selector, universe scopes, contracts options, and run button', () => {
    renderComponent();

    expect(screen.getByRole('status')).toHaveTextContent('DATA NOT YET VERIFIED');
    expect(screen.getByText('NIFTY 50 • SuperTrend Intraday')).toBeInTheDocument();
    expect(screen.getByText(/Execution & Risk Mode/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Dynamic \(Live\)/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Manual Override/i })).toBeInTheDocument();
    expect(screen.getByText(/⚡ Dynamic Risk Engine Active/i)).toBeInTheDocument();
    expect(screen.getByText(/Instruments & Universe Scope/i)).toBeInTheDocument();
    expect(screen.getByText(/Contracts & Expiry Specs/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Single/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Indices/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Selected F&O/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /All F&O/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Backtest/i })).toBeEnabled();
  });

  it('keeps unsupported portfolio scopes unavailable', () => {
    renderComponent();

    expect(screen.getByRole('button', { name: 'Single' })).toBeEnabled();
    for (const name of ['Indices', 'Selected F&O', 'All F&O']) {
      const button = screen.getByRole('button', { name });
      expect(button).toBeDisabled();
      expect(button).toHaveAttribute('title', expect.stringContaining('Portfolio replay'));
    }
    expect(screen.getByText(/Portfolio replay is unavailable; select one instrument/)).toBeInTheDocument();
  });

  it('offers only the strategy the backtester can replay, and no A/B comparison', () => {
    renderComponent();

    const options = screen.getAllByRole('option').map((o) => o.textContent ?? '');
    expect(options.some((o) => /Triple SuperTrend/.test(o))).toBe(true);
    for (const retired of [/Adaptive Edge/i, /Navigator/i]) {
      expect(options.some((o) => retired.test(o))).toBe(false);
    }
    expect(screen.queryByText(/Old vs New/i)).toBeNull();
    expect(screen.queryByText(/simulat/i)).toBeNull();
  });

  it('allows selecting contract type and expiry cycle', () => {
    renderComponent();

    expect(screen.getByText(/Contract Type/i)).toBeInTheDocument();
    expect(screen.getByText(/Expiry Cycle/i)).toBeInTheDocument();
  });

  it('clicking run backtest submits configured payload with universe and contract parameters', () => {
    renderComponent();

    const runBtn = screen.getByRole('button', { name: /Run Backtest/i });
    fireEvent.click(runBtn);

    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        strategy: 'supertrend',
        contract_type: 'futures',
        expiry_cycle: 'weekly',
        dynamic_mode: true,
      }),
      expect.any(Object)
    );
  });

  it('blocks fractional lots and enables submission after correction', () => {
    renderComponent();
    const lots = screen.getByRole('spinbutton', { name: 'Lots' });
    const run = screen.getByRole('button', { name: /Run Backtest/i });
    fireEvent.change(lots, { target: { value: '1.5' } });
    expect(screen.getByRole('alert')).toHaveTextContent('whole number from 1 to 100 lots');
    expect(run).toBeDisabled();
    fireEvent.click(run);
    expect(mockMutate).not.toHaveBeenCalled();

    fireEvent.change(lots, { target: { value: '2' } });
    expect(run).toBeEnabled();
    fireEvent.click(run);
    expect(mockMutate).toHaveBeenCalledWith(expect.objectContaining({ num_lots: 2 }), expect.any(Object));
  });

  it('blocks zero manual stop distance and accepts a blank default', () => {
    renderComponent();
    fireEvent.click(screen.getByRole('button', { name: /Manual Override/i }));
    const stop = screen.getByRole('spinbutton', { name: 'Stop distance' });
    const run = screen.getByRole('button', { name: /Run Backtest/i });
    fireEvent.change(stop, { target: { value: '0' } });
    expect(screen.getByRole('alert')).toHaveTextContent('Use positive stop, target and trail distances');
    expect(run).toBeDisabled();

    fireEvent.change(stop, { target: { value: '' } });
    expect(run).toBeEnabled();
    fireEvent.click(run);
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({ dynamic_mode: false, stop_points: undefined }),
      expect.any(Object),
    );
  });
});
