export type ScalpSignal={
 source_ms:number;callback_ms:number;spot:number;bid:number;ask:number;entry_cap:number;quantity:number;evidence?:unknown;
};
export type ScalpObservation={
 version:'pcr-scalp-observation-v1';prior_source_ms:number;prior_callback_ms:number;prior_spot:number;
 prior_bid:number;prior_ask:number;entry_reference:number;sell_vwap_velocity:number;sell_vwap_acceleration:number;
};
const finite=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n);
const positive=(n:unknown):n is number=>finite(n)&&n>0;
const stamp=(n:unknown):n is number=>positive(n)&&Number.isSafeInteger(n)&&n<=4102444800000;
export function readScalpObservation(signal:ScalpSignal|null):ScalpObservation|null{
 try{
  if(!signal||!stamp(signal.source_ms)||!stamp(signal.callback_ms)||signal.source_ms>signal.callback_ms||
   ![signal.spot,signal.bid,signal.ask,signal.entry_cap].every(positive)||signal.bid>signal.ask)return null;
  const e=signal.evidence as ScalpObservation|undefined|null;
  if(!e||e.version!=='pcr-scalp-observation-v1'||!stamp(e.prior_source_ms)||!stamp(e.prior_callback_ms)||
   e.prior_source_ms>signal.source_ms||e.prior_callback_ms>=signal.callback_ms||e.prior_source_ms>e.prior_callback_ms||
   ![e.prior_spot,e.prior_bid,e.prior_ask,e.entry_reference,e.sell_vwap_velocity].every(positive)||
   e.prior_bid>e.prior_ask||e.entry_reference<signal.ask||e.entry_reference>signal.entry_cap||
   !finite(e.sell_vwap_acceleration)||e.sell_vwap_acceleration<0)return null;
  return e;
 }catch{return null;}
}

export function scalpLevels(signal:ScalpSignal|null){
 const prior=readScalpObservation(signal);
 if(!signal||!prior)return {};
 const entry=prior.entry_reference;
 const risk=Math.max(signal.ask-signal.bid,Math.abs(signal.bid-prior.prior_bid));
 return risk>0&&risk<entry?{entry,stop:entry-risk,target:entry+2*risk}:{entry};
}
