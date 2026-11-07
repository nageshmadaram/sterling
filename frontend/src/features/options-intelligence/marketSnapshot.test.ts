import {describe,expect,it} from 'vitest';
import {marketBreadth,parseMarketQuote} from './marketSnapshot';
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
