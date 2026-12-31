import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const mockGet = vi.fn();

vi.mock('../../../../utils/api', () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
  },
}));

import { NiftyRegimeBoard } from '../NiftyRegimeBoard';
import { useOrderWindowStore } from '../../../../store/useOrderWindowStore';

const MOCK_ARCHIVE_FEED = {
  source: 'historical_archive',
  market_open: false,
  as_of: '2026-12-31T22:55:00+05:30',
  total_signals: 4,
  active_count: 0,
  closed_count: 3,
  wins: 2,
  losses: 1,
  net_points: 63.88,
  sessions: [
    { date: '2026-12-30', count: 1, label: '2026-12-30' },
    { date: '2026-08-27', count: 1, label: '2026-08-27' },
    { date: '2026-08-25', count: 1, label: '2026-08-25' },
    { date: '2026-08-24', count: 1, label: '2026-08-24' },
  ],
  signals: [
    {
      id: 'pdf-2026-12-30-25100PE',
      session_date: '2026-12-30',
      signal_time: '15:30 IST (Watch)',
      symbol: 'NIFTY2710525100PE',
      display_contract: 'NIFTY 25100 PE',
      underlying: 'NIFTY 50',
      strike: 25100,
      side: 'PE',
      action: 'BUY',
      expiry: '2027-01-05',
      lot_size: 65,
      entry_price: 164.0,
      current_price: 164.0,
      points_diff: 0.0,
      points_pct: 0.0,
      pnl_per_lot_inr: 0.0,
      stop_loss: 131.2,
      target: 229.6,
      exit_price: null,
      exit_time: null,
      status: 'BASELINE_REF',
      spot_at_entry: 24905.0,
      spot_current: 25078.65,
      feasibility_score: 81,
      setup_name: 'Gamma Flip Break',
      pdf_concepts: ['01/20', '11/20', '12/20', '17/20'],
      reason: 'Trigger if spot breaks < 24905 flip (-Γ flow) · PCR 0.53',
      data_source: 'pdf_baseline_2026_12_30',
      historical: true,
      order_eligible: false,
    },
    {
      id: 'archive-2026-08-27-1045-24150PE',
      session_date: '2026-08-27',
      signal_time: '10:45 IST',
      symbol: 'NIFTY26090124150PE',
      display_contract: 'NIFTY 24150 PE',
      underlying: 'NIFTY 50',
      strike: 24150,
      side: 'PE',
      action: 'BUY',
      expiry: '2026-09-01',
      lot_size: 65,
      entry_price: 76.5,
      current_price: 61.2,
      points_diff: -15.3,
      points_pct: -20.0,
      pnl_per_lot_inr: -994.5,
      stop_loss: 61.2,
      target: 107.1,
      exit_price: 61.2,
      exit_time: '11:30 IST',
      status: 'STOP_HIT',
      spot_at_entry: 24140.0,
      spot_current: 24190.0,
      feasibility_score: 72,
      setup_name: 'OR Breakdown Long',
      pdf_concepts: ['01/20', '04/20', '15/20', '20/20'],
      reason: 'Closed < OR low (24160) with EMA9<EMA21 · Defined 2:1 R:R',
      data_source: 'archive_raw_json',
      historical: true,
      order_eligible: false,
    },
    {
      id: 'archive-2026-08-25-1430-24200CE',
      session_date: '2026-08-25',
      signal_time: '14:30 IST',
      symbol: 'NIFTY26090124200CE',
      display_contract: 'NIFTY 24200 CE',
      underlying: 'NIFTY 50',
      strike: 24200,
      side: 'CE',
      action: 'BUY',
      expiry: '2026-09-01',
      lot_size: 65,
      entry_price: 190.3,
      current_price: 231.2,
      points_diff: 40.9,
      points_pct: 21.49,
      pnl_per_lot_inr: 2658.5,
      stop_loss: 152.24,
      target: 266.42,
      exit_price: 231.2,
      exit_time: '15:15 IST',
      status: 'EOD_EXIT',
      spot_at_entry: 24220.0,
      spot_current: 24260.0,
      feasibility_score: 78,
      setup_name: 'OR Breakout Long',
      pdf_concepts: ['01/20', '10/20', '11/20'],
      reason: 'Closed > OR high (24210) with EMA9>EMA21 · Defined 2:1 R:R',
      data_source: 'archive_raw_json',
      historical: true,
      order_eligible: false,
    },
    {
      id: 'archive-2026-08-24-0945-24250PE',
      session_date: '2026-08-24',
      signal_time: '09:45 IST',
      symbol: 'NIFTY26090124250PE',
      display_contract: 'NIFTY 24250 PE',
      underlying: 'NIFTY 50',
      strike: 24250,
      side: 'PE',
      action: 'BUY',
      expiry: '2026-09-01',
      lot_size: 65,
      entry_price: 95.7,
      current_price: 133.98,
      points_diff: 38.28,
      points_pct: 40.0,
      pnl_per_lot_inr: 2488.2,
      stop_loss: 76.56,
      target: 133.98,
      exit_price: 133.98,
      exit_time: '11:00 IST',
      status: 'TARGET_HIT',
      spot_at_entry: 24240.0,
      spot_current: 24180.0,
      feasibility_score: 84,
      setup_name: 'OR Breakdown Long',
      pdf_concepts: ['01/20', '11/20', '12/20'],
      reason: 'Closed < OR low (24255) with EMA9<EMA21 · Defined 2:1 R:R',
      data_source: 'archive_raw_json',
      historical: true,
      order_eligible: false,
    },
  ],
  rules_summary: {
    style: 'Long-option defined-risk (BUY CE / BUY PE) — 2:1 Reward:Risk',
    stop_loss_pct: 20,
    target_pct: 40,
    entry_window: '09:45–14:30 IST',
    eod_exit: '15:15 IST',
    pdf_filters: 'Opening Range breakout + EMA9/EMA21 + range expansion + 20% SL / 40% Target',
  },
  read_only: true,
  auto_execution: false,
  disclaimer: 'Manual review only — clicking Buy opens Sterling\'s order ticket for confirmation. Never places automatic orders.',
};

