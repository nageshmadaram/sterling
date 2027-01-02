/** Registered boards remain accessible for history even when scanning is off.
 * Four scanner boards, optional Price Rules and the separate Apex research board
 * share the dock; unknown scanner config is never treated as running.
 */
import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { fireEvent, render, screen, cleanup, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

// A FULL engine config. A minimal `{ engine_enabled }` crashes the pane on the
// first `.length` of a config array it expects to exist — the render throws before
// a single assertion runs, which reads as the test being wrong rather than the
// fixture.
const cfg: Record<string, unknown> = {
  engine_enabled: true, trail_target: 'fast', exit_mode: 'one_red', exit_aligned_trail: false,
  strike_moneyness: ['ATM'], scan_source: 'derivatives',
  scan_expiries: ['weekly', 'monthly'], scan_expiries_indices: null, scan_expiries_stocks: null,
  scan_indices: ['NIFTY 50'], scan_stocks: [], scan_all_stocks: false, auto_execute: false,
  risk_sizing: true, risk_pct: 1.0, max_lots: 10, expiry_square_off_days: 1, time_stop_bars: 0,
  stop_mode: 'both', directional_mode: false, vehicle: 'otm_options',
  enabled_vehicles: ['otm_options', 'deep_itm_options'], itm_depth: 'ITM10', target_delta: null,
  futures_expiry: 'near', adx_min: null, atr_pct_min: null, block_entry_minutes_before_close: 0,
  max_spread_pct: null, min_oi: null, max_daily_loss_pct: null, wire_risk_infra: false,
};

let stEnabled: boolean | undefined = true;
let gmEnabled: boolean | undefined = true;
let sbEnabled: boolean | undefined = true;

let priceRulesOn = true;
vi.mock('../../../hooks/usePriceRulesSwitch', () => ({
  usePriceRulesSwitch: () => ({ enabled: priceRulesOn, pending: false, toggle: vi.fn(), error: null }),
}));
vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineConfig: () => ({ data: { ...cfg, engine_enabled: stEnabled } }),
  useSetEngineConfig: () => ({ mutate: vi.fn(), isPending: false }),
  usePatchEngineConfig: () => ({ mutate: vi.fn(), isPending: false }),
  useResetEngineConfig: () => ({ mutate: vi.fn(), isPending: false }),
  useEngineSignals: () => ({ data: { generated_ms: 0, scanning: false, scanning_label: '', rows: [], next_scan_ms: 0, auto_scan: false, market_open: true } }),
  useRunScan: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false }),
  useCancelScan: () => ({ mutate: vi.fn(), isPending: false }),
  useStockRegistry: () => ({ data: [] }),
}));
vi.mock('../../../hooks/useKite', () => ({ useKiteStatus: () => ({ data: { connected: true }, isLoading: false }),
  useKiteQuote: () => ({ data: {} }) }));
