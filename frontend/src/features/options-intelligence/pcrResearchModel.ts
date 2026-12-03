import type {PcrSourceSnapshot} from './pcrDataContract';

type Leg = {symbol:string; oi:number; premium:number|null; iv:number|null; volume:number|null; quoteTime:number|null; bid:number|null; ask:number|null};
type Row = {strike:number; call:Leg; put:Leg};
export type PcrObservation = {
  provider:PcrSourceSnapshot['provider']; account:string; venue:string; underlying:string; expiry:string;
  sourceTime:number; spot:number|null; spotTime?:number|null; rows:Row[];
};
const finitePositive=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>0;
const nonnegative=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>=0;
function leg(value:unknown):Leg|null {
  if(!value||typeof value!=='object')return null;
  const x=value as Record<string,unknown>;
  if(typeof x.symbol!=='string'||!x.symbol.trim()||!Number.isSafeInteger(x.oi)||!nonnegative(x.oi))return null;
  const twoSided=finitePositive(x.bid)&&finitePositive(x.ask)&&x.bid<=x.ask;
  return {symbol:x.symbol,oi:x.oi,premium:finitePositive(x.ltp)?x.ltp:null,iv:finitePositive(x.iv)?x.iv:null,
    volume:nonnegative(x.volume)&&Number.isSafeInteger(x.volume)?x.volume:null,
    quoteTime:finitePositive(x.quote_timestamp_ms)&&Number.isSafeInteger(x.quote_timestamp_ms)?x.quote_timestamp_ms:null,
    bid:twoSided&&finitePositive(x.bid)?x.bid:null,ask:twoSided&&finitePositive(x.ask)?x.ask:null};
}
/** Called only with the parent pane's admitted account/venue/source-time snapshot.
 * Oldest quote time is a coverage bound, not synchronized per-leg time.
 */
export function observePcr(snapshot:PcrSourceSnapshot|undefined):PcrObservation|null {
  if(!snapshot||!snapshot.expiry||!snapshot.account||!snapshot.underlying||
    !Number.isSafeInteger(snapshot.sourceTime)||!finitePositive(snapshot.sourceTime)||
    !Array.isArray(snapshot.rows)||!snapshot.rows.length)return null;
  const input=snapshot.rows;
  const strikes=new Set<number>(), symbols=new Set<string>(),rows:Row[]=[];
  for(const item of input){
    if(!item||!finitePositive(item.strike)||strikes.has(item.strike))return null;
    const call=leg(item.call),put=leg(item.put);
    if(!call||!put||call.symbol===put.symbol||symbols.has(call.symbol)||symbols.has(put.symbol))return null;
    strikes.add(item.strike);symbols.add(call.symbol);symbols.add(put.symbol);
    rows.push({strike:item.strike,call,put});
  }
  return {provider:snapshot.provider,account:snapshot.account,venue:snapshot.venue,underlying:snapshot.underlying,expiry:snapshot.expiry,
    sourceTime:snapshot.sourceTime,spot:finitePositive(snapshot.spot)?snapshot.spot:null,
    spotTime:finitePositive(snapshot.spotTime)&&Number.isSafeInteger(snapshot.spotTime)?snapshot.spotTime:null,
    rows:rows.sort((a,b)=>a.strike-b.strike)};
}
export function closestStrike(observation:PcrObservation):Row|null {
  if(observation.spot===null)return null;
  const spot=observation.spot;
  return observation.rows.reduce<Row|null>((best,row)=>best===null||
    Math.abs(row.strike-spot)<Math.abs(best.strike-spot)?row:best,null);
}
export function imbalance(put:number,call:number):number|null {
  const total=put+call;
  return Number.isSafeInteger(total)&&total>0?(put-call)/total:null;
}
export function comparePcr(before:PcrObservation,after:PcrObservation){
  // Refuse changed contract universes rather than inventing additions from missing rows.
  if(before.provider!==after.provider||before.account!==after.account||before.venue!==after.venue||before.underlying!==after.underlying||
    before.expiry!==after.expiry||after.sourceTime<=before.sourceTime||
    before.rows.length!==after.rows.length)return null;
  let callAdds=0,putAdds=0,callReductions=0,putReductions=0;
  for(let i=0;i<before.rows.length;i++){
    const a=before.rows[i],b=after.rows[i];
    if(a.strike!==b.strike||a.call.symbol!==b.call.symbol||a.put.symbol!==b.put.symbol)return null;
    // Source quote time is not a separate OI update timestamp.
    for(const side of ['call','put'] as const){
      const prior=a[side].quoteTime,next=b[side].quoteTime;
      if(prior!==null&&next!==null&&(next<prior||(next===prior&&a[side].oi!==b[side].oi)))return null;
    }
    const dc=b.call.oi-a.call.oi,dp=b.put.oi-a.put.oi;
    callAdds+=Math.max(dc,0);putAdds+=Math.max(dp,0);
    callReductions+=Math.max(-dc,0);putReductions+=Math.max(-dp,0);
  }
  if(![callAdds,putAdds,callReductions,putReductions,callAdds+putAdds,callReductions+putReductions].every(Number.isSafeInteger))return null;
  return {callAdds,putAdds,callReductions,putReductions,addImbalance:imbalance(putAdds,callAdds),
    reductionImbalance:imbalance(callReductions,putReductions)};
}

/** Descriptive volume PCR across the same observed contract universe.
 * Zero reported volume is valid; missing, unsafe or zero denominator is not.
 * This is cumulative session volume, not signed trade flow.
 */
export function volumePcr(observation:PcrObservation|null):number|null {
  if(!observation||!observation.rows.length)return null;
  let call=0,put=0;
  for(const row of observation.rows){
    if(row.call.volume===null||row.put.volume===null||
      !Number.isSafeInteger(row.call.volume)||!Number.isSafeInteger(row.put.volume)||
      row.call.volume<0||row.put.volume<0)return null;
    call+=row.call.volume;put+=row.put.volume;
  }
  return Number.isSafeInteger(call)&&Number.isSafeInteger(put)&&call>0?put/call:null;
}