const MOCK_LIVE_FEED = {
  ...MOCK_ARCHIVE_FEED,
  source: 'live_kite',
  market_open: true,
  as_of: '2027-01-01T10:15:00+05:30',
  total_signals: 1,
  active_count: 1,
  closed_count: 0,
  wins: 0,
  losses: 0,
  net_points: 0,
  sessions: [{ date: '2027-01-01', count: 1, label: '2027-01-01' }],
  signals: [
    {
      ...MOCK_ARCHIVE_FEED.signals[2],
      id: 'kite-2027-01-01-1000-NIFTY2710525100CE',
      session_date: '2027-01-01',
      signal_time: '10:00 IST',
      symbol: 'NIFTY2710525100CE',
      display_contract: 'NIFTY 25100 CE',
      strike: 25100,
      expiry: '2027-01-05',
      entry_price: 150.0,
      current_price: 172.5,
      points_diff: 22.5,
      points_pct: 15.0,
      pnl_per_lot_inr: 1462.5,
      stop_loss: 120.0,
      target: 210.0,
      exit_price: null,
      exit_time: null,
      status: 'ACTIVE',
      data_source: 'live_kite',
      historical: false,
      order_eligible: true,
    },
  ],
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
      return Promise.resolve(MOCK_ARCHIVE_FEED);
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
});

afterEach(cleanup);

