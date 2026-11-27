import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { UnifiedBacktestPane, BacktestOpenPositions } from '../UnifiedBacktestPane';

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
vi.mock('../../kite/BacktestPane', () => ({ BacktestPane: () => <div>Native replay panel fixture</div> }));

vi.mock('../../../hooks/useUnifiedBacktest', () => ({
  useUnifiedStrategies: () => ({ data: mockStrategies, isLoading: false }),
  useUnifiedPresets: () => ({ data: mockPresets, isLoading: false }),
  useRunUnifiedBacktest: () => ({
    mutate: mockMutate,
    isPending: false,
  }),
}));

function renderComponent(lane: 'native' | 'proxy' = 'proxy') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const view = render(
    <QueryClientProvider client={qc}>
      <UnifiedBacktestPane />
    </QueryClientProvider>
  );
  if (lane === 'proxy') fireEvent.click(screen.getByRole('button', {name:'Generic SuperTrend proxy'}));
  return view;
}

describe('UnifiedBacktestPane', () => {
  beforeEach(() => mockMutate.mockClear());

  it('defaults to native SuperTrend without calling the generic proxy', () => {
    renderComponent('native');
    expect(screen.getByRole('button', {name:'Native SuperTrend'})).toHaveAttribute('aria-pressed','true');
    expect(screen.getByText('Native replay panel fixture')).toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', {name:'Generic SuperTrend proxy'}));
    expect(screen.queryByText('Native replay panel fixture')).toBeNull();
    expect(screen.getByRole('button', {name:/Run Backtest/i})).toBeEnabled();
  });

  it('renders strategy selector, universe scopes, contracts options, and run button', () => {
    renderComponent();

    expect(screen.getByRole('status')).toHaveTextContent('DATA NOT YET VERIFIED');
    expect(screen.getByText('NIFTY 50 • SuperTrend Intraday')).toBeInTheDocument();
    expect(screen.getByText(/Execution & Risk Mode/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Dynamic \(Research\)/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Manual Override/i })).toBeInTheDocument();
    expect(screen.getByText(/⚡ Modelled Risk Settings/i)).toBeInTheDocument();
    expect(screen.getByRole('note', { name: 'Research scope' })).toHaveTextContent(/does not establish live-strategy parity or arm trading/);
    expect(screen.getByText(/Instruments & Universe Scope/i)).toBeInTheDocument();
    expect(screen.getByText(/Contracts & Expiry Specs/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Single/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Indices/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Selected F&O/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /All F&O/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Backtest/i })).toBeEnabled();
  });

  it('refuses positional replay instead of submitting an unsupported timeframe', () => {
    renderComponent();
    const option = screen.getByRole('option', { name: '1 Day (Positional replay unavailable)' });
    expect(option).toBeDisabled();
    const select = option.closest('select')!;
    fireEvent.change(select, { target: { value: 'day' } });
    expect(screen.getByRole('button', { name: /Run Backtest/i })).toBeDisabled();
    expect(screen.getByText(/positional replay is unavailable here/)).toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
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
    expect(options.some((o) => /SuperTrend \(two-indicator proxy\)/.test(o))).toBe(true);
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

  it('deduplicates rapid submissions until the request settles', () => {
    renderComponent();
    const run=screen.getByRole('button',{name:/Run Backtest/i});
    fireEvent.click(run);
    fireEvent.click(run);
    expect(mockMutate).toHaveBeenCalledTimes(1);
    const callbacks=mockMutate.mock.calls[0][1];
    callbacks.onSettled();
    fireEvent.click(run);
    expect(mockMutate).toHaveBeenCalledTimes(2);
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


it('shows unresolved quantities separately from completed-trade statistics', () => {
  render(<BacktestOpenPositions positions={[{status:'OPEN_AT_END',trade_id:1,
    entry_time:'2026-05-04T10:00:00',mark_time:'2026-05-04T11:00:00',symbol:'NIFTY 50',
    direction:'LONG',entry_price:100,mark_price:105,estimated_liquidation_price:104,
    qty:1,partial_exit_qty:1,modelled_realized_pnl_inr:-15,modelled_unrealized_pnl_inr:-5,
    modelled_equity_pnl_inr:-20,estimated_exit_cost_inr:10,total_modelled_friction_inr:30,
    mae_points:0,mfe_points:6}]}/>);
  const region=screen.getByRole('region',{name:'Open positions at replay end'});
  expect(region).toHaveTextContent('1 units still open');
  expect(region).toHaveTextContent('1 units exited earlier');
  expect(region).toHaveTextContent('excluded from completed trades, win rates and Monte Carlo samples');
  expect(region).toHaveTextContent('-₹20.00');
});
