import {expect,it} from 'vitest';
import {readScalpObservation,type ScalpSignal} from './pcrScalpObservation';
const s:ScalpSignal={source_ms:3000,callback_ms:3100,spot:102,bid:11,ask:11.1,entry_cap:12,quantity:1200,evidence:{
 version:'pcr-scalp-observation-v1',prior_source_ms:2000,prior_callback_ms:2100,prior_spot:101,prior_bid:10.5,prior_ask:10.6,
 entry_reference:11.2,sell_vwap_velocity:.5,sell_vwap_acceleration:.2}};
it('reads causal evidence and allows legacy records without invented values',()=>{
 expect(readScalpObservation(s)?.prior_bid).toBe(10.5);
 expect(readScalpObservation({...s,evidence:undefined})).toBeNull();
 expect(readScalpObservation(null)).toBeNull();
});
it('rejects invalid scope chronology, crossed depth and forged reference',()=>{
 const e=s.evidence as Record<string,unknown>;
 for(const patch of [{prior_callback_ms:3200},{prior_bid:12},{entry_reference:12.1},{sell_vwap_velocity:Infinity},{sell_vwap_acceleration:-1}]){
  expect(readScalpObservation({...s,evidence:{...e,...patch}})).toBeNull();
 }
});