describe('NiftyRegimeBoard (date-grouped Nifty Signals)', () => {
  it('groups signals by date in All mode with trigger times, bracketed deltas, and disabled historical Buy', async () => {
    renderBoard();

    expect(await screen.findByText('NIFTY 24200 CE')).toBeTruthy();
    expect(screen.getByText('Nifty Signals')).toBeTruthy();
    expect(screen.getByText('ARCHIVE REPLAY')).toBeTruthy();
    expect(screen.getByText('Market Closed')).toBeTruthy();

    // No multi-tab clutter and no Today button when today is not in sessions
    expect(screen.queryAllByRole('tab')).toHaveLength(0);
    expect(screen.queryByRole('button', { name: 'Today' })).toBeNull();

    // All mode groups signals under distinct date headings
    expect(screen.getByRole('button', { name: '30 Dec 2026' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '27 Aug 2026' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '25 Aug 2026' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '24 Aug 2026' })).toBeTruthy();

    // Trigger timestamps shown clearly inside each group
    expect(screen.getByText('Triggered 14:30 IST')).toBeTruthy();
    expect(screen.getByText('Triggered 09:45 IST')).toBeTruthy();

    // Bracketed signed deltas directly next to current price
    expect(screen.getByText('(+40.90)')).toBeTruthy();
    expect(screen.getByText('(+38.28)')).toBeTruthy();
    expect(screen.getByText('(−15.30)')).toBeTruthy();
    expect(screen.getByText('(0.00)')).toBeTruthy();

    // Every historical / baseline watch row has Buy disabled
    const buyButtons = screen.getAllByRole('button', { name: /Buy/i }) as HTMLButtonElement[];
    expect(buyButtons).toHaveLength(4);
    for (const btn of buyButtons) {
      expect(btn.disabled).toBe(true);
    }

    expect(screen.getByText('Signal rules (PDF logic)')).toBeTruthy();
  });

  it('steps backward and forward between dates and returns to All', async () => {
    renderBoard();
    await screen.findByText('NIFTY 24200 CE');

    const prevBtn = screen.getByRole('button', { name: 'Previous date' }) as HTMLButtonElement;
    const nextBtn = screen.getByRole('button', { name: 'Next date' }) as HTMLButtonElement;
    expect(nextBtn.disabled).toBe(true);

    // Step from All -> newest date (2026-12-30)
    fireEvent.click(prevBtn);
    await waitFor(() =>
      expect(mockGet).toHaveBeenCalledWith(
        '/api/v1/nifty-regime/signals?session_date=2026-12-30',
        expect.any(Object),
      ),
    );
    expect(nextBtn.disabled).toBe(true);

    // Step older -> 2026-08-27
    fireEvent.click(prevBtn);
    await waitFor(() =>
      expect(mockGet).toHaveBeenCalledWith(
        '/api/v1/nifty-regime/signals?session_date=2026-08-27',
        expect.any(Object),
      ),
    );
    expect(nextBtn.disabled).toBe(false);

    // Step forward -> 2026-12-30 (served immediately from cache)
    const stepper = screen.getByRole('group', { name: 'Navigate dates' });
    fireEvent.click(nextBtn);
    expect(await within(stepper).findByText('30 Dec 2026')).toBeTruthy();
    expect(nextBtn.disabled).toBe(true);

    // Return to All (served immediately from cache, date group buttons return)
    const allBtn = screen.getByRole('button', { name: 'All' });
    fireEvent.click(allBtn);
    expect(allBtn.getAttribute('aria-pressed')).toBe('true');
    expect(await within(stepper).findByText('All dates (4)')).toBeTruthy();
    expect(screen.getByRole('button', { name: '24 Aug 2026' })).toBeTruthy();
  });

  it('shows Today shortcut/label and opens Sterling manual order ticket for eligible live ACTIVE row', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      if (url.startsWith('/api/v1/nifty-regime/signals')) {
        return Promise.resolve(MOCK_LIVE_FEED);
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderBoard();
    expect(await screen.findByText('LIVE KITE')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Today' })).toBeTruthy();
    expect(screen.getByText('Today · 1 Jan 2027')).toBeTruthy();
    expect(screen.getByText('(+22.50)')).toBeTruthy();

    // Selecting Today shows "Today" in the stepper label
    fireEvent.click(screen.getByRole('button', { name: 'Today' }));
    await waitFor(() =>
      expect(mockGet).toHaveBeenCalledWith(
        '/api/v1/nifty-regime/signals?session_date=2027-01-01&account_id=acct-live-1',
        expect.any(Object),
      ),
    );

    const buyBtn = (await screen.findByRole('button', { name: 'Buy NIFTY 25100 CE' })) as HTMLButtonElement;
    expect(buyBtn.disabled).toBe(false);
    fireEvent.click(buyBtn);

    const state = useOrderWindowStore.getState();
    expect(state.isOpen).toBe(true);
    expect(state.options).toMatchObject({
      symbol: 'NIFTY2710525100CE',
      exchange: 'NFO',
      initialSide: 'BUY',
      initialQty: 65,
      lotSize: 65,
      lastPrice: 172.5,
      tag: 'NIFTY_REGIME',
      fromSignal: true,
      planStop: 120.0,
      initialSlPct: -20.0,
      initialTgtPct: 40.0,
    });
  });
});
