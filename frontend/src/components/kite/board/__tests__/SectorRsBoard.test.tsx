import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const mockGet = vi.fn();

vi.mock('../../../../utils/api', () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    put: vi.fn(),
  },
}));

vi.mock('../../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ data: { connected: true, account_id: 'acc-1' } }),
  useKiteLtp: () => ({ data: undefined }),
}));

vi.mock('../../../../store/useViewStore', () => ({
  useIsSimulation: () => false,
}));

import { SectorRsBoard, SectorRsSettingsPanel, type SectorRsSignalsFeedPayload, type SectorRsSnapshot } from '../SectorRsBoard';
import { useOrderWindowStore } from '../../../../store/useOrderWindowStore';

const FEED: SectorRsSignalsFeedPayload = {
  strategy: 'sector_rs',
  strategy_name: 'Sector RS',
  source: 'live_kite',
  source_note: null,
  scan_state: 'ready',
  scanned_count: 18,
  universe_count: 18,
  market_open: true,
  as_of: '2027-01-02T10:30:00+05:30',
  total_signals: 4,
  active_count: 1,
  closed_count: 3,
  wins: 2,
  losses: 1,
  net_points: 52.0,
  mapping_source: 'account_sector_map',
  unmapped_sectors: [],
  days: [
    {
      session_date: '2027-01-02',
      anchor: {
        regime: 'BULLISH',
        symbol: 'NSE:NIFTY 50',
        chg_pct: 0.52,
        clv: 0.85,
        body_ratio: 0.77,
        or_high: 24645,
        or_low: 24530,
        reason: '09:45 30m close bullish (+0.52%).',
      },
      sectors: [
        {
          index_key: 'NSE:NIFTY AUTO',
          label: 'Auto',
          rs_score: 0.91,
          chg_prev_pct: 1.55,
          rank: 1,
          picked: true,
          overlap_warning: false,
          available: true,
        },
      ],
      unmapped_sectors: [],
    },
    {
      session_date: '2027-01-01',
      anchor: {
        regime: 'BEARISH',
        symbol: 'NSE:NIFTY 50',
        chg_pct: -0.61,
        clv: 0.14,
        body_ratio: 0.72,
        or_high: 24590,
        or_low: 24460,
        reason: '09:45 30m close bearish (-0.61%).',
      },
      sectors: [
        {
          index_key: 'NSE:NIFTY IT',
          label: 'IT',
          rs_score: 0.84,
          chg_prev_pct: -1.42,
          rank: 1,
          picked: true,
          overlap_warning: false,
          available: true,
        },
      ],
      unmapped_sectors: [],
    },
    {
      session_date: '2026-12-30',
      anchor: {
        regime: 'BULLISH',
        symbol: 'NSE:NIFTY 50',
        chg_pct: 0.44,
        clv: 0.78,
        body_ratio: 0.65,
        or_high: 24400,
        or_low: 24300,
        reason: '09:45 30m close bullish (+0.44%).',
      },
      sectors: [],
      unmapped_sectors: [],
    },
  ],
  signals: [
    {
      id: 'srs-2027-01-02-M&M',
      session_date: '2027-01-02',
      signal_time: '10:00 IST',
      symbol: 'M&M',
      symbol_key: 'NSE:M&M',
      exchange: 'NSE',
      sector_key: 'NSE:NIFTY AUTO',
      sector_label: 'Auto',
      direction: 'LONG',
      side: 'BUY',
      setup_type: 'OR_BREAKOUT',
      entry_price: 3022,
      current_price: 3040,
      stop_loss: 2994,
      target: 3092,
      target_2: 3130,
      exit_price: null,
      exit_time: null,
      points_diff: 18,
      points_pct: 0.6,
      status: 'ACTIVE',
      proximity_state: 'OPTIMAL_ENTRY',
      signed_dist_pct: 0.12,
      chase_risk_ratio: 0.1,
      chase_band: 8.4,
      nominal_rr: 2.5,
      effective_rr: 2.27,
      rs_vs_nifty: 1.58,
      rs_vs_sector: 0.55,
      consolidated_rank: 1,
      selected_pick: true,
      overlap_blocked: false,
      levels: {
        pdh: 3095,
        pdl: 2955,
        pdc: 2970,
        orh_30: 3020,
        orl_30: 2992,
        swing_high_15: 3025,
        swing_low_15: 2996,
        ema20_15: 3012,
        atr_15: 10,
      },
      historical: false,
      order_eligible: true,
      reason: 'Optimal trigger zone (+0.12% past entry).',
    },
    {
      id: 'srs-2027-01-02-TATAMOTORS',
      session_date: '2027-01-02',
      signal_time: '10:15 IST',
      symbol: 'TATAMOTORS',
      symbol_key: 'NSE:TATAMOTORS',
      exchange: 'NSE',
      sector_key: 'NSE:NIFTY AUTO',
      sector_label: 'Auto',
      direction: 'LONG',
      side: 'BUY',
      setup_type: 'PULLBACK_BOUNCE',
      entry_price: 810,
      current_price: 820,
      stop_loss: 798,
      target: 838,
      target_2: 850,
      exit_price: null,
      exit_time: null,
      points_diff: 0,
      points_pct: 0,
      status: 'TOO_LATE',
      proximity_state: 'TOO_LATE',
      signed_dist_pct: 1.23,
      chase_risk_ratio: 0.83,
      chase_band: 2.8,
      nominal_rr: 2.33,
      effective_rr: 1.4,
      rs_vs_nifty: 1.12,
      rs_vs_sector: 0.1,
      consolidated_rank: 2,
      selected_pick: false,
      overlap_blocked: false,
      levels: {
        pdh: 840,
        pdl: 790,
        pdc: 795,
        orh_30: 809,
        orl_30: 797,
        swing_high_15: 821,
        swing_low_15: 801,
        ema20_15: 806,
        atr_15: 4,
      },
      historical: false,
      order_eligible: false,
      reason: 'Too late: moved past optimal chase band.',
    },
    {
      id: 'srs-2027-01-01-INFY',
      session_date: '2027-01-01',
      signal_time: '10:00 IST',
      symbol: 'INFY',
      symbol_key: 'NSE:INFY',
      exchange: 'NSE',
      sector_key: 'NSE:NIFTY IT',
      sector_label: 'IT',
      direction: 'SHORT',
      side: 'SELL',
      setup_type: 'OR_BREAKDOWN',
      entry_price: 1880,
      current_price: 1840,
      stop_loss: 1898,
      target: 1840,
      target_2: 1820,
      exit_price: 1840,
      exit_time: '13:30 IST',
      points_diff: 40,
      points_pct: 2.13,
      status: 'TARGET_HIT',
      proximity_state: 'OPTIMAL_ENTRY',
      signed_dist_pct: -0.05,
      chase_risk_ratio: 0.05,
      chase_band: 5.4,
      nominal_rr: 2.22,
      effective_rr: 2.1,
      rs_vs_nifty: -1.4,
      rs_vs_sector: -0.4,
      consolidated_rank: 1,
      selected_pick: true,
      overlap_blocked: false,
      levels: {
        pdh: 1905,
        pdl: 1835,
        pdc: 1895,
        orh_30: 1881,
        orl_30: 1865,
        swing_high_15: 1892,
        swing_low_15: 1840,
        ema20_15: 1872,
        atr_15: 7,
      },
      historical: true,
      order_eligible: false,
      reason: 'Short target reached after 09:45 bearish breakdown.',
    },
    {
      id: 'srs-2026-12-30-HDFCBANK',
      session_date: '2026-12-30',
      signal_time: '10:15 IST',
      symbol: 'HDFCBANK',
      symbol_key: 'NSE:HDFCBANK',
      exchange: 'NSE',
      sector_key: 'NSE:NIFTY BANK',
      sector_label: 'Bank Nifty',
      direction: 'LONG',
      side: 'BUY',
      setup_type: 'OR_BREAKOUT',
      entry_price: 1740,
      current_price: 1752,
      stop_loss: 1724,
      target: 1776,
      target_2: 1795,
      exit_price: 1752,
      exit_time: '15:15 IST',
      points_diff: 12,
      points_pct: 0.69,
      status: 'EOD_EXIT',
      proximity_state: 'OPTIMAL_ENTRY',
      signed_dist_pct: 0.08,
      chase_risk_ratio: 0.1,
      chase_band: 4.8,
      nominal_rr: 2.25,
      effective_rr: 2.05,
      rs_vs_nifty: 0.9,
      rs_vs_sector: 0.3,
      consolidated_rank: 1,
      selected_pick: true,
      overlap_blocked: false,
      levels: {
        pdh: 1780,
        pdl: 1720,
        pdc: 1732,
        orh_30: 1739,
        orl_30: 1726,
        swing_high_15: 1754,
        swing_low_15: 1728,
        ema20_15: 1738,
        atr_15: 6,
      },
      historical: true,
      order_eligible: false,
      reason: 'Closed at 15:15 EOD.',
    },
  ],
  rules_summary: {
    style: 'Top-Down Nifty 30m RS · Top 3 Sectors · 30m/15m S/R',
    entry_window: '09:45–14:30 IST',
    eod_exit: '15:15 IST',
    filters: 'CLV + RS + ChaseBand + Eff R:R >= 1.5',
  },
  read_only: true,
  live_execution: false,
  auto_execution: false,
  disclaimer: 'Read-only Sector RS signals.',
};

