import { describe, it, expect } from 'vitest';
import { gammaEntryReview } from '../gammaEntryReview';
import type { BoardSignal } from '../boardTypes';

const sig = {
  id: 'g1',
  instrument: { symbol: 'RELIANCE26OCT3000CE' },
  levels: { ltp: 41, entry: 41.2, stop: 33, trail: null, target: null, exit: null },
  sizing: { lots: 2, quantity: 500, atRiskInr: 4100, deployedInr: 20600 },
} as unknown as BoardSignal;

// Audit 2026-11-13 UI-ST-08-1: Gamma B shows a review that names the money.
describe('gammaEntryReview', () => {
  it('LIVE: names the contract, size, outlay, money at risk and real money', () => {
    const r = gammaEntryReview(sig, false);
    expect(r.title).toBe('Review Gamma Unwind REAL entry');
    expect(r.danger).toBe(true);
    expect(r.confirmLabel).toBe('Place real order');
    expect(r.body).toContain('RELIANCE26OCT3000CE · 2 lot(s) · 500 qty near ₹41.2');
    expect(r.body).toContain('Premium outlay ≈ ₹20,600');
    expect(r.body).toContain('≈ ₹4,100 at risk');
    expect(r.body).toContain('REAL order on your Zerodha account');
  });
  it('PRACTICE: says virtual account and no real order', () => {
    const r = gammaEntryReview(sig, true);
    expect(r.title).toBe('Review Gamma Unwind practice entry');
    expect(r.danger).toBeFalsy();
    expect(r.body).toContain('No real order is sent');
    expect(r.body).not.toContain('Zerodha');
  });
  it('says so when no stop is shown', () => {
    const r = gammaEntryReview({ ...sig, levels: { ...sig.levels, stop: null } } as BoardSignal, false);
    expect(r.body).toContain('No stop is shown');
  });
});
