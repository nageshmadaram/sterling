import { describe, expect, it } from 'vitest';
import { classifyPriceOiRegime, computeOptionCostBreakeven } from '../signalPrimer';

describe('signalPrimer (2026 Option-Chain Primer helpers)', () => {
  it('matches the worked 2026 Nifty statutory cost & breakeven example exactly', () => {
    const res = computeOptionCostBreakeven({
      exchange: 'NFO',
      entryPrice: 100,
      exitPrice: 105,
      quantity: 65,
      delta: 0.5,
    });
    expect(res).not.toBeNull();
    expect(res!.roundTripCost).toBe(63.23);
    expect(res!.breakevenPremiumPts).toBe(0.97);
    expect(res!.breakevenSpotPts).toBe(1.95);
  });

  it('uses BFO exchange transaction rate separately from NFO', () => {
    const nfo = computeOptionCostBreakeven({ exchange: 'NFO', entryPrice: 200, quantity: 65 });
    const bfo = computeOptionCostBreakeven({ exchange: 'BFO', entryPrice: 200, quantity: 65 });
    expect(nfo!.roundTripCost).toBeGreaterThan(bfo!.roundTripCost);
  });

  it('returns null for missing or non-positive inputs', () => {
    expect(computeOptionCostBreakeven({ entryPrice: 0, quantity: 65 })).toBeNull();
    expect(computeOptionCostBreakeven({ entryPrice: 100, quantity: 0 })).toBeNull();
  });

  it('classifies all four Price-OI quadrants and returns null on flat moves', () => {
    expect(classifyPriceOiRegime(5, 100)?.label).toBe('Long build-up');
    expect(classifyPriceOiRegime(-34, 950000)?.label).toBe('Short build-up');
    expect(classifyPriceOiRegime(12, -200)?.label).toBe('Short covering');
    expect(classifyPriceOiRegime(-8, -500)?.label).toBe('Long unwinding');
    expect(classifyPriceOiRegime(0, 100)).toBeNull();
    expect(classifyPriceOiRegime(5, 0)).toBeNull();
    expect(classifyPriceOiRegime(null, 100)).toBeNull();
  });
});