describe('SectorRsBoard', () => {
  beforeEach(() => {
    mockGet.mockReset();
    useOrderWindowStore.setState({ isOpen: false, options: null });
  });
  afterEach(cleanup);

  it('renders Nifty-Regime-style date-grouped multi-day feed with filters, drawers, and manual ticket', async () => {
    mockGet.mockResolvedValue(FEED);
    const openChart = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SectorRsBoard onOpenChart={openChart} />
      </QueryClientProvider>,
    );

    // Only latest session ("Today") expanded by default; older sessions collapsed
    expect(await screen.findByText('Today')).toBeTruthy();
    expect(screen.getByText('Yesterday')).toBeTruthy();
    expect(screen.getByText('30 Dec 2026')).toBeTruthy();

    expect(screen.getByText('M&M')).toBeTruthy();
    expect(screen.getByText('TATAMOTORS')).toBeTruthy();
    expect(screen.queryByText('INFY')).toBeNull();
    expect(screen.queryByText('HDFCBANK')).toBeNull();

    // Expand collapsed Yesterday & older historical session
    fireEvent.click(screen.getByRole('button', { name: /Yesterday/i }));
    expect(screen.getByText('INFY')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /30 Dec 2026/i }));
    expect(screen.getByText('HDFCBANK')).toBeTruthy();

    // Tap signal headline to open inline drawer and trigger Chart callback
    fireEvent.click(screen.getByRole('button', { name: 'M&M Auto details' }));
    expect(screen.getByText('NSE:M&M')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Chart' }));
    expect(openChart).toHaveBeenCalledWith('NSE:M&M');

    // Open Top-N pill dropdown -> choose Top 1 -> rank #2 TATAMOTORS is filtered out
    fireEvent.click(screen.getByRole('button', { name: 'Filter top picks' }));
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Top 1' }));
    expect(screen.queryByText('TATAMOTORS')).toBeNull();
    expect(screen.getByText('M&M')).toBeTruthy();

    // Manual Buy ticket on LIVE M&M
    fireEvent.click(screen.getByRole('button', { name: 'BUY M&M' }));
    expect(useOrderWindowStore.getState().isOpen).toBe(true);
    expect(useOrderWindowStore.getState().options?.symbol).toBe('M&M');
    expect(useOrderWindowStore.getState().options?.tag).toBe('SECTOR_RS');
  });

  it('renders scanning progress and calendar date range popover cleanly', async () => {
    mockGet.mockResolvedValue({
      ...FEED,
      scan_state: 'scanning',
      scanned_count: 7,
      universe_count: 20,
      days: [],
      signals: [],
    });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SectorRsBoard />
      </QueryClientProvider>,
    );

    expect(await screen.findByText('Scanning Sector RS (7/20)')).toBeTruthy();

    // Open calendar popover
    fireEvent.click(screen.getByRole('button', { name: 'Open calendar' }));
    expect(screen.getByRole('dialog', { name: 'Filter by date or range' })).toBeTruthy();
  });

  it('defaults to Signals and toggles to Analysis Desk with candle SVG, tornado RS, and proximity runway', async () => {
    const SNAPSHOT: SectorRsSnapshot = {
      strategy: 'sector_rs',
      strategy_name: 'Sector RS',
      session_date: '2027-01-02',
      evaluated_at: '2027-01-02T10:15:00+05:30',
      market_open: true,
      mapping_source: 'account_sector_map',
      classification_issue: null,
      universe_fingerprint: 'fp-1',
      catalog_count: 31417,
      selected_count: 420,
      unmapped_sectors: [],
      unavailable_indices: [],
      anchor: {
        regime: 'BULLISH',
        symbol: 'NSE:NIFTY 50',
        open: 25150,
        high: 25218.15,
        low: 25138.8,
        close: 25218.15,
        prev_close: 25195.5,
        chg_pct: 0.09,
        clv: 0.8,
        body_ratio: 0.77,
        or_high: 25218.15,
        or_low: 25138.8,
        confirmed_at: '2027-01-02T09:15:00+05:30',
        reason: 'Later 30m close broke above Opening Range High 25218.15 (+0.09%).',
      },
      sectors: [
        { index_key: 'NSE:NIFTY AUTO', label: 'Auto', rs_score: 0.64, chg_prev_pct: 0.73, rank: 1, picked: true, overlap_warning: false, constituent_count: 14, available: true },
        { index_key: 'NSE:NIFTY FIN SERVICE', label: 'Finance', rs_score: 0.09, chg_prev_pct: 0.18, rank: 2, picked: true, overlap_warning: false, constituent_count: 20, available: true },
        { index_key: 'NSE:NIFTY BANK', label: 'BankNifty', rs_score: 0.02, chg_prev_pct: 0.11, rank: 3, picked: false, overlap_warning: true, constituent_count: 12, available: true },
        { index_key: 'NSE:NIFTY IT', label: 'IT', rs_score: -0.55, chg_prev_pct: -0.46, rank: 6, picked: false, overlap_warning: false, constituent_count: 10, available: true },
      ],
      candidates: [
        {
          key: 'NSE:M&M',
          tradingsymbol: 'M&M',
          exchange: 'NSE',
          sector_key: 'NSE:NIFTY AUTO',
          sector_label: 'Auto',
          direction: 'LONG',
          chg_prev_pct: 1.9,
          chg_open_pct: 1.4,
          rs_vs_nifty: 1.81,
          rs_vs_sector: 0.55,
          setup_type: 'OR_BREAKOUT',
          levels: { pdh: 3095, pdl: 2955, pdc: 2970, orh_30: 3020, orl_30: 2992, r1_30: 3095, s1_30: 2955, swing_high_15: 3025, swing_low_15: 2996, ema20_15: 3012, atr_15: 10 },
          entry: 3022,
          stop_loss: 2994,
          target_1: 3092,
          target_2: 3130,
          ltp: 3024,
          signed_dist_pct: 0.07,
          chase_risk_ratio: 0.07,
          chase_band: 8.4,
          nominal_rr: 2.5,
          effective_rr: 2.27,
          state: 'OPTIMAL_ENTRY',
          consolidated_rank: 1,
          selected_pick: true,
          overlap_blocked: false,
          reason: 'Optimal trigger zone: +0.07% past entry.',
          signal_at: '2027-01-02T10:00:00+05:30',
        },
      ],
      winner: null,
      read_only: true,
      live_execution: false,
      auto_execution: false,
      order_eligible: true,
      disclaimer: 'Read-only Sector RS signals.',
    };

    mockGet.mockImplementation((url: string) => {
      if (url.includes('/snapshot')) return Promise.resolve(SNAPSHOT);
      return Promise.resolve(FEED);
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SectorRsBoard />
      </QueryClientProvider>,
    );

    // Lands on Signals mode first without requesting /snapshot
    expect(await screen.findByText('Today')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Signals' }).getAttribute('aria-pressed')).toBe('true');
    expect(mockGet.mock.calls.some(([u]) => String(u).includes('/snapshot'))).toBe(false);

    // Toggle to Analysis mode
    fireEvent.click(screen.getByRole('button', { name: 'Analysis' }));
    expect(screen.getByRole('button', { name: 'Analysis' }).getAttribute('aria-pressed')).toBe('true');
    expect(await screen.findByText(/STAGE 01 · NIFTY 50/)).toBeTruthy();
    expect(await screen.findByText('31,417 NSE')).toBeTruthy();
    expect(screen.getByText(/STAGE 02 · SECTOR RS RANKING/)).toBeTruthy();
    expect(screen.getByText('ORH 25,218.15')).toBeTruthy();
    expect(screen.getByText('ORL 25,138.80')).toBeTruthy();
    expect(screen.getByText('PICK #1 · OPTIMAL')).toBeTruthy();
    expect(screen.getByText(/STAGE 03 · CONSOLIDATION & PROXIMITY GATE/)).toBeTruthy();

    // Toggle back to Signals mode
    fireEvent.click(screen.getByRole('button', { name: 'Signals' }));
    expect(await screen.findByText('Today')).toBeTruthy();
  });

  it('shows 4-stage pipeline gate checklist cleanly when no candidates exist and sectors are unmapped', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url.includes('/snapshot')) {
        return Promise.resolve({
          strategy: 'sector_rs',
          strategy_name: 'Sector RS',
          session_date: '2027-01-02',
          evaluated_at: '2027-01-02T10:15:00+05:30',
          market_open: true,
          mapping_source: 'unmapped',
          classification_issue: 'CLASSIFICATION_NOT_IMPORTED',
          universe_fingerprint: 'fp-1',
          catalog_count: 31417,
          selected_count: 0,
          unmapped_sectors: ['NSE:NIFTY AUTO', 'NSE:NIFTY FIN SERVICE'],
          unavailable_indices: [],
          anchor: {
            regime: 'BULLISH',
            symbol: 'NSE:NIFTY 50',
            open: 25150,
            high: 25218.15,
            low: 25138.8,
            close: 25218.15,
            prev_close: 25195.5,
            chg_pct: 0.09,
            clv: 0.8,
            body_ratio: 0.77,
            or_high: 25218.15,
            or_low: 25138.8,
            confirmed_at: '2027-01-02T09:15:00+05:30',
            reason: 'Later 30m close broke above Opening Range High 25218.15 (+0.09%).',
          },
          sectors: [
            { index_key: 'NSE:NIFTY AUTO', label: 'Auto', rs_score: 0.64, chg_prev_pct: 0.73, rank: 1, picked: true, overlap_warning: false, constituent_count: 0, available: true },
            { index_key: 'NSE:NIFTY FIN SERVICE', label: 'Finance', rs_score: 0.09, chg_prev_pct: 0.18, rank: 2, picked: true, overlap_warning: false, constituent_count: 0, available: true },
          ],
          candidates: [],
          winner: null,
          read_only: true,
          live_execution: false,
          auto_execution: false,
          order_eligible: true,
          disclaimer: 'Read-only Sector RS signals.',
        });
      }
      return Promise.resolve(FEED);
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SectorRsBoard />
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Analysis' }));
    expect(await screen.findByText('Broker-Catalog Constituents')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Map Stocks' })).toBeTruthy();
    expect(screen.getByText('Assign Stocks →')).toBeTruthy();
  });

  it('lists all broker NSE indices in Settings with add/remove and clear auto-classification status', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url.includes('/config')) {
        return Promise.resolve({
          config: {
            clv_bull: 0.6,
            clv_bear: 0.4,
            min_body_ratio: 0.45,
            top_sectors: 3,
            per_sector_stocks: 3,
            max_exhaustion_pct: 4.5,
            max_stop_pct: 1.5,
            min_effective_rr: 1.5,
            max_concurrent_picks: 1,
            allow_overlap_bank_fin: false,
            anchor_index: 'NSE:NIFTY 50',
            sector_keys: ['NSE:NIFTY AUTO', 'NSE:NIFTY IT'],
            sector_members: {},
          },
          available_indices: [
            { key: 'NSE:NIFTY 50', symbol: 'NIFTY 50', name: 'NIFTY 50', selected: true, enabled: false, is_anchor: true, resolved_count: 0, manual_count: 0, source: 'none' },
            { key: 'NSE:NIFTY AUTO', symbol: 'NIFTY AUTO', name: 'NIFTY AUTO', selected: true, enabled: true, is_anchor: false, resolved_count: 49, manual_count: 0, source: 'classification' },
            { key: 'NSE:NIFTY IT', symbol: 'NIFTY IT', name: 'NIFTY IT', selected: true, enabled: true, is_anchor: false, resolved_count: 40, manual_count: 0, source: 'classification' },
            { key: 'NSE:NIFTY METAL', symbol: 'NIFTY METAL', name: 'NIFTY METAL', selected: false, enabled: false, is_anchor: false, resolved_count: 25, manual_count: 0, source: 'classification' },
            { key: 'NSE:NIFTY500 SHARIAH', symbol: 'NIFTY500 SHARIAH', name: 'NIFTY500 SHARIAH', selected: false, enabled: false, is_anchor: false, resolved_count: 0, manual_count: 0, source: 'none' },
          ],
          classification_summary: {
            source: 'operator_classification',
            total_rows: 1485,
            known_at: '2026-12-01T09:00:00+05:30',
            valid_until: '2026-12-19T00:40:00+05:30',
            issue: null,
          },
          universe_fingerprint: 'fp-1',
        });
      }
      return Promise.resolve({ items: [], total_matches: 0 });
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SectorRsSettingsPanel />
      </QueryClientProvider>,
    );

    expect(await screen.findByText(/Ranked Indices \(2 \/ 20 active\)/)).toBeTruthy();
    expect(screen.getByText(/Using 1,485 imported classification stocks automatically\./)).toBeTruthy();
    expect(screen.queryByText('NIFTY500 SHARIAH')).toBeNull();

    // Add NIFTY METAL from the clean hairline broker index list
    const addButtons = screen.getAllByRole('button', { name: 'Add' });
    expect(addButtons).toHaveLength(1);
    fireEvent.click(addButtons[0]);
    expect(screen.getByText(/Ranked Indices \(3 \/ 20 active\)/)).toBeTruthy();
  });
});
