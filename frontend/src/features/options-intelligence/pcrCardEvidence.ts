import type {Card} from './PcrAutomaticScan';

export type EvidenceCard=Pick<Card,'underlying'|'exchange'|'expiry'|'symbol'|'strike'|'side'|'ltp'|'spot'|'quote_ms'|'signal_ms'|'intelligence'>;
type Sides={call:number;put:number};
export type Intelligence={
 version:'pcr-card-intelligence-v1';qualified:false;scope:{underlying:string;exchange:string;expiry:string;symbol:string;strike:number;side:'call'|'put'|'dual'};source_ms:number;prior_ms:number;strike_count:number;
 premium_change:number;oi:number;oi_change:number;spot_change:number;
 additions:Sides;reductions:Sides;totals:Sides;prior_totals:Sides;atm_strike:number;
 call_iv:number|null;put_iv:number|null;call_iv_change:number|null;put_iv_change:number|null;
 call_walls:number[];put_walls:number[];max_pain:number[];
};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const units=(x:unknown):x is number=>finite(x)&&Number.isSafeInteger(x)&&x>=0;
const positive=(x:unknown):x is number=>finite(x)&&x>0;
const sides=['call','put'] as const;
export function readIntelligence(c:EvidenceCard):Intelligence|null{
 try{
  const e=c.intelligence as Intelligence|undefined|null;
  if(!e||e.version!=='pcr-card-intelligence-v1'||e.qualified!==false||!['call','put','dual'].includes(c.side)||
   !e.scope||e.scope.underlying!==c.underlying||e.scope.exchange!==c.exchange||e.scope.expiry!==c.expiry||e.scope.symbol!==c.symbol||e.scope.strike!==c.strike||e.scope.side!==c.side||
   !positive(c.ltp)||!positive(c.spot)||!positive(c.strike)||!units(c.quote_ms)||!units(c.signal_ms)||
   !units(e.source_ms)||!units(e.prior_ms)||e.source_ms<c.quote_ms||e.source_ms>c.signal_ms||
   e.source_ms<=e.prior_ms||e.source_ms-e.prior_ms>180000||!units(e.strike_count)||e.strike_count<1||e.strike_count>1000||
   ![e.premium_change,e.spot_change].every(finite)||c.ltp-e.premium_change<=0||c.spot-e.spot_change<=0||
   !units(e.oi)||!Number.isSafeInteger(e.oi_change)||!units(e.oi-e.oi_change)||!positive(e.atm_strike))return null;
  for(const side of sides){
   if(![e.additions[side],e.reductions[side],e.totals[side],e.prior_totals[side]].every(units)||
    e.additions[side]-e.reductions[side]!==e.totals[side]-e.prior_totals[side])return null;
  }
  if(![e.totals,e.prior_totals,e.additions,e.reductions].every(x=>units(x.call+x.put)))return null;
  const sideTotal=(x:Sides)=>c.side==='dual'?x.call+x.put:x[c.side];
  if(e.oi>sideTotal(e.totals)||e.oi-e.oi_change>sideTotal(e.prior_totals)||
    Math.max(e.oi_change,0)>sideTotal(e.additions)||Math.max(-e.oi_change,0)>sideTotal(e.reductions))return null;
  for(const [v,d] of [[e.call_iv,e.call_iv_change],[e.put_iv,e.put_iv_change]]){
   if(v!==null&&(!positive(v)||v>500))return null;
   if(d!==null&&(!finite(d)||v===null||v-d<=0||v-d>500))return null;
  }
  if(![e.call_walls,e.put_walls,e.max_pain].every(a=>Array.isArray(a)&&a.length<=e.strike_count&&a.every(positive)&&new Set(a).size===a.length))return null;
  return e;
 }catch{return null;}
}
/** Changes smaller than display precision must never look like a signed zero. */
export function formatChange(value:number, fixed=false):{text:string;tone:'up'|'down'|'neutral'}{
 const sign=value>0?'+':value<0?'−':'';
 const tone=value>0?'up':value<0?'down':'neutral';
 const magnitude=Math.abs(value);
 if(magnitude>0&&magnitude<0.005)return {text:sign+'<0.01',tone};
 return {text:sign+magnitude.toLocaleString('en-IN',{minimumFractionDigits:fixed?2:0,maximumFractionDigits:2}),tone};
}
