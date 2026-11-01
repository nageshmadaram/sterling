import { beforeEach, describe, expect, it } from 'vitest';
import { dedupePins, pinKey, useTickerPins } from '../useTickerPins';

// QA L1: NIFTY 50 and SENSEX were pinned twice under different symbol spellings.
describe('ticker pin dedupe', () => {
  beforeEach(() => useTickerPins.setState({ pins: ['NSE:NIFTY 50', 'BSE:SENSEX'] }));

  it('treats an index pinned under NSE:, BSE: or INDICES: as one instrument', () => {
    expect(pinKey('NSE:NIFTY 50')).toBe(pinKey('INDICES:NIFTY 50'));
    expect(pinKey('BSE:SENSEX')).toBe(pinKey('INDICES:SENSEX'));
    expect(pinKey('nse:nifty  50')).toBe(pinKey('NSE:NIFTY 50'));
    expect(pinKey('NFO:NIFTY26NOV25000CE')).not.toBe(pinKey('BFO:NIFTY26NOV25000CE'));
  });

  it('dedupes on read, keeping the first of each', () => {
    expect(dedupePins(['NSE:NIFTY 50', 'BSE:SENSEX', 'INDICES:NIFTY 50', 'INDICES:SENSEX']))
      .toEqual(['NSE:NIFTY 50', 'BSE:SENSEX']);
  });

  it('dedupes on write: pinning an alias is a no-op and toggling it unpins', () => {
    useTickerPins.getState().pin('INDICES:NIFTY 50');
    expect(useTickerPins.getState().pins).toEqual(['NSE:NIFTY 50', 'BSE:SENSEX']);
    expect(useTickerPins.getState().isPinned('INDICES:SENSEX')).toBe(true);
    useTickerPins.getState().toggle('INDICES:SENSEX');
    expect(useTickerPins.getState().pins).toEqual(['NSE:NIFTY 50']);
  });
});
