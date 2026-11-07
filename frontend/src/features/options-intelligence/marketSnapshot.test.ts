import {describe,expect,it} from 'vitest';
import {marketBreadth,observedExchangeBreadth,parseMarketQuote,retryableFutureKeys} from './marketSnapshot';
import type {FutureUnderlying} from './model';

const NOW=Date.parse('2026-11-08T10:00:00+05:30');
const row:FutureUnderlying={key:'NFO:TEST',underlying:'TEST',exchange:'NFO',expiry:'2026-11-26',contract:'TESTNOV'};
const q=(last_price:number,close:number,stamp='2026-11-08 09:59:00')=>({
  last_price,oi:2000,timestamp:stamp,ohlc:{close},
});

describe('original Sterling futures breadth snapshot',()=>{
  it('derives a change only from fresh broker timestamp and explicit close',()=>{
    const got=parseMarketQuote(row,q(110,100),NOW);
    expect(got?.movePct).toBeCloseTo(10);
    expect(got?.key).toBe('NFO:TESTNOV');
    expect(got?.oi).toBe(2000);
    expect(parseMarketQuote(row,{...q(110,100),ohlc:{}},NOW)).toBeNull();
    expect(parseMarketQuote(row,q(110,0),NOW)).toBeNull();
    expect(parseMarketQuote(row,q(110,100,'2026-11-08 09:40:00'),NOW)).toBeNull();
    expect(parseMarketQuote(row,{...q(110,100),oi:null},NOW)).toBeNull();
    expect(parseMarketQuote(row,{...q(110,100),timestamp:null},NOW)).toBeNull();
  });
  it('retries only attempted missing or expired futures quotes',()=>{
    const newer:FutureUnderlying={...row,contract:'TESTDEC',expiry:'2026-12-31'};
    const third:FutureUnderlying={...row,contract:'TESTJAN',expiry:'2027-01-28'};
    const current=parseMarketQuote(row,q(110,100),NOW)!;
    const old=parseMarketQuote(newer,q(101,100),NOW)!;
    expect(retryableFutureKeys([row,newer,third],
      ['NFO:TESTNOV','NFO:TESTDEC'],
      {'NFO:TESTNOV':current,'NFO:TESTDEC':old},NOW)).toEqual([]);
    expect(retryableFutureKeys([row,newer,third],
      ['NFO:TESTNOV','NFO:TESTDEC'],
      {'NFO:TESTNOV':current},NOW)).toEqual(['NFO:TESTDEC']);
    expect(retryableFutureKeys([row,newer,third],
      ['NFO:TESTNOV','NFO:TESTDEC'],
      {'NFO:TESTNOV':current,'NFO:TESTDEC':old},NOW+6*60_000))
      .toEqual(['NFO:TESTNOV','NFO:TESTDEC']);
    expect(retryableFutureKeys([row,newer,third],[],{},NOW)).toEqual([]);
  });
  it('splits observed futures breadth by actual exchange and excludes stale observations',()=>{
    const nfo=parseMarketQuote(row,q(110,100),NOW)!;
    const bfo=parseMarketQuote({...row,exchange:'BFO',contract:'TESTBFO'},q(95,100),NOW)!;
    const parts=observedExchangeBreadth([nfo,bfo],NOW);
    expect(parts.map(x=>x.exchange)).toEqual(['NFO','BFO']);
    expect(parts[0].breadth.up).toBe(1);
    expect(parts[1].breadth.down).toBe(1);
    expect(parts[0].breadth.medianPct).toBeCloseTo(10);
    expect(parts[1].breadth.medianPct).toBeCloseTo(-5);
    expect(observedExchangeBreadth([nfo,bfo],NOW+600_000)).toEqual([]);
    expect(observedExchangeBreadth([nfo],NOW).map(x=>x.exchange)).toEqual(['NFO']);
  });
  it('ranks and aggregates only fresh observed quotes, no unobserved stocks',()=>{
    const a=parseMarketQuote(row,q(110,100),NOW)!;
    const b=parseMarketQuote({...row,underlying:'DOWN',contract:'DOWNNOV'},q(95,100),NOW)!;
    const c=parseMarketQuote({...row,underlying:'FLAT',contract:'FLATNOV'},q(100,100),NOW)!;
    const got=marketBreadth([a,b,c],NOW);
    expect(got.observed).toBe(3);
    expect([got.up,got.down,got.flat]).toEqual([1,1,1]);
    expect(got.medianPct).toBe(0);
    expect(got.leader?.underlying).toBe('TEST');
    expect(got.laggard?.underlying).toBe('DOWN');
    expect(marketBreadth([a,b,c],NOW+600_000).observed).toBe(0);
    expect(marketBreadth([],NOW).medianPct).toBeNull();
  });
});
