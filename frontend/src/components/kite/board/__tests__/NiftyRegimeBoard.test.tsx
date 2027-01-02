import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const mockGet = vi.fn();

vi.mock('../../../../utils/api', () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
  },
}));

import { NiftyRegimeBoard } from '../NiftyRegimeBoard';
import { useOrderWindowStore } from '../../../../store/useOrderWindowStore';

function makeRow(overrides: Record<string, unknown>) {
  return {
    id: 'r-1',
    session_date: '2027-01-01',
    signal_time: '10:00 IST',
    symbol: 'NIFTY2710525100CE',
    display_contract: 'NIFTY 25100 CE',
    underlying: 'NIFTY',
    asset_class: 'index',
    strike: 25100,
    side: 'CE',
    action: 'BUY',
    expiry: '2027-01-05',
    lot_size: 65,
    entry_price: 150.0,
    current_price: 180.0,
    points_diff: 30.0,
    points_pct: 20.0,
    pnl_per_lot_inr: 1950.0,
    stop_loss: 120.0,
    target: 210.0,
    exit_price: 180.0,
    exit_time: '11:30 IST',
    status: 'EOD_EXIT',
    spot_at_entry: 25080.0,
    spot_current: 25140.0,
    feasibility_score: 78,
    setup_name: 'OR Breakout Long',
    pdf_concepts: ['01/20', '10/20'],
    reason: 'Closed > OR high with EMA9>EMA21',
    data_source: 'archive_raw_json',
    historical: true,
    order_eligible: false,
    ...overrides,
  };
}

const MULTI_DAY_FEED = {
  source: 'historical_archive',
  scan_state: 'fallback',
  scanned_count: 0,
  universe_count: 0,
  index_count: 5,
  stock_count: 0,
  market_open: false,
  as_of: '2027-01-01T16:00:00+05:30',
  total_signals: 6,
  active_count: 0,
  closed_count: 5,
  wins: 3,
  losses: 2,
  net_points: 52.0,
  sessions: [],
  signals: [
    makeRow({ id: 'watch-1', session_date: '2027-01-01', display_contract: 'NIFTY 25900 CE', status: 'BASELINE_REF', points_diff: 0 }),
    makeRow({ id: 'd1', session_date: '2027-01-01', display_contract: 'NIFTY 25100 CE', signal_time: '10:00 IST', entry_price: 150, current_price: 185, points_diff: 35, status: 'TARGET_HIT' }),
    makeRow({ id: 'd2', session_date: '2026-12-31', display_contract: 'NIFTY 25050 PE', side: 'PE', signal_time: '11:00 IST', entry_price: 120, current_price: 96, points_diff: -24, status: 'STOP_HIT' }),
    makeRow({ id: 'd3', session_date: '2026-12-30', display_contract: 'NIFTY 25000 CE', signal_time: '10:30 IST', entry_price: 140, current_price: 162, points_diff: 22, status: 'EOD_EXIT' }),
    makeRow({ id: 'd4', session_date: '2026-12-29', display_contract: 'NIFTY 24950 PE', side: 'PE', signal_time: '13:00 IST', entry_price: 100, current_price: 130, points_diff: 30, status: 'TARGET_HIT' }),
    makeRow({ id: 'd5', session_date: '2026-12-28', display_contract: 'NIFTY 24900 CE', signal_time: '09:45 IST', entry_price: 110, current_price: 99, points_diff: -11, status: 'STOP_HIT' }),
  ],
  rules_summary: {
    style: 'Long-option defined-risk (BUY CE / BUY PE) — 2:1 R:R',
    stop_loss_pct: 20,
    target_pct: 40,
    entry_window: '09:45–14:30 IST',
    eod_exit: '15:15 IST',
    pdf_filters: 'OR breakout + EMA9/EMA21 + 20% SL / 40% Target',
  },
  read_only: true,
  auto_execution: false,
  disclaimer: 'Manual order ticket only.',
};

