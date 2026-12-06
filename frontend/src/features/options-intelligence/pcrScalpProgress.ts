import {readScalpObservation,type ScalpSignal} from './pcrScalpObservation';

export const SCALP_MAX_AGE_MS=3000;
export type ProgressRow={underlying:string;symbol:string;expiry:string;side:'call'|'put';
 state:'collecting'|'wait'|'expired'|'provisional';signal:ScalpSignal|null};
export type ScalpProgress={version:'pcr-scalp-progress-v1';account_id:string;capture_id:string|null;rows:ProgressRow[];
 qualified:false;live_entry_authorized:false;market_wide:false;provisional:true;exchange_sequence_verified:false};
const positive=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n)&&n>0;
const stamp=(n:unknown):n is number=>positive(n)&&Number.isSafeInteger(n)&&n<4102444800000;
const identity=(s:unknown):s is string=>typeof s==='string'&&/^[A-Z0-9&._-]{1,100}$/.test(s);
export function validScalpProgress(x:ScalpProgress,account:string){
 try{
  if(x.version!=='pcr-scalp-progress-v1'||x.account_id!==account||x.qualified!==false||
   x.live_entry_authorized!==false||x.market_wide!==false||x.provisional!==true||x.exchange_sequence_verified!==false||
   !Array.isArray(x.rows)||x.rows.length>32)return false;
  if(x.capture_id===null)return x.rows.length===0;
  if(!/^[a-f0-9]{32}$/.test(x.capture_id)||!x.rows.length||
   new Set(x.rows.map(r=>r.symbol)).size!==x.rows.length)return false;
  return x.rows.every(r=>{
   if(!identity(r.underlying)||!identity(r.symbol)||typeof r.expiry!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(r.expiry)||
    !['call','put'].includes(r.side)||!['collecting','wait','expired','provisional'].includes(r.state))return false;
   if(r.state!=='provisional')return r.signal===null;
   const s=r.signal;
   return !!s&&stamp(s.source_ms)&&stamp(s.callback_ms)&&s.source_ms<=s.callback_ms&&
    [s.spot,s.bid,s.ask,s.entry_cap,s.quantity].every(positive)&&s.bid<=s.ask&&s.ask<=s.entry_cap&&
    Number.isSafeInteger(s.quantity)&&(s.evidence==null||readScalpObservation(s)!==null);
  });
 }catch{return false;}
}
export function freshScalpRows(x:ScalpProgress|null|undefined,now:number){
 return (x?.rows??[]).filter(r=>r.state==='provisional'&&r.signal&&
  r.signal.source_ms<=r.signal.callback_ms&&r.signal.callback_ms<=now&&now-r.signal.source_ms<=SCALP_MAX_AGE_MS);
}
