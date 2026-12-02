import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';

type Leg = {symbol:string; oi:number; premium:number|null; iv:number|null};
type Row = {strike:number; call:Leg; put:Leg};
export type PcrObservation = {
  account:string; venue:string; underlying:string; expiry:string;
  sourceTime:number; spot:number|null; rows:Row[];
};
const finitePositive=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>0;
const nonnegative=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>=0;
function leg(value:unknown):Leg|null {
  if(!value||typeof value!=='object')return null;
  const x=value as Record<string,unknown>;
  if(typeof x.symbol!=='string'||!x.symbol.trim()||!Number.isSafeInteger(x.oi)||!nonnegative(x.oi))return null;
  return {symbol:x.symbol,oi:x.oi,premium:finitePositive(x.ltp)?x.ltp:null,iv:finitePositive(x.iv)?x.iv:null};
}
/** Called only with the parent pane's admitted account/venue/source-time snapshot.
 * Oldest quote time is a coverage bound, not synchronized per-leg time.
 */
export function observePcr(chain:ResearchOptionChain|undefined,expiry:string):PcrObservation|null {
  if(!chain||!expiry||!Number.isSafeInteger(chain.oldest_quote_timestamp_ms)||
    !finitePositive(chain.oldest_quote_timestamp_ms)||!chain.account_id||
    !['NFO','BFO'].includes(chain.option_exchange)||chain.research_adapter_version!==1||
    typeof chain.underlying!=='string'||!chain.underlying.trim()||
    !Array.isArray(chain.expiries)||!chain.expiries.some(x=>x.date===expiry))return null;
  const input=chain.chain?.[expiry];
  if(!Array.isArray(input)||!input.length)return null;
  const strikes=new Set<number>(), symbols=new Set<string>(),rows:Row[]=[];
  for(const item of input){
    if(!item||!finitePositive(item.strike)||strikes.has(item.strike))return null;
    const call=leg(item.call),put=leg(item.put);
    if(!call||!put||call.symbol===put.symbol||symbols.has(call.symbol)||symbols.has(put.symbol))return null;
    strikes.add(item.strike);symbols.add(call.symbol);symbols.add(put.symbol);
    rows.push({strike:item.strike,call,put});
  }
  return {account:chain.account_id,venue:chain.option_exchange,underlying:chain.underlying,expiry,
    sourceTime:chain.oldest_quote_timestamp_ms,spot:finitePositive(chain.spot)?chain.spot:null,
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
  if(before.account!==after.account||before.venue!==after.venue||before.underlying!==after.underlying||
    before.expiry!==after.expiry||after.sourceTime<=before.sourceTime||
    before.rows.length!==after.rows.length)return null;
  let callAdds=0,putAdds=0,callReductions=0,putReductions=0;
  for(let i=0;i<before.rows.length;i++){
    const a=before.rows[i],b=after.rows[i];
    if(a.strike!==b.strike||a.call.symbol!==b.call.symbol||a.put.symbol!==b.put.symbol)return null;
    const dc=b.call.oi-a.call.oi,dp=b.put.oi-a.put.oi;
    callAdds+=Math.max(dc,0);putAdds+=Math.max(dp,0);
    callReductions+=Math.max(-dc,0);putReductions+=Math.max(-dp,0);
  }
  if(![callAdds,putAdds,callReductions,putReductions,callAdds+putAdds,callReductions+putReductions].every(Number.isSafeInteger))return null;
  return {callAdds,putAdds,callReductions,putReductions,addImbalance:imbalance(putAdds,callAdds),
    reductionImbalance:imbalance(putReductions,callReductions)};
}