function renderBoard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <NiftyRegimeBoard />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  mockGet.mockReset();
  useOrderWindowStore.getState().closeOrderWindow();
  mockGet.mockImplementation((url: string) => {
    if (url === '/api/v1/kite/status') {
      return Promise.resolve({ connected: false, account_id: null, message: 'Not connected' });
    }
    if (url.startsWith('/api/v1/nifty-regime/signals')) {
      return Promise.resolve(MULTI_DAY_FEED);
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
});

afterEach(cleanup);

describe('NiftyRegimeBoard (universal indices & F&O stocks feed)', () => {
  it('shows only latest session expanded, older days collapsed, loads older days progressively, and excludes WATCH rows', async () => {
    renderBoard();

    expect(await screen.findByText('NIFTY 25100 CE')).toBeTruthy();
    expect(screen.queryByText('NIFTY 25050 PE')).toBeNull();
    expect(screen.getByText('Today')).toBeTruthy();
    expect(screen.getByText('Yesterday')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Yesterday/i }));
    expect(screen.getByText('NIFTY 25050 PE')).toBeTruthy();

    expect(screen.queryByText('NIFTY 25900 CE')).toBeNull();
    expect(screen.queryByText('WATCH')).toBeNull();

    const calBtn = screen.getByRole('button', { name: 'Open calendar' });
    expect(calBtn.textContent?.trim()).toBe('');

    expect(screen.getByText('30 Dec 2026')).toBeTruthy();
    expect(screen.queryByText('NIFTY 25000 CE')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /30 Dec 2026/i }));
    expect(screen.getByText('NIFTY 25000 CE')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Load older days (2)' }));
    expect(screen.getByText('29 Dec 2026')).toBeTruthy();
    expect(screen.getByText('28 Dec 2026')).toBeTruthy();

    const buyCeBadge = screen.getAllByText('BUY CE')[0];
    const buyPeBadge = screen.getByText('BUY PE');
    expect(buyCeBadge.className).toContain('nr-side-pill--ce');
    expect(buyPeBadge.className).toContain('nr-side-pill--pe');
    expect(buyPeBadge.className).not.toContain('nr-neg');

    expect(screen.getByText('185.00 (+35.00)')).toBeTruthy();
    expect(screen.getByText('96.00 (−24.00)')).toBeTruthy();

    expect(screen.queryByText('Closed > OR high with EMA9>EMA21')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'NIFTY 25100 CE details' }));
    expect(screen.getByText('Closed > OR high with EMA9>EMA21')).toBeTruthy();
    expect(screen.getByText('SL / Target')).toBeTruthy();
  });

  it('supports single-day, date-range, and Last 5D calendar presets with zero extra API calls', async () => {
    renderBoard();
    await screen.findByText('NIFTY 25100 CE');

    const signalCalls = () =>
      mockGet.mock.calls.filter(([url]) => String(url).startsWith('/api/v1/nifty-regime/signals')).length;
    expect(signalCalls()).toBe(1);

    const calBtn = screen.getByRole('button', { name: 'Open calendar' });
    fireEvent.click(calBtn);
    const dialog = screen.getByRole('dialog', { name: 'Filter by date or range' });

    fireEvent.click(within(dialog).getByRole('button', { name: 'Last 5D' }));
    expect(calBtn.textContent).toContain('Last 5D');
    expect(screen.getByText('NIFTY 24950 PE')).toBeTruthy();
    expect(screen.getByText('NIFTY 24900 CE')).toBeTruthy();

    fireEvent.click(calBtn);
    const decDialog = screen.getByRole('dialog', { name: 'Filter by date or range' });
    fireEvent.click(within(decDialog).getByRole('button', { name: 'Previous month' }));
    fireEvent.click(within(decDialog).getByRole('button', { name: /28 Dec, 1 signal/i }));
    fireEvent.click(within(decDialog).getByRole('button', { name: /30 Dec, 1 signal/i }));
    fireEvent.click(within(decDialog).getByRole('button', { name: 'Done' }));

    expect(calBtn.textContent).toContain('28–30 Dec');
    expect(screen.getByText('NIFTY 24900 CE')).toBeTruthy();
    expect(screen.getByText('NIFTY 24950 PE')).toBeTruthy();
    expect(screen.getByText('NIFTY 25000 CE')).toBeTruthy();
    expect(screen.queryByText('NIFTY 25100 CE')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    expect(calBtn.textContent?.trim()).toBe('');
    expect(screen.getByText('NIFTY 25100 CE')).toBeTruthy();
    expect(signalCalls()).toBe(1);
  });

  it('filters universal Indices vs F&O Stocks, shows scan progress, and opens Buy ticket on live ACTIVE row', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      if (url.startsWith('/api/v1/nifty-regime/signals')) {
        return Promise.resolve({
          ...MULTI_DAY_FEED,
          source: 'live_kite',
          scan_state: 'scanning',
          scanned_count: 6,
          universe_count: 24,
          index_count: 1,
          stock_count: 1,
          market_open: true,
          signals: [
            makeRow({
              id: 'idx-1',
              session_date: '2027-01-01',
              display_contract: 'BANKNIFTY 51200 CE',
              symbol: 'BANKNIFTY27JAN51200CE',
              underlying: 'BANKNIFTY',
              asset_class: 'index',
              lot_size: 30,
              entry_price: 400.0,
              current_price: 455.0,
              points_diff: 55.0,
              stop_loss: 320.0,
              target: 560.0,
              exit_price: null,
              exit_time: null,
              status: 'ACTIVE',
              historical: false,
              order_eligible: true,
            }),
            makeRow({
              id: 'stk-1',
              session_date: '2027-01-01',
              display_contract: 'RELIANCE 1280 PE',
              symbol: 'RELIANCE27JAN1280PE',
              underlying: 'RELIANCE',
              asset_class: 'stock',
              side: 'PE',
              lot_size: 500,
              entry_price: 25.0,
              current_price: 30.0,
              points_diff: 5.0,
              stop_loss: 20.0,
              target: 35.0,
              exit_price: null,
              exit_time: null,
              status: 'ACTIVE',
              historical: false,
              order_eligible: true,
            }),
          ],
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderBoard();
    expect(await screen.findByText('BANKNIFTY 51200 CE')).toBeTruthy();
    expect(screen.getByText('RELIANCE 1280 PE')).toBeTruthy();
    expect(screen.getByText('Scanning 6/24 underlyings…')).toBeTruthy();

    // Instant client-side scope filtering
    fireEvent.click(screen.getByRole('button', { name: 'Indices' }));
    expect(screen.getByText('BANKNIFTY 51200 CE')).toBeTruthy();
    expect(screen.queryByText('RELIANCE 1280 PE')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Stocks' }));
    expect(screen.getByText('RELIANCE 1280 PE')).toBeTruthy();
    expect(screen.queryByText('BANKNIFTY 51200 CE')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Buy RELIANCE 1280 PE' }));
    const state = useOrderWindowStore.getState();
    expect(state.isOpen).toBe(true);
    expect(state.options).toMatchObject({
      symbol: 'RELIANCE27JAN1280PE',
      exchange: 'NFO',
      initialSide: 'BUY',
      initialQty: 500,
      lotSize: 500,
      lastPrice: 30.0,
      tag: 'NIFTY_REGIME',
      fromSignal: true,
      planStop: 20.0,
      initialSlPct: -20.0,
      initialTgtPct: 40.0,
    });
  });

  it('shows C/F origin pill on carried-forward rows, opens original signal modal, jumps to origin, and avoids double-counting stats', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      if (url.startsWith('/api/v1/nifty-regime/signals')) {
        return Promise.resolve({
          ...MULTI_DAY_FEED,
          source: 'live_kite',
          scan_state: 'ready',
          scanned_count: 18,
          universe_count: 18,
          index_count: 0,
          stock_count: 2,
          carried_count: 1,
          signals: [
            makeRow({
              id: 'infy-d0-cf-2026-12-31',
              session_date: '2026-12-31',
              signal_time: '09:15 IST',
              display_contract: 'INFY 1880 PE',
              symbol: 'INFY27JAN1880PE',
              underlying: 'INFY',
              asset_class: 'stock',
              side: 'PE',
              lot_size: 400,
              entry_price: 32.4,
              current_price: 40.0,
              points_diff: 7.6,
              pnl_per_lot_inr: 3040,
              stop_loss: 25.92,
              target: 45.36,
              exit_price: null,
              exit_time: null,
              status: 'CARRIED',
              carried_forward: true,
              days_held: 2,
              origin_id: 'infy-d0',
              origin_date: '2026-12-30',
              origin_time: '10:15 IST',
              origin_entry_price: 32.4,
              origin_price_eod: 36.0,
              origin_status: 'EOD_EXIT',
              origin_spot: 1882,
              origin_reason: 'Closed < OR low (1884) with EMA9<EMA21',
              carried_to_date: null,
              carried_to_id: null,
            }),
            makeRow({
              id: 'infy-d0',
              session_date: '2026-12-30',
              signal_time: '10:15 IST',
              display_contract: 'INFY 1880 PE',
              symbol: 'INFY27JAN1880PE',
              underlying: 'INFY',
              asset_class: 'stock',
              side: 'PE',
              lot_size: 400,
              entry_price: 32.4,
              current_price: 36.0,
              points_diff: 3.6,
              pnl_per_lot_inr: 1440,
              stop_loss: 25.92,
              target: 45.36,
              exit_price: 36.0,
              exit_time: '15:15 IST',
              status: 'EOD_EXIT',
              carried_to_date: '2026-12-31',
              carried_to_id: 'infy-d0-cf-2026-12-31',
            }),
          ],
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderBoard();
    expect(await screen.findByText('FROM 30 DEC')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /30 Dec 2026/i }));
    expect(screen.getByText('TO 31 DEC')).toBeTruthy();
    // Footer stats count trade ONCE using latest carried-forward value (+7.60, not +11.20).
    expect(screen.getByText(/1W 0L · \+7\.60 pts · 1 C\/F/)).toBeTruthy();
    // Forward cue visible on Day 0 row too.
    expect(screen.getByRole('button', { name: 'Jump to carried-forward signal on 31 Dec' })).toBeTruthy();

    // Open original signal modal from carried-forward row pill.
    fireEvent.click(screen.getByRole('button', { name: 'View original signal from 30 Dec' }));
    const modal = screen.getByRole('dialog', { name: 'Original signal from 30 Dec' });
    expect(within(modal).getByText('30 Dec 2026')).toBeTruthy();
    expect(within(modal).getByText('10:15 IST')).toBeTruthy();
    expect(within(modal).getByText('32.40')).toBeTruthy();
    expect(within(modal).getByText('36.00 (+3.60)')).toBeTruthy();
    expect(within(modal).getByText('Closed < OR low (1884) with EMA9<EMA21')).toBeTruthy();

    // Jump straight to original signal row & open its drawer.
    fireEvent.click(within(modal).getByRole('button', { name: 'Jump to 30 Dec' }));
    expect(screen.queryByRole('dialog', { name: 'Original signal from 30 Dec' })).toBeNull();
    expect(document.getElementById('nr-sig-infy-d0')?.className).toContain('nr-row--highlight');
  });

  it('shows clear actionable status cards for disconnected, scanning, error, and empty live states without August rows', async () => {
    const emptyBase = {
      ...MULTI_DAY_FEED,
      source: 'disconnected',
      scan_state: 'disconnected',
      source_note: 'Connect Kite to load live option signals.',
      total_signals: 0,
      closed_count: 0,
      wins: 0,
      losses: 0,
      net_points: 0,
      sessions: [],
      signals: [],
    };
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: false, account_id: null, message: 'Not connected' });
      }
      return Promise.resolve(emptyBase);
    });

    const { rerender } = render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <NiftyRegimeBoard />
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Kite not connected')).toBeTruthy();
    expect(screen.getByText('Connect Kite to load live option signals.')).toBeTruthy();
    expect(screen.queryByText(/Aug 2026/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy();
    cleanup();

    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      return Promise.resolve({
        ...emptyBase,
        source: 'error',
        scan_state: 'error',
        source_note: 'Kite session expired — sign in again and tap Retry.',
      });
    });
    renderBoard();
    expect(await screen.findByText('Could not scan Kite')).toBeTruthy();
    expect(screen.getByText('Kite session expired — sign in again and tap Retry.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Retry scan' })).toBeTruthy();
    cleanup();

    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      return Promise.resolve({
        ...emptyBase,
        source: 'ready',
        scan_state: 'ready',
        scanned_count: 18,
        universe_count: 18,
        source_note: 'Scanned 18 indices & F&O stocks (last 14 days). Market is closed — next scan at 09:45 IST.',
      });
    });
    void rerender;
    renderBoard();
    expect(await screen.findByText('No live signals yet')).toBeTruthy();
    expect(screen.getByText(/Scanned 18 indices & F&O stocks/)).toBeTruthy();
    expect(screen.queryByText(/Aug 2026/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Scan again' })).toBeTruthy();
  });

  it('overlays exact live Kite LTP onto unhit EOD_EXIT rows without overwriting STOP_HIT exits', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      if (url.startsWith('/api/v1/kite/ltp?')) {
        return Promise.resolve({
          'NFO:ADANIPORTS27JAN1820PE': { last_price: 37.35, instrument_token: 12345 },
          'NFO:NIFTY2710525050PE': { last_price: 55.0, instrument_token: 54321 },
        });
      }
      return Promise.resolve({
        ...MULTI_DAY_FEED,
        source: 'live_kite',
        scan_state: 'ready',
        signals: [
          makeRow({
            id: 'adani-eod',
            session_date: '2027-01-01',
            symbol: 'ADANIPORTS27JAN1820PE',
            exchange: 'NFO',
            display_contract: 'ADANIPORTS 1820 PE',
            underlying: 'ADANIPORTS',
            asset_class: 'stock',
            side: 'PE',
            entry_price: 35.0,
            current_price: 36.8,
            points_diff: 1.8,
            status: 'EOD_EXIT',
            carry_eligible: false,
            carry_reason: 'Intraday exit @ 15:15 — DTE 2 < 4, EOD +5.1% < +10%',
            trailing_stop: 35.35,
            stop_stage: 'BREAKEVEN_LOCK',
            risk_per_lot_inr: 3500,
            suggested_lots: 1,
            entry_dte: 5,
            rvol: 1.8,
            spread_checked: true,
            spread_pct: 0.6,
            vix_checked: true,
            vix: 13.4,
          }),
          makeRow({
            id: 'nifty-stop',
            session_date: '2027-01-01',
            symbol: 'NIFTY2710525050PE',
            exchange: 'NFO',
            display_contract: 'NIFTY 25050 PE',
            side: 'PE',
            entry_price: 120.0,
            current_price: 96.0,
            exit_price: 96.0,
            points_diff: -24.0,
            status: 'STOP_HIT',
          }),
        ],
        analytics: {
          win_rate_pct: 50,
          profit_factor: 1.85,
          avg_r: 0.45,
        },
        regime_context: {
          vix_checked: true,
          vix: 13.4,
          regime_label: 'Low Vol Trend',
        },
      });
    });
    renderBoard();
    expect(await screen.findByText('37.35 (+2.35)')).toBeTruthy();
    expect(screen.queryByText('36.80 (+1.80)')).toBeNull();
    // Both open EOD_EXIT and closed STOP_HIT rows show LTP consistently on Line 1.
    expect(screen.getAllByText('LTP').length).toBe(2);
    expect(screen.getByText('55.00 (−65.00)')).toBeTruthy();
    // Footer shows compact analytics + live VIX badge.
    expect(screen.getByText(/PF 1\.85/)).toBeTruthy();
    expect(screen.getByText(/VIX 13\.4/)).toBeTruthy();
    // Closed STOP_HIT row puts the exit price right beside STOPPED on Line 2 and drops redundant Live / hit SL from Line 3.
    expect(screen.getByText('STOPPED 96.00')).toBeTruthy();
    expect(screen.queryByText('SL 96.00')).toBeNull();
    expect(screen.queryByText('Live 55.00')).toBeNull();
    // Expanding the closed row still keeps realised Exit Price and Live LTP clearly separated.
    screen.getByRole('button', { name: 'NIFTY 25050 PE details' }).click();
    expect(await screen.findByText('Exit Price')).toBeTruthy();
    expect(screen.getByText('96.00 (−24.00)')).toBeTruthy();
    expect(screen.getByText('Live LTP')).toBeTruthy();
    expect(screen.getByText('55.00')).toBeTruthy();
    // Expanding an intraday-only EOD_EXIT row displays Overnight Policy, Stop Mode, Risk/Size, and Entry Gates.
    screen.getByRole('button', { name: 'ADANIPORTS 1820 PE details' }).click();
    expect(await screen.findByText('Overnight Policy')).toBeTruthy();
    expect(screen.getByText('Intraday exit @ 15:15')).toBeTruthy();
    expect(screen.getByText(/DTE 2 < 4, EOD \+5\.1% < \+10%/)).toBeTruthy();
    expect(screen.getByText('BE Lock 35.35')).toBeTruthy();
    expect(screen.getByText(/3,500\/lot · 1 lot/)).toBeTruthy();
    expect(screen.getByText(/5 DTE · RVOL 1\.8× · Spread 0\.6% · VIX 13\.4/)).toBeTruthy();
  });
});
