import {deferredOiShare} from './chainAnalytics';
import {describe,expect,it} from 'vitest';
import {exposures,gammaProfile,maxPainCurve,indexPremiumQuotes,comboPrice,optionChanges,volumeActivity,type ChainSnapshot,type ExposureAssumptions} from './chainAnalytics';
import {valueEuropeanOption} from '../independent-research/europeanOptionModel';
const at=Date.parse('2026-11-17T10:00:00+05:30');
const row=(strike=100)=>({strike,call_oi:100,put_oi:200,call_iv:20,put_iv:20,call_price:5,put_price:6,call_symbol:'CALL'+strike,put_symbol:'PUT'+strike,call_volume:1000,put_volume:1000,call_asof_ms:at,put_asof_ms:at,call_units:50,put_units:50});
const snap=(offset=0):ChainSnapshot=>({id:'record',kind:'chain',underlying:'NIFTY',exchange:'NFO',asof_ms:at+offset,spot:100,source:'authenticated_broker_research_chain',coverage:'returned_strikes_only',expiries:[{expiry:'2026-11-26',call_oi:100,put_oi:200,pcr:2,rows:[{...row(),call_asof_ms:at+offset,put_asof_ms:at+offset}]}]});
const assumptions:ExposureAssumptions={rate:0,yieldRate:0,oiUnit:'units',position:'long-all',volatility:'reported',manualVol:null};
describe('original Chain/OI and positioning calculations',()=>{
  it('max pain enumerates actual settlement candidates and refuses invalid OI',()=>{
    const points=maxPainCurve([row(90),row(110)]);expect(points.map(p=>p.strike)).toEqual([90,110]);expect(points[0].weightedIntrinsic).toBe(4000);expect(points[1].weightedIntrinsic).toBe(2000);
    expect(maxPainCurve([{...row(),call_oi:NaN}])).toEqual([]);
  });
  it('matches direct payouts at every returned strike and retains source order', () => {
    const strikes = [115, 100, 110, 100, 125];
    for (let mask = 0; mask < 64; mask++) {
      const rows = strikes.map((strike, i) => ({
        ...row(strike), call_oi: (mask >> (i % 3)) & 1, put_oi: (mask >> (3 + i % 3)) & 1,
      }));
      const expected = rows.map(({strike}) => ({
        strike, weightedIntrinsic: rows.reduce((sum, r) => sum +
          r.call_oi * Math.max(0, strike - r.strike) + r.put_oi * Math.max(0, r.strike - strike), 0),
      }));
      expect(maxPainCurve(rows)).toEqual(expected);
      expect(rows.map(r => r.strike)).toEqual(strikes);
    }
    expect(maxPainCurve([row(2.25), row(2.75)]).map(r => r.weightedIntrinsic)).toEqual([100, 50]);
    expect(maxPainCurve([row(1), {...row(3), put_oi: Number.MAX_SAFE_INTEGER}])).toEqual([]);
  });
  it('straddles and strangles require actual positive quotes and ordered strikes',()=>{
    expect(comboPrice([row()],100,100)).toBe(11);expect(comboPrice([row(90),row(110)],90,110)).toBe(11);expect(comboPrice([row(90),row(110)],110,90)).toBeNull();expect(comboPrice([{...row(),call_price:null}],100,100)).toBeNull();
  });
  it('preserves first-quote selection and missing premiums across indexed combinations', () => {
    const rows = [row(110), {...row(90), put_price:null}, row(90), row(95), {...row(100), call_price:0}];
    const price = indexPremiumQuotes(rows);
    for (const put of [90,95,100,105,110]) {
      for (const call of [90,95,100,105,110]) {
        expect(price(put,call)).toBe(comboPrice(rows,put,call));
      }
    }
  });
  it('OI build-up requires identical contract, session and increasing source time',()=>{
    const first=snap(),next=snap(60000);next.expiries[0].rows[0].call_price=6;next.expiries[0].rows[0].call_oi=110;
    expect(optionChanges(first,next,'2026-11-26').find(r=>r.side==='call')?.state).toBe('long build-up');
    next.expiries[0].rows[0].call_symbol='OTHER';expect(optionChanges(first,next,'2026-11-26').some(r=>r.side==='call')).toBe(false);
    expect(optionChanges(first,snap(),'2026-11-26')).toEqual([]);expect(optionChanges({...first,exchange:'BFO'},next,'2026-11-26')).toEqual([]);
    expect(optionChanges(first,snap(86400000),'2026-11-26')).toEqual([]);
  });
  it('volume spike compares increments only for comparable intervals and counters',()=>{
    const [a,b,c]=[snap(),snap(60000),snap(120000)];a.expiries[0].rows[0].call_volume=100;b.expiries[0].rows[0].call_volume=200;c.expiries[0].rows[0].call_volume=500;
    expect(volumeActivity(a,b,c,'2026-11-26')[0].multiple).toBe(3);
    expect(volumeActivity(a,b,{...c,asof_ms:c.asof_ms+30000},'2026-11-26')).toEqual([]);
    c.expiries[0].rows[0].call_volume=10;expect(volumeActivity(a,b,c,'2026-11-26')).toEqual([]);
  });
  it('GEX units match independently called per-unit gamma; contracts scale only with verified lots',()=>{
    const s=snap(),expiry=s.expiries[0],result=exposures(s,expiry,assumptions);expect(result.ok).toBe(true);if(!result.ok)return;
    const model=valueEuropeanOption({right:'call',spot:100,strike:100,days:result.days,rate:0,yieldRate:0},.2);expect(model.ok).toBe(true);if(!model.ok)return;
    expect(result.gex).toBeCloseTo(model.value.gamma*300*100*100*.01,8);
    const lots=exposures(s,expiry,{...assumptions,oiUnit:'contracts'});expect(lots.ok).toBe(true);if(lots.ok)expect(lots.gex).toBeCloseTo(result.gex*50,8);
    const short=exposures(s,expiry,{...assumptions,position:'short-all'});if(short.ok){expect(short.gex).toBeCloseTo(-result.gex,8);expect(short.dex).toBeCloseTo(-result.dex,8);}
  });
  it('does not calculate proxies for missing IV or unverified contract units',()=>{
    const s=snap();s.expiries[0].rows[0].call_iv=null;expect(exposures(s,s.expiries[0],assumptions).ok).toBe(false);
    expect(exposures(s,s.expiries[0],{...assumptions,volatility:'manual',manualVol:.2}).ok).toBe(true);
    s.expiries[0].rows[0].call_units=null;expect(exposures(s,s.expiries[0],{...assumptions,volatility:'manual',manualVol:.2,oiUnit:'contracts'}).ok).toBe(false);
  });
  it('refuses expired time and nonfinite explicit model inputs',()=>{
    const s=snap();expect(exposures(s,{...s.expiries[0],expiry:'2026-11-16'},assumptions).ok).toBe(false);
    expect(exposures(s,s.expiries[0],{...assumptions,rate:NaN}).ok).toBe(false);
    expect(gammaProfile(s,s.expiries[0],assumptions,120,100)).toBeNull();
  });
  it('gamma profile matches current GEX and does not invent flips from all-zero cancellation',()=>{
    const s=snap(),a={...assumptions,position:'calls-long-puts-short' as const},p=gammaProfile(s,s.expiries[0],a,80,120),e=exposures(s,s.expiries[0],a);expect(p).not.toBeNull();if(p&&e.ok)expect(p.points[40].gex).toBeCloseTo(e.gex,8);
    s.expiries[0].rows[0].put_oi=100;expect(gammaProfile(s,s.expiries[0],a,80,120)?.roots).toEqual([]);
  });
  it('finds a bracketed model flip while preserving frozen volatility',()=>{
    const s=snap();s.expiries[0].rows=[{...row(80),call_oi:1000,put_oi:0},{...row(120),call_oi:0,put_oi:1000}];
    const p=gammaProfile(s,s.expiries[0],{...assumptions,position:'calls-long-puts-short'},50,150);expect(p?.roots).toHaveLength(1);expect(p!.roots[0]).toBeGreaterThan(80);expect(p!.roots[0]).toBeLessThan(120);
  });
});

