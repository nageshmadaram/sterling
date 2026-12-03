import {describe,expect,it} from 'vitest';
import {comparePcr,imbalance,observePcr,closestStrike,volumePcr,type PcrObservation} from './pcrResearchModel';
import {adaptKitePcr} from './kitePcrAdapter';
import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';

const fixture=(time=1000)=>({underlying:'NIFTY 50',account_id:'a',option_exchange:'NFO',research_adapter_version:1,
  oldest_quote_timestamp_ms:time,spot:100,atm_strike:100,strike_step:10,
  expiries:[{date:'2026-12-03',dte:0,label:'3 Dec'}],
  chain:{'2026-12-03':[{strike:100,isAtm:true,call:{symbol:'C',oi:100,ltp:4,iv:15},put:{symbol:'P',oi:50,ltp:3,iv:16}}]}
} as unknown as ResearchOptionChain);
const snapshot=(time=1000)=>observePcr(adaptKitePcr(fixture(time),'2026-12-03'))!;
describe('PCR observed snapshot research',()=>{
  it('computes additions and reductions independently',()=>{
    const a=snapshot(),b=snapshot(2000);b.rows[0].call.oi=80;b.rows[0].put.oi=80;
    expect(comparePcr(a,b)).toEqual({callAdds:0,putAdds:30,callReductions:20,putReductions:0,addImbalance:1,reductionImbalance:-1});
  });
  it('does not assign a neutral ratio to no activity',()=>expect(imbalance(0,0)).toBeNull());
  it('rejects identical and reversed source timestamps',()=>{
    expect(comparePcr(snapshot(),snapshot())).toBeNull();expect(comparePcr(snapshot(2000),snapshot())).toBeNull();
  });
  it('rejects changed scope or contracts',()=>{
    const a=snapshot(),b=snapshot(2000);
    for(const patch of [{provider:'fyers'},{account:'b'},{venue:'BFO'},{underlying:'OTHER'},{expiry:'2026-12-10'}]){
      expect(comparePcr(a,{...b,...patch} as PcrObservation)).toBeNull();
    }
    b.rows[0].call.symbol='OTHER';expect(comparePcr(a,b)).toBeNull();
  });
  it('rejects missing legs, duplicate strikes and invalid OI',()=>{
    const a=fixture();a.chain['2026-12-03'][0].put=null;expect(observePcr(adaptKitePcr(a,'2026-12-03'))).toBeNull();
    const b=fixture();b.chain['2026-12-03'].push(b.chain['2026-12-03'][0]);expect(observePcr(adaptKitePcr(b,'2026-12-03'))).toBeNull();
    const c=fixture();c.chain['2026-12-03'][0].call!.oi=-1;expect(observePcr(adaptKitePcr(c,'2026-12-03'))).toBeNull();
  });
  it('does not invent missing premiums or IV',()=>{
    const a=fixture();a.chain['2026-12-03'][0].call!.ltp=NaN;a.chain['2026-12-03'][0].put!.iv=0;
    const row=closestStrike(observePcr(adaptKitePcr(a,'2026-12-03'))!)!;
    expect(row.call.premium).toBeNull();expect(row.put.iv).toBeNull();
  });
});

it('calculates complete cumulative session volume PCR, rejects missing or zero denominator',()=>{
 const a=snapshot();
 a.rows[0].call.volume=10;a.rows[0].put.volume=20;
 expect(volumePcr(a)).toBe(2);
 a.rows[0].call.volume=0;expect(volumePcr(a)).toBeNull();
 a.rows[0].call.volume=10;a.rows[0].put.volume=null;expect(volumePcr(a)).toBeNull();
});
it('rejects changed OI at an unchanged per-leg quote timestamp',()=>{
 const a=snapshot(),b=snapshot(2000);
 a.rows[0].call.quoteTime=1000;b.rows[0].call.quoteTime=1000;b.rows[0].call.oi=101;
 expect(comparePcr(a,b)).toBeNull();
});
