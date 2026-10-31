import { describe, expect, it } from 'vitest';
import { candlesStaleAsOf } from '../candlesStale';

const bar = { time: 100, open: 1, high: 1, low: 1, close: 1, volume: 0 };
describe('candlesStaleAsOf', () => {
  it('is null for live bars and for no bars', () => {
    expect(candlesStaleAsOf([bar])).toBeNull();
    expect(candlesStaleAsOf(undefined)).toBeNull();
  });
  it('names the newest stored bar when the server fell back', () => {
    expect(candlesStaleAsOf([{ ...bar, stale: true, as_of: 300 }])).toBe(300);
  });
});