vi.mock('../../../hooks/useGammaMove', () => ({
  useGammaMoveSnapshot: () => ({ data: null }),
  useGammaMoveConfig: () => ({ data: { config: { enabled: gmEnabled } } }),
  useGammaMoveScan: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false }),
  useUpdateGammaMove: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('../../../hooks/useEmaTrend', () => ({
  useEmaTrendConfig: () => ({ data: { revision: 7, config: { enabled: false, auto_execute: false } } }),
  useUpdateEmaTrend: () => ({ mutate: vi.fn(), isPending: false }),
  useEmaTrendSnapshot: () => ({ data: undefined }),
  useRunEmaTrendScan: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false }),
}));
vi.mock('../../../hooks/useSnapback', () => ({
  useSnapbackConfig: () => ({ data: { config: { enabled: sbEnabled } } }),
  useSnapbackSnapshot: () => ({ data: undefined }),
  useRunSnapbackScan: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false }),
  useUpdateSnapback: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('../../../hooks/useStepUp', () => ({
  useStepUpSignals: () => ({ isSuccess: true, isLoading: false, isError: false, data: { buy_count: 1, sell_count: 0, reason: null } }),
  resyncStepUpSignals: vi.fn(),
}));
vi.mock('../SterlingKiteEngineWithExpiry', () => ({ SterlingKiteEngineWithExpiry: () => <div /> }));
vi.mock('../board/StepUpBoard', () => ({ StepUpBoard: () => <div data-testid="stepup-board" /> }));
vi.mock('../board/SectorRsBoard', () => ({ SectorRsBoard: () => <div data-testid="sector-rs-board" /> }));
vi.mock('../board/NiftyRegimeBoard', () => ({ NiftyRegimeBoard: () => <div data-testid="nifty-regime-board" /> }));
vi.mock('../board/GammaMoveBoard', () => ({ GammaMoveBoard: () => <div data-testid="gamma-board" /> }));
vi.mock('../board/PriceRulesBoard', () => ({ PriceRulesBoard: () => <div data-testid="price-rules-board" /> }));
vi.mock('../board/EmaTrendBoard', () => ({ EmaTrendBoard: () => <div data-testid="ema-board" /> }));
vi.mock('../board/SnapbackBoard', () => ({ SnapbackBoard: () => <div data-testid="snapback-board" /> }));

// The SIDEBAR is the shell: it owns the tab strip and renders the active
// engine's pane inside itself. Rendering the pane alone gives you a board with no
// tabs, which is why the first version of this file found none.
import { useKiteSettings } from '../../../store/useKiteSettings';
import { useAppearance } from '../../../appearance/store';
import { AdaptiveEdgeRightSidebar } from '../AdaptiveEdgeRightSidebar';

function renderPane() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <AdaptiveEdgeRightSidebar onSelectSignal={vi.fn()} />
    </QueryClientProvider>,
  );
}

const tab = (name: string) => screen.queryAllByRole('tab', { name: new RegExp(name, 'i') });

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  useAppearance.getState().update({ interfaceMode: 'new' });
  useKiteSettings.setState({ defaultSignalEngine: 'supertrend', engineOrder: [] });
  stEnabled = true;
  gmEnabled = true; sbEnabled = true;
});
afterEach(cleanup);

