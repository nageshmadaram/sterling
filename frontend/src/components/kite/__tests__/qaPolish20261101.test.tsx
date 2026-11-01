import React from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { marketChartEmptyText, moversEmptyText } from '../KiteDashboard';
import { IndexTile, type DeskRow } from '../pcrWidgets';
import { BacktestModelNotes } from '../../backtest/UnifiedBacktestPane';
import type { UnifiedBacktestResult } from '../../../types/backtest';

afterEach(cleanup);

describe('dashboard empty states (QA L6)', () => {
  it('explains a holiday instead of an unexplained empty list', () => {
    expect(moversEmptyText({ hasSymbols: false, marketOpen: false })).toMatch(/^Market closed\. Movers are drawn from your holdings/);
    expect(moversEmptyText({ hasSymbols: true, marketOpen: false })).toMatch(/Market closed/);
    expect(moversEmptyText({ hasSymbols: false, marketOpen: true })).not.toMatch(/closed/);
    expect(marketChartEmptyText(false)).toMatch(/Market closed/);
  });
});

const row = (extra: Partial<DeskRow> = {}): DeskRow => ({
  id: 'NIFTY', name: 'Nifty', pcr: 1.52, action: 'Wait', why: '', path: '', move: null,
  vol: 'Flat' as any, doi: 'Flat' as any, spot: null, spotChg: null, delta: null, putPct: 0.6,
  expiry: '', expiryLong: '', maxPain: null, hhmm: '10:00', band: 'positive',
  insight: { action: 'Wait', headline: '', reason: '', play: '', bias: 'Neutral', conviction: 10, regime: '' } as any,
  ...extra,
});

describe('PCR tile raw OI (QA M15)', () => {
  it('omits Put/Call OI when the feed reports only the ratio', () => {
    render(<IndexTile row={row()} show={() => true} />);
    expect(screen.queryByText('Put OI')).toBeNull();
    expect(screen.queryByText('Call OI')).toBeNull();
  });
  it('shows raw OI when present', () => {
    render(<IndexTile row={row({ putOi: 1520000, callOi: 1000000 })} show={() => true} />);
    expect(screen.getByText('Put OI')).toBeInTheDocument();
    expect(screen.getByText('15,20,000')).toBeInTheDocument();
  });
});

describe('backtest model notes (QA H13)', () => {
  it('labels option results as modelled premium and shows the lot size used', () => {
    const result = {
      pricing_model: 'modelled_premium', lot_size: 65, lot_size_source: 'dated_table',
      model_notes: ['MODELLED PREMIUM: estimate', 'Entries fill at the next bar\'s open after the signal bar closes (no same-bar fill).'],
    } as unknown as UnifiedBacktestResult;
    render(<BacktestModelNotes result={result} />);
    expect(screen.getByText(/Modelled premium: option P&L is an estimate/)).toBeInTheDocument();
    expect(screen.getByText(/Lot size 65 \(dated table\)/)).toBeInTheDocument();
    expect(screen.getByText(/next bar's open/)).toBeInTheDocument();
  });
});
