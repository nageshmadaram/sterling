import { expect, it } from 'vitest';
import { maxPainStrike } from '../maxPainStrike';

const row = (strike: number, call: number, put: number) => ({ strike, ce: { oi: call }, pe: { oi: put } });
function reference(rows: ReturnType<typeof row>[]) {
  let best = Infinity, result = '–';
  for (const candidate of rows) {
    let loss = 0;
    for (const strike of rows) {
      loss += strike.ce.oi * Math.max(0, candidate.strike - strike.strike);
      loss += strike.pe.oi * Math.max(0, strike.strike - candidate.strike);
    }
    if (loss < best) { best = loss; result = String(candidate.strike); }
  }
  return result;
}

it('agrees with direct payouts for every three-strike binary book in every ordering', () => {
  const orders = [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];
  for (let mask = 0; mask < 64; mask++) {
    for (const order of orders) {
      const rows = order.map(i => row(100 + i * 5, (mask >> (2*i)) & 1, (mask >> (2*i+1)) & 1));
      expect(maxPainStrike(rows)).toBe(reference(rows));
    }
  }
});

it('preserves empty, duplicate, fractional, oversized and nonfinite input results', () => {
  for (const rows of [[], [row(20,0,0),row(10,0,0)], [row(5,2,1),row(5,0,3),row(4,1,2)],
    [row(5.5,0.1,0.2),row(6,0.3,0.1)], [row(1,Number.MAX_SAFE_INTEGER,0),row(8,0,1)],
    [row(2,NaN,0)], [row(2,-1,1),row(5,1,2)]]) {
    expect(maxPainStrike(rows)).toBe(reference(rows));
  }
});
