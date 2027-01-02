type Price=number|null|undefined;
export type DynamicLevels={stop_reference:number;target_reference:number};
export function exitHit(result?:{status:string;reason:string;exit_ms:number|null}|null){
 if(!result?.exit_ms||!['completed','sampled_closed'].includes(result.status))return;
 if(result.reason==='observed_stop')return 'sl';
 if(['net_target','observed_target','observed_net_target'].includes(result.reason))return 'target';
}
export function PcrLevels({entry,ltp,stop,target,hit,historical=false,cap}:{
 entry?:Price;ltp?:Price;stop?:Price;target?:Price;hit?:'sl'|'target'|null;historical?:boolean;cap?:Price
}){
 const price=(v:Price)=>typeof v==='number'&&Number.isFinite(v)&&v>0?'₹'+v.toFixed(2):'—';
 return <div className="pcr-level-grid">
  <span>Entry <b>{price(entry)}</b></span>
  <span>{historical?'Signal LTP':'LTP'} <b>{price(ltp)}</b></span>
  <span data-level="sl">SL <b>{price(stop)}</b></span>
  <span data-level="target">Target <b>{price(target)}</b></span>
  {hit&&<strong data-level={hit}>{hit==='sl'?'SL hit':'Target hit'}</strong>}
  {cap!=null&&<small>Max {price(cap)}</small>}
 </div>;
}
