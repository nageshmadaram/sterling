import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render as rtlRender, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { GammaMoveSettings } from '../GammaMoveSettings';
import payload from './fixtures/gamma-move.json';

function render(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return rtlRender(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

let cfgQuery: any;
let updateState: any;

vi.mock('../../hooks/useGammaMove', () => ({
  useGammaMoveConfig: () => cfgQuery,
  useUpdateGammaMove: () => updateState,
}));

beforeEach(() => {
  cfgQuery = { isLoading: false, data: JSON.parse(JSON.stringify(payload)) };
  updateState = { mutate: vi.fn(), isPending: false };
  localStorage.clear();
});

describe('GammaMoveSettings / Gamma Unwind', () => {
  it('states the uploaded reference identity and execution separation', () => {
    render(<GammaMoveSettings />);
    const text = document.body.textContent ?? '';
    expect(text).toContain('GAMMA-UNWIND client 0.8.2');
    expect(text).toContain('S1.6.0');
    expect(text).toContain('Execution is an adapter, not part of the supplied client');
    expect(text).toContain('Only ENTRY can execute');
  });

  it('shows every reference settings family', () => {
    render(<GammaMoveSettings />);
    const text = document.body.textContent ?? '';
    for (const title of [
      'Execution adapter', 'Instruments', 'Daily zones', 'Watchlist and strike',
      'Watcher', 'Four gates', 'Trade follow-up', 'Schedule',
    ]) expect(text).toContain(title);
  });

  it('shows the client-fixed invariants instead of pretending they are editable', () => {
    render(<GammaMoveSettings />);
    const text = document.body.textContent ?? '';
    expect(text).toContain('1m base');
    expect(text).toContain('5m signal');
    expect(text).toContain('15m display');
    expect(text).toContain('Fixed at 1 in this version');
    expect(text).toContain('Highest open-interest strikes');
    expect(text).not.toContain('strategy.yaml top_n_oi');
  });

  it('exposes the reference watch, gate, hold and schedule settings', () => {
    render(<GammaMoveSettings />);
    const text = document.body.textContent ?? '';
    for (const label of [
      'OI drop alert', 'OI tolerance', 'Strong OI drop', 'Re-arm extra drop',
      'Volume SMA', 'Consolidation bars', 'Base zone gap', 'Liquidity bars',
      'Minimum average volume', 'Unwind ticks', 'Swing trading days',
      'Late-day warning', 'Expiry warning', 'Expiry switch threshold',
    ]) expect(text).toContain(label);
  });

  it('drafts settings locally and saves only on Apply', () => {
    render(<GammaMoveSettings />);
    // NumberField does not label its <input>; reach it through the field row.
    const executionLots = screen.getByText('Execution lots')
      .closest('div')!.parentElement!.querySelector('input[type="number"]') as HTMLInputElement;
    fireEvent.change(executionLots, { target: { value: '2' } });
    expect(updateState.mutate).not.toHaveBeenCalled();
    const apply = screen.getAllByRole('button').find((b) => /apply/i.test(b.textContent ?? ''));
    expect(apply).toBeTruthy();
    fireEvent.click(apply!);
    expect(updateState.mutate).toHaveBeenCalledTimes(1);
    expect(updateState.mutate.mock.calls[0][0].execution_lots).toBe(2);
  });

  it('says plainly that live Gamma Unwind is intraday-only and needs a broker stop', () => {
    render(<GammaMoveSettings />);
    const text = document.body.textContent ?? '';
    expect(text).toContain('trades intraday contracts only');
    expect(text).toContain('Live trades need a stop at Zerodha');
    expect(text).not.toMatch(/paper|simulat/i);
  });

  it('shows a loading state rather than an empty panel', () => {
    cfgQuery = { isLoading: true, data: undefined };
    render(<GammaMoveSettings />);
    expect(screen.getByText(/Loading Gamma Unwind settings/)).toBeTruthy();
  });

  it('does not expose removed Gamma Move calibration/15-minute-trigger controls', () => {
    render(<GammaMoveSettings />);
    const text = document.body.textContent ?? '';
    expect(text).not.toContain('level_proximity_pct');
    expect(text).not.toContain('min_price_gain_pct');
    expect(text).not.toContain('regime_multiplier');
    expect(text).not.toContain('15-minute OI bars');
  });
});

it('offers only supported Gamma stock controls and retains a custom selection in the draft', () => {
  cfgQuery.data.vocabularies.scan_stocks = ['RELIANCE', 'SBIN'];
  cfgQuery.data.config.stock_contracts = true;
  cfgQuery.data.config.scan_all_stocks = false;
  cfgQuery.data.config.scan_stocks = [];
  render(<GammaMoveSettings />);
  expect(screen.queryByText('Indices')).not.toBeInTheDocument();
  const stock = screen.getByRole('checkbox', { name: 'RELIANCE' });
  fireEvent.click(stock);
  expect(stock).toBeChecked();
  expect(screen.getByRole('region', { name: 'Unsaved settings changes' }).parentElement).toBe(document.body);
  fireEvent.click(screen.getByRole('button', { name: 'Apply changes' }));
  expect(updateState.mutate.mock.calls[0][0].scan_stocks).toEqual(['RELIANCE']);
});

it('keeps Gamma expiry-based without offering added horizon modes', () => {
  render(<GammaMoveSettings />);
  expect(screen.getByText('Original holding rules')).toBeInTheDocument();
  expect(screen.queryByRole('group', { name: 'Trading modes' })).not.toBeInTheDocument();
  expect(screen.getByText(/Expiry within 1 trading day uses the original Intraday hold/)).toBeInTheDocument();
});

// Audit 2026-11-13 UI-ST-07-1: this page must not arm real money on Apply.
describe('GammaMoveSettings / automatic entry is read-only here', () => {
  it('shows a mode chip and no switch that writes auto_execute', () => {
    render(<GammaMoveSettings />);
    expect(screen.queryByText('Algo execute')).toBeNull();
    expect(screen.getByTestId('gamma-algo-mode-chip').textContent).toMatch(/Off · manual only/);
    expect(screen.getByText(/Change it in Trading Config → Strategy mode/)).toBeTruthy();
  });

  it('names real money when the saved config is armed in the LIVE view', () => {
    cfgQuery.data.config.auto_execute = true;
    render(<GammaMoveSettings />);
    expect(screen.getByTestId('gamma-algo-mode-chip').textContent).toBe('ALGO · LIVE (real money)');
  });
});


it('explains reference checks without opaque gate identifiers', () => {
  render(<GammaMoveSettings />);
  const text = document.body.textContent ?? '';
  expect(text).toContain('Maximum consolidation width as a multiple of ATR');
  expect(text).toContain('percentage-point tolerance');
  expect(text).toContain('Minimum consolidation price range');
  expect(text).not.toContain('D68');
  expect(text).not.toContain('C primary range limit');
});


it('displays the server effective strike count instead of a conflicting saved value', () => {
  cfgQuery.data.client_effective.top_n_oi = 2;
  cfgQuery.data.config.top_n_oi = 1;
  render(<GammaMoveSettings />);
  expect(screen.getByText(/Fixed at 2 in this version/)).toBeInTheDocument();
  const input = screen.getByText('Highest open-interest strikes')
    .closest('div')!.parentElement!.querySelector('input');
  expect(input).toHaveValue(2);
  expect(input).toBeDisabled();
  expect(updateState.mutate).not.toHaveBeenCalled();
});
