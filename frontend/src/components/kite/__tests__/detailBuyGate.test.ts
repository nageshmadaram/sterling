import { describe, it, expect } from 'vitest';
import { detailLegBuyBlock } from '../detailBuyGate';

// 11:00 IST on 5 Oct 2026.
const NOW = Date.UTC(2026, 9, 5, 5, 30);
const ok = { signalActive: true, entryPremium: 100, initialStop: 80, livePx: 102, signalTimestampMs: NOW - 3_600_000, nowMs: NOW };

// Audit 2026-11-13 UI-ST-04-1: the detail page uses the board's buy rule.
describe('detailLegBuyBlock', () => {
  it('allows a live signal with a stop in force below the price, from today', () => {
    expect(detailLegBuyBlock(ok)).toBeNull();
  });
  it('blocks an ended or unknown-state signal', () => {
    expect(detailLegBuyBlock({ ...ok, signalActive: false })).toMatch(/ended/);
    expect(detailLegBuyBlock({ ...ok, signalActive: undefined })).toMatch(/ended/);
    expect(detailLegBuyBlock({ ...ok, legActive: false })).toMatch(/ended/);
  });
  it('blocks when no stop is in force', () => {
    expect(detailLegBuyBlock({ ...ok, initialStop: null, trailStop: 0 })).toMatch(/No stop is in force/);
  });
  it('blocks when the price is at or below the stop (the tighter of initial and trail)', () => {
    expect(detailLegBuyBlock({ ...ok, trailStop: 105 })).toMatch(/at or below the stop/);
    expect(detailLegBuyBlock({ ...ok, livePx: 80 })).toMatch(/at or below the stop/);
  });
  it('falls back to the plan entry when there is no live price', () => {
    expect(detailLegBuyBlock({ ...ok, livePx: null })).toBeNull();
    expect(detailLegBuyBlock({ ...ok, livePx: null, entryPremium: null })).toMatch(/No price/);
  });
  it('blocks a signal from an earlier IST session', () => {
    expect(detailLegBuyBlock({ ...ok, signalTimestampMs: NOW - 86_400_000 })).toMatch(/earlier session/);
  });
});