describe('the dock follows the running switches', () => {
  it('exposes Price Rules while it is switched on and opens its signals board', async () => {
    priceRulesOn = true;
    renderPane();
    fireEvent.click(screen.getByRole('tab', { name: 'Open Price Rules strategy' }));
    expect(await screen.findByTestId('price-rules-board')).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Open Price Rules strategy' }).getAttribute('aria-selected')).toBe('true');
  });

  it('opens StepUp board immediately when StepUp tab is selected', async () => {
    renderPane();
    fireEvent.click(screen.getByRole('tab', { name: /StepUp signals strategy/i }));
    expect(await screen.findByTestId('stepup-board')).toBeTruthy();
    expect(screen.getByRole('tab', { name: /StepUp signals strategy/i }).getAttribute('aria-selected')).toBe('true');
  });

  it('opens Sector RS board immediately when Sector RS tab is selected', async () => {
    renderPane();
    fireEvent.click(screen.getByRole('tab', { name: 'Open Sector RS strategy' }));
    expect(await screen.findByTestId('sector-rs-board')).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Open Sector RS strategy' }).getAttribute('aria-selected')).toBe('true');
  });

  it('opens Nifty Regime board immediately when Nifty Regime tab is selected', async () => {
    renderPane();
    fireEvent.click(screen.getByRole('tab', { name: 'Open Nifty Regime strategy' }));
    expect(await screen.findByTestId('nifty-regime-board')).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Open Nifty Regime strategy' }).getAttribute('aria-selected')).toBe('true');
  });

  it('shows the registered scanners, StepUp right next to SuperTrend, and Price Rules', () => {
    renderPane();
    for (const name of ['SuperTrend', 'StepUp', 'Gamma Unwind', 'Snapback', 'EMA Trend']) {
      expect(tab(name).length, name).toBeGreaterThan(0);
    }
    expect(screen.getByRole('tab', { name: /SuperTrend/i })).toHaveTextContent('SuperTrend');
    expect(screen.getByRole('tab', { name: /StepUp/i })).toHaveTextContent('StepUp');
    for (const label of ['Sector RS', 'GTI-Approx', 'Nifty Regime', 'Price Rules', 'Apex', 'Vector']) {
      expect(screen.getByText(label, { exact: true })).toBeTruthy();
    }
    const allTabs = screen.getAllByRole('tab');
    expect(allTabs).toHaveLength(11);
    expect(allTabs[0].getAttribute('aria-label')).toMatch(/^SuperTrend/i);
    expect(allTabs[1].getAttribute('aria-label')).toMatch(/Sector RS/i);
    expect(allTabs[2].getAttribute('aria-label')).toMatch(/Nifty Regime/i);
    expect(allTabs[3].getAttribute('aria-label')).toMatch(/StepUp/i);
    expect(screen.getByRole('tab', { name: 'Open Apex signals strategy' })).toBeTruthy();
  });

  it('keeps uppercase engine labels in Classic', () => {
    useAppearance.getState().update({ interfaceMode: 'classic' });
    renderPane();
    expect(screen.getByText('SUPERTREND')).toBeTruthy();
    expect(screen.getByText('STEPUP')).toBeTruthy();
    for (const label of ['SECTOR RS', 'GTI-APPROX', 'NIFTY REGIME', 'PRICE RULES', 'APEX', 'VECTOR']) {
      expect(screen.getByText(label, { exact: true })).toBeTruthy();
    }
  });

  it('hides Price Rules while its Trading Config switch is off', () => {
    priceRulesOn = false;
    renderPane();
    expect(screen.queryByRole('tab', { name: 'Open Price Rules strategy' })).toBeNull();
    expect(screen.queryByTestId('price-rules-board')).toBeNull();
    priceRulesOn = true;
  });

  it('never offers a retired strategy', () => {
    renderPane();
    for (const name of ['Adaptive Edge', 'Intraday', 'Opening', 'Navigator']) {
      expect(tab(name), name).toHaveLength(0);
    }
  });

  it('keeps Gamma history accessible when scanning is off', () => {
    gmEnabled = false;
    renderPane();
    expect(tab('Gamma Unwind')).toHaveLength(1);
    // ...and takes nothing else with it.
    expect(tab('Snapback').length).toBeGreaterThan(0);
    expect(tab('SuperTrend').length).toBeGreaterThan(0);
  });

  it('keeps Snapback history accessible when scanning is off', () => {
    sbEnabled = false;
    renderPane();
    expect(tab('Snapback')).toHaveLength(1);
    expect(tab('Gamma Unwind').length).toBeGreaterThan(0);
  });

  it('keeps SuperTrend history accessible when scanning is off', () => {
    stEnabled = false;
    renderPane();
    expect(tab('SuperTrend')).toHaveLength(1);
  });

  it('keeps the board accessible when config is unavailable', () => {
    gmEnabled = undefined;
    renderPane();
    expect(tab('Gamma Unwind')).toHaveLength(1);
  });

  it('switches active tab when kite-default-engine-changed event is dispatched', async () => {
    renderPane();
    const stTab = screen.getByRole('tab', { name: /^SuperTrend/i });
    expect(stTab).toHaveAttribute('aria-selected', 'true');

    act(() => {
      window.dispatchEvent(new CustomEvent('kite-default-engine-changed', { detail: 'gamma_move' }));
    });

    await waitFor(() => {
      const gmTab = screen.getByRole('tab', { name: /^Gamma Unwind/i });
      expect(gmTab).toHaveAttribute('aria-selected', 'true');
    });
  });
});
