import { describe, it, expect, vi, beforeEach,afterEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import React from 'react';

/**
 * OIView renders total OI and (baseline-relative) OI-change by strike.
 * Total OI is a real chain field; ΔOI is current OI minus a day baseline cached
 * in localStorage. These tests lock the stat/diff math for both modes.
 */

let mockData: any = null;
vi.mock('../../../hooks/useKiteOptionChain', () => ({
  useKiteOptionChain: () => ({ data: mockData }),
}));

import { OIView } from '../OIView';
import {useEditionStore} from '../../../studio/editionStore';
afterEach(()=>useEditionStore.getState().clear());

// Mirror of OIView.istDateKey so we can build the exact localStorage key.
function istDateKey(): string {
  try { return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }); }
  catch { return new Date().toISOString().slice(0, 10); }
}

const leg = (oi: number) => ({ oi, ltp: 1, iv: 1, delta: 0, theta: 0, vega: 0, gamma: 0, symbol: 'x' });
const EXP = '2026-07-24';

function chain() {
  return {
    underlying: 'NIFTY', spot: 24000, atm_strike: 24000, strike_step: 50,
    expiries: [{ date: EXP, dte: 6, label: '24 Jul' }],
    chain: {
      [EXP]: [
        { strike: 23950, isAtm: false, call: leg(12), put: leg(20) },
        { strike: 24000, isAtm: true, call: leg(30), put: leg(5) },
      ],
    },
  };
}

describe('OIView', () => {
  beforeEach(() => {
    mockData = chain();
    localStorage.clear();
  });

  it('total mode: sums Call/Put OI and computes PCR', () => {
    render(<OIView symbol="NSE:NIFTY" mode="total" />);
    // Call OI = 12 + 30 = 42.00 ; Put OI = 20 + 5 = 25.00 ; PCR = 25/42 = 0.60
    expect(screen.getByText('42.00')).toBeTruthy();
    expect(screen.getByText('25.00')).toBeTruthy();
    expect(screen.getByText('0.60')).toBeTruthy();
    expect(screen.getByText('24000')).toBeTruthy(); // ATM strike row
  });

  it('exposes the selected expiry and keeps unchanged strike cells mounted on refresh', () => {
    mockData.expiries.push({ date: '2026-07-31', dte: 13, label: '31 Jul' });
    mockData.chain['2026-07-31'] = mockData.chain[EXP];
    const ui = render(<OIView symbol="NSE:NIFTY" mode="total" />);
    const first = screen.getByRole('button', { name: '24 Jul (6d)', pressed: true });
    const next = screen.getByRole('button', { name: '31 Jul (13d)', pressed: false });
    const amount = screen.getByText('12.00');
    fireEvent.click(next);
    expect(first).toHaveAttribute('aria-pressed', 'false');
    expect(next).toHaveAttribute('aria-pressed', 'true');
    mockData = { ...mockData, chain: { ...mockData.chain } };
    ui.rerender(<OIView symbol="NSE:NIFTY" mode="total" />);
    expect(screen.getByText('12.00')).toBe(amount);
  });

  it('change mode: ΔOI = current − day baseline', () => {
    // Baseline: 24000 CE was 12 (now 30 → +18), 23950 CE was 12 (now 12 → 0).
    const key = `kiteOiBaseline:NIFTY:${EXP}:${istDateKey()}`;
    localStorage.setItem(key, JSON.stringify({
      at: 1_700_000_000_000,
      oi: { '23950': { ce: 12, pe: 20 }, '24000': { ce: 12, pe: 5 } },
    }));

    render(<OIView symbol="NSE:NIFTY" mode="change" />);
    // 24000 call built up +18.00; footer Call ΔOI total also +18.00.
    expect(screen.getAllByText('+18.00').length).toBeGreaterThan(0);
  });
});

describe('Studio broker-data presentation',()=>{
 beforeEach(()=>localStorage.clear());
 it('uses an empty state instead of the legacy sample chain',()=>{
  mockData=null;useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio',tone:'light'}}));render(<OIView symbol="NSE:NIFTY" mode="total"/>);expect(screen.getByRole('status')).toHaveTextContent('No records');expect(screen.queryByText('sample',{exact:true})).toBeNull();expect(screen.queryByText('23,949.35')).toBeNull();
 });
 it('retains the source totals when a broker chain is available',()=>{
  mockData=chain();useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio',tone:'light'}}));render(<OIView symbol="NSE:NIFTY" mode="total"/>);expect(screen.getByText('42.00')).toBeVisible();expect(screen.getByText('25.00')).toBeVisible();expect(screen.getByText('0.60')).toBeVisible();
 });
 it('does not present a missing leg as zero open interest',()=>{
  mockData=chain();mockData.chain[EXP][0].put=null;useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio',tone:'light'}}));render(<OIView symbol="NSE:NIFTY" mode="total"/>);expect(screen.getByRole('status')).toHaveTextContent('Some option-chain fields are unavailable.');expect(screen.queryByText('0.00')).toBeNull();expect(localStorage.getItem(`kiteOiBaseline:NIFTY:${EXP}:${istDateKey()}`)).toBeNull();
 });
});