it('VEX and CEX agree with closed-form delta derivatives and per-day/percentage-point units',()=>{
  const s=snap();s.expiries[0].rows[0].put_oi=0;s.expiries[0].rows[0].call_oi=1;
  const a={...assumptions,rate:.05,yieldRate:.02};const result=exposures(s,s.expiries[0],a);expect(result.ok).toBe(true);if(!result.ok)return;
  const years=result.days/365,sigma=.2,d1=(Math.log(1)+(.05-.02+.5*sigma*sigma)*years)/(sigma*Math.sqrt(years)),d2=d1-sigma*Math.sqrt(years),pdf=Math.exp(-d1*d1/2)/Math.sqrt(2*Math.PI);
  const model=valueEuropeanOption({right:'call',spot:100,strike:100,days:result.days,rate:.05,yieldRate:.02},sigma);if(!model.ok)throw Error(model.error);
  const vanna=-Math.exp(-.02*years)*pdf*d2/sigma;
  const d1dt=(-Math.log(1)+(.05-.02+.5*sigma*sigma)*years)/(2*sigma*Math.pow(years,1.5));
  const charm=(.02*model.value.delta-Math.exp(-.02*years)*pdf*d1dt)/365;
  expect(result.vex).toBeCloseTo(vanna*.01*100,5);expect(result.cex).toBeCloseTo(charm*100,5);
});

it('reports deferred-contract OI share only for a nonzero complete returned curve',()=>{
  expect(deferredOiShare([{oi:1000},{oi:600},{oi:400}])).toBe(50);
  expect(deferredOiShare([{oi:1000},{oi:0}])).toBe(0);
  expect(deferredOiShare([{oi:0},{oi:1000}])).toBe(100);
  for(const rows of [[],[{oi:10}],[{oi:0},{oi:0}],[{oi:10},{oi:-1}],[{oi:Number.MAX_SAFE_INTEGER},{oi:1}]])expect(deferredOiShare(rows)).toBeNull();
});
