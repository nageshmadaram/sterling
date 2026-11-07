import {describe,expect,it} from 'vitest';
import {compareFutureQuotes,isFreshFutureQuote,isVisibleFlowComparison,parseFutureQuote,type FuturesObservation} from './futuresFlow';

describe('Sterling futures flow evidence gates',()=>{
  const prev: FuturesObservation={contract:'NFO:ABCNOV',price:100,oi:1000,asOf:Date.parse('2026-11-06T09:30:00+05:30')};
  it('parses provider-local timestamp as IST, not viewer timezone',()=>{
    const got=parseFutureQuote('NFO:ABCNOV',{last_price:101,oi:1040,timestamp:'2026-11-06 09:31:00'});
    expect(got?.asOf).toBe(Date.parse('2026-11-06T09:31:00+05:30'));
  });
  it('rejects missing and nonfinite prices and open interest or broker timestamps',()=>{
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:102,oi:1010})).toBeNull();
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:0,oi:1010,timestamp:'2026-11-06T09:31:00+05:30'})).toBeNull();
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:102,oi:-1,timestamp:'2026-11-06T09:31:00+05:30'})).toBeNull();
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:102,oi:1.5,timestamp:'2026-11-06T09:31:00+05:30'})).toBeNull();
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:102,oi:null,timestamp:'2026-11-06T09:31:00+05:30'})).toBeNull();
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:102,oi:10,timestamp:'2026-11-06T09:31:00'})).toBeNull();
    expect(parseFutureQuote('NFO:ABCNOV',{last_price:102,oi:10,last_trade_time:'2026-11-06 09:31:00'})).toBeNull();
  });
  it('rejects unchanged time, backwards time and cross-expiry comparison',()=>{
    expect(compareFutureQuotes(prev,{...prev,price:101,oi:1040})).toBeNull();
    expect(compareFutureQuotes(prev,{...prev,asOf:prev.asOf-1000,price:101,oi:1040})).toBeNull();
    expect(compareFutureQuotes(prev,{...prev,contract:'NFO:ABCDEC',asOf:prev.asOf+1000,price:101,oi:1040})).toBeNull();
    expect(compareFutureQuotes(prev,{...prev,asOf:Date.parse('2026-11-09T09:31:00+05:30'),price:101,oi:1040})).toBeNull();
    expect(compareFutureQuotes(prev,{...prev,asOf:prev.asOf+7*60*60*1000,price:101,oi:1040})).toBeNull();
  });
  it.each([
    [101,1100,'long build-up'],
    [99,1100,'short build-up'],
    [101,900,'short covering'],
    [99,900,'long unwinding'],
    [100,1100,'indeterminate'],
    [101,1000,'indeterminate'],
  ] as const)('classifies price %s OI %s only from real comparable timestamps', (price,oi,state)=>{
    const got=compareFutureQuotes(prev,{...prev,price,oi,asOf:prev.asOf+60_000});
    expect(got?.state).toBe(state);
    expect(got?.oiChange).toBe(oi-1000);
  });
  it('treats broker observations older than the freshness window as stale',()=>{
    expect(isFreshFutureQuote(prev,prev.asOf+60_000)).toBe(true);
    expect(isFreshFutureQuote(prev,prev.asOf+5*60_000+1)).toBe(false);
    expect(isFreshFutureQuote(prev,prev.asOf-60_000)).toBe(false);
    expect(isFreshFutureQuote(prev,prev.asOf-15_000)).toBe(true);
  });
  it('hides old quadrant claims after fresh source time expires or identity changes',()=>{
    const latest={...prev,asOf:prev.asOf+60_000,price:101,oi:1100};
    const comparison=compareFutureQuotes(prev,latest);
    expect(comparison).not.toBeNull();
    expect(isVisibleFlowComparison(comparison!,latest,latest.asOf+120_000)).toBe(true);
    expect(isVisibleFlowComparison(comparison!,latest,latest.asOf+5*60_000+1)).toBe(false);
    expect(isVisibleFlowComparison(comparison!,{...latest,asOf:latest.asOf+60_000},latest.asOf+120_000)).toBe(false);
    expect(isVisibleFlowComparison(comparison!,undefined,latest.asOf+120_000)).toBe(false);
    expect(isVisibleFlowComparison(undefined,latest,latest.asOf+120_000)).toBe(false);
  });
  it('returns null when previous OI is zero, not infinity',()=>{
    const got=compareFutureQuotes({...prev,oi:0},{...prev,oi:1000,asOf:prev.asOf+60_000});
    expect(got?.oiPct).toBeNull();
  });
});
