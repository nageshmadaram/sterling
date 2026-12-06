import {expect,it} from 'vitest';
import {freshScalpRows,validScalpProgress,type ScalpProgress} from './pcrScalpProgress';
const t=1796500000000;
const x:ScalpProgress={version:'pcr-scalp-progress-v1',account_id:'a',capture_id:'a'.repeat(32),
 rows:[{underlying:'AXISBANK',symbol:'AXISBANKTESTCE',expiry:'2026-12-29',side:'call',state:'provisional',
 signal:{source_ms:t,callback_ms:t+100,spot:100,bid:10,ask:10.1,entry_cap:11,quantity:1200}}],
 qualified:false,live_entry_authorized:false,market_wide:false,provisional:true,exchange_sequence_verified:false};
it('accepts only scoped provisional observations and expires prices on the client clock',()=>{
 expect(validScalpProgress(x,'a')).toBe(true);
 expect(validScalpProgress(x,'b')).toBe(false);
 expect(freshScalpRows(x,t+100)).toHaveLength(1);
 expect(freshScalpRows(x,t+3001)).toHaveLength(0);
 expect(freshScalpRows(x,t-1)).toHaveLength(0);
 expect(validScalpProgress({...x,capture_id:null},'a')).toBe(false);
});
it('rejects inconsistent state, duplicate symbols and claimed authorization',()=>{
 expect(validScalpProgress({...x,rows:[{...x.rows[0],state:'wait'}]},'a')).toBe(false);
 expect(validScalpProgress({...x,rows:[x.rows[0],x.rows[0]]},'a')).toBe(false);
 expect(validScalpProgress({...x,live_entry_authorized:true} as unknown as ScalpProgress,'a')).toBe(false);
});
