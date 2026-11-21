import {compareFutureQuotes} from '../options-intelligence/futuresFlow';
import {indiaMarketDate} from '../options-intelligence/model';
import {valueEuropeanOption,estimateEuropeanIv} from '../independent-research/europeanOptionModel';
import type {Expiry,Snapshot,Strike} from './types';
export type ChainSnapshot=Extract<Snapshot,{kind:'chain'}>;
export const expirationMs=(expiry:string)=>Date.parse(expiry+'T15:30:00+05:30');
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const validCount=(v:unknown):v is number=>finite(v)&&Number.isSafeInteger(v)&&v>=0;
// The curve is already source-admitted and ordered by contract expiry. This is
// the share in returned deferred contracts, not observed position migration.
export function deferredOiShare(contracts:readonly {oi:number}[]):number|null{
  if(contracts.length<2||contracts.some(c=>!validCount(c.oi)))return null;
  const total=contracts.reduce((sum,c)=>sum+c.oi,0);
  return Number.isSafeInteger(total)&&total>0?(total-contracts[0].oi)/total*100:null;
}
export function maxPainCurve(rows:Strike[]){
  if(!rows.length||rows.length>1000||rows.some(r=>!finite(r.strike)||r.strike<=0||!validCount(r.call_oi)||!validCount(r.put_oi)))return [];
  const first = Math.min(...rows.map(row => row.strike));
  const last = Math.max(...rows.map(row => row.strike));
  const weight = rows.reduce((sum, row) => sum + row.call_oi + row.put_oi, 0);
  if (rows.every(row => Number.isSafeInteger(row.strike)) &&
      Number.isSafeInteger(weight) && Number.isSafeInteger(weight * (last - first))) {
    const sorted = rows.every((row, i) => !i || row.strike >= rows[i - 1].strike)
      ? rows : [...rows].sort((a, b) => a.strike - b.strike);
    let payout = 0, slope = 0, previous = first;
    for (const row of rows) {
      payout += row.put_oi * (row.strike - first);
      slope -= row.put_oi;
    }
    const byStrike = new Map<number, number>();
    for (const row of sorted) {
      // Crossing a strike removes its put slope and adds its call slope.
      payout += slope * (row.strike - previous);
      byStrike.set(row.strike, payout);
      slope += row.call_oi + row.put_oi;
      previous = row.strike;
    }
    return rows.map(({strike}) => ({strike, weightedIntrinsic: byStrike.get(strike)!}));
  }
  // Keep the original rounding and overflow checks when exact integer
  // intermediates cannot be guaranteed.
  const curve=rows.map(settlement=>({strike:settlement.strike,weightedIntrinsic:rows.reduce((sum,r)=>sum+r.call_oi*Math.max(0,settlement.strike-r.strike)+r.put_oi*Math.max(0,r.strike-settlement.strike),0)}));
  return curve.some(r=>!finite(r.weightedIntrinsic)||r.weightedIntrinsic>Number.MAX_SAFE_INTEGER)?[]:curve;
}
function premiumSum(put: Strike['put_price'] | undefined, call: Strike['call_price'] | undefined) {
  return finite(put) && put > 0 && finite(call) && call > 0 ? put + call : null;
}

export function comboPrice(rows: Strike[], putStrike: number, callStrike: number): number | null {
  if (putStrike > callStrike) return null;
  return premiumSum(rows.find(r => r.strike === putStrike)?.put_price,
    rows.find(r => r.strike === callStrike)?.call_price);
}

export function indexPremiumQuotes(rows: readonly Strike[]) {
  const quotes = new Map<number, Strike>();
  for (const row of rows) {
    // Match the first listed quote, including when its premium is unavailable.
    if (!quotes.has(row.strike) && !Number.isNaN(row.strike)) quotes.set(row.strike, row);
  }
  return (putStrike: number, callStrike: number) => putStrike > callStrike ? null :
    premiumSum(quotes.get(putStrike)?.put_price, quotes.get(callStrike)?.call_price);
}

export function optionChanges(previous:ChainSnapshot|undefined,current:ChainSnapshot,expiry:string){
  const old=previous?.expiries.find(e=>e.expiry===expiry),now=current.expiries.find(e=>e.expiry===expiry);
  if(!previous||!old||!now||previous.underlying!==current.underlying||previous.exchange!==current.exchange||indiaMarketDate(new Date(previous.asof_ms))!==indiaMarketDate(new Date(current.asof_ms)))return [];
  return now.rows.flatMap(row=>(['call','put'] as const).flatMap(side=>{
    const prior=old.rows.find(r=>r.strike===row.strike);
    const contract=row[side+'_symbol' as keyof Strike],oldContract=prior?.[side+'_symbol' as keyof Strike];
    const price=row[side+'_price' as keyof Strike],oldPrice=prior?.[side+'_price' as keyof Strike],stamp=row[side+'_asof_ms' as keyof Strike],oldStamp=prior?.[side+'_asof_ms' as keyof Strike];
    if(typeof contract!=='string'||contract!==oldContract||!finite(price)||!finite(oldPrice)||!finite(stamp)||!finite(oldStamp))return [];
    const change=compareFutureQuotes({contract,price:oldPrice,oi:prior![`${side}_oi`],asOf:oldStamp},{contract,price,oi:row[`${side}_oi`],asOf:stamp});
    if(!change)return [];
    return [{contract,strike:row.strike,side,...change}];
  }));
}
export function volumeActivity(a:ChainSnapshot|undefined,b:ChainSnapshot|undefined,c:ChainSnapshot,expiry:string){
  if(!a||!b||a.underlying!==c.underlying||b.underlying!==c.underlying||a.exchange!==c.exchange||b.exchange!==c.exchange||new Set([a,b,c].map(s=>indiaMarketDate(new Date(s.asof_ms)))).size!==1)return [];
  const dt1=b.asof_ms-a.asof_ms,dt2=c.asof_ms-b.asof_ms;
  if(dt1<=0||dt2<=0||dt1>300000||dt2>300000||Math.abs(dt1-dt2)>Math.min(dt1,dt2)*.1)return [];
  const rows=[a,b,c].map(s=>s.expiries.find(e=>e.expiry===expiry)?.rows);
  if(rows.some(r=>!r))return [];
  return rows[2]!.flatMap(row=>(['call','put'] as const).flatMap(side=>{
    const prior=rows[1]!.find(r=>r.strike===row.strike),first=rows[0]!.find(r=>r.strike===row.strike);
    const key=(name:string)=>(side+'_'+name) as keyof Strike;
    const name=row[key('symbol')];
    if(typeof name!=='string'||prior?.[key('symbol')]!==name||first?.[key('symbol')]!==name)return [];
    const volumes=[first?.[key('volume')],prior?.[key('volume')],row[key('volume')]];
    if(!volumes.every(validCount))return [];
    const [v1,v2,v3]=volumes as number[];const baseline=v2-v1,latest=v3-v2;
    if(baseline<=0||latest<0)return [];
    return [{contract:name,strike:row.strike,side,previousIntervalVolume:baseline,intervalVolume:latest,multiple:latest/baseline}];
  }));
}
export type ExposureAssumptions={rate:number;yieldRate:number;oiUnit:'units'|'contracts';position:'long-all'|'short-all'|'calls-long-puts-short';volatility:'reported'|'manual'|'premium';manualVol:number|null};
export type ExposureRow={strike:number;gex:number;dex:number;vex:number|null;cex:number|null};
export type ExposureResult={ok:false;error:string}|{ok:true;rows:ExposureRow[];gex:number;dex:number;vex:number|null;cex:number|null;days:number};
export function optionVolatility(snapshot:ChainSnapshot,expiry:Expiry,row:Strike,side:'call'|'put',a:ExposureAssumptions):number|null{
  if(a.volatility==='manual')return a.manualVol;
  if(a.volatility==='reported'){const iv=row[`${side}_iv`];return iv===null?null:iv/100;}
  const price=row[`${side}_price`];if(!finite(price)||price<=0)return null;
  const result=estimateEuropeanIv({right:side,spot:snapshot.spot,strike:row.strike,days:(expirationMs(expiry.expiry)-snapshot.asof_ms)/86400000,rate:a.rate,yieldRate:a.yieldRate},price);
  return result.ok?result.value.annualVolatility:null;
}
function inputs(snapshot:ChainSnapshot,expiry:Expiry,a:ExposureAssumptions,spot=snapshot.spot){
  const days=(expirationMs(expiry.expiry)-snapshot.asof_ms)/86400000;
  if(!finite(spot)||spot<.01||spot>1e8||!finite(a.rate)||!finite(a.yieldRate)||Math.abs(a.rate)>1||Math.abs(a.yieldRate)>1||!['units','contracts'].includes(a.oiUnit)||!['long-all','short-all','calls-long-puts-short'].includes(a.position)||!['reported','manual','premium'].includes(a.volatility)||!(days>=1e-6&&days<=3650))return null;
  const legs=expiry.rows.flatMap(row=>(['call','put'] as const).map(side=>{
    const oi=row[`${side}_oi`];const units=row[(side+'_units') as keyof Strike];const reported=row[`${side}_iv`];
    const vol=optionVolatility(snapshot,expiry,row,side,a);
    if(!validCount(oi)||!finite(vol)||vol<.0001||vol>5||(a.oiUnit==='contracts'&&(!finite(units)||!Number.isSafeInteger(units)||units<=0||units>1000000)))return null;
    const sign=a.position==='short-all'?-1:a.position==='calls-long-puts-short'&&side==='put'?-1:1;
    const weight=oi*(a.oiUnit==='contracts'?units as number:1)*sign;
    if(!Number.isSafeInteger(weight))return null;
    return {strike:row.strike,side,weight,vol,spot,days,rate:a.rate,yieldRate:a.yieldRate};
  }));
  return legs.length&&legs.length<=2000&&legs.every(r=>r!==null)?legs:null;
}
export function exposures(snapshot:ChainSnapshot,expiry:Expiry,a:ExposureAssumptions):ExposureResult{
  const legs=inputs(snapshot,expiry,a);
  if(!legs)return {ok:false,error:'Explicit supported model assumptions, positive remaining time, complete IV and required verified lot sizes are needed. No missing leg is zero-filled.'};
  const rows=new Map<number,ExposureRow>();
  for(const leg of legs){
    const input={right:leg.side,spot:leg.spot,strike:leg.strike,days:leg.days,rate:leg.rate,yieldRate:leg.yieldRate};
    const value=valueEuropeanOption(input,leg.vol);if(!value.ok)return {ok:false,error:value.error};
    const h=.0001,dt=Math.min(.001,leg.days/4);
    const vl=valueEuropeanOption(input,leg.vol-h),vr=valueEuropeanOption(input,leg.vol+h);
    const tl=valueEuropeanOption({...input,days:leg.days-dt},leg.vol),tr=valueEuropeanOption({...input,days:leg.days+dt},leg.vol);
    const vex=vl.ok&&vr.ok?(vr.value.delta-vl.value.delta)/(2*h)*.01*leg.weight*leg.spot:null;
    const cex=tl.ok&&tr.ok?(tl.value.delta-tr.value.delta)/(2*dt)*leg.weight*leg.spot:null;
    const row=rows.get(leg.strike)??{strike:leg.strike,gex:0,dex:0,vex:0,cex:0};
    row.gex+=value.value.gamma*leg.weight*leg.spot*leg.spot*.01;row.dex+=value.value.delta*leg.weight*leg.spot;
    row.vex=row.vex===null||vex===null?null:row.vex+vex;row.cex=row.cex===null||cex===null?null:row.cex+cex;rows.set(leg.strike,row);
  }
  const values=[...rows.values()];
  if(values.some(row=>[row.gex,row.dex,row.vex,row.cex].some(v=>v!==null&&(!finite(v)||Math.abs(v)>Number.MAX_SAFE_INTEGER))))return {ok:false,error:'Exposure magnitude exceeds the supported numerical domain.'};
  const total=(key:'gex'|'dex'|'vex'|'cex')=>values.some(r=>r[key]===null)?null:values.reduce((sum,r)=>sum+r[key]!,0);
  if(['gex','dex','vex','cex'].some(key=>{const v=total(key as 'gex'|'dex'|'vex'|'cex');return v!==null&&(!finite(v)||Math.abs(v)>Number.MAX_SAFE_INTEGER);} ))return {ok:false,error:'Aggregate exposure exceeds the supported numerical domain.'};
  return {ok:true,rows:values,gex:total('gex')!,dex:total('dex')!,vex:total('vex'),cex:total('cex'),days:legs[0].days};
}
export function gammaProfile(snapshot:ChainSnapshot,expiry:Expiry,a:ExposureAssumptions,low:number,high:number){
  if(!finite(low)||!finite(high)||low<.01||high>1e8||low>=high)return null;
  const legs=inputs(snapshot,expiry,a);if(!legs)return null;
  const gamma=(spot:number)=>legs.reduce((sum,leg)=>{
    const years=leg.days/365,d1=(Math.log(spot/leg.strike)+(a.rate-a.yieldRate+leg.vol*leg.vol/2)*years)/(leg.vol*Math.sqrt(years));
    return sum+Math.exp(-a.yieldRate*years)*Math.exp(-d1*d1/2)/Math.sqrt(2*Math.PI)/(spot*leg.vol*Math.sqrt(years))*leg.weight*spot*spot*.01;
  },0);
  const points=Array.from({length:81},(_,i)=>{const spot=low+(high-low)*i/80;return {spot,gex:gamma(spot)};});
  if(points.some(p=>!finite(p.gex)||Math.abs(p.gex)>Number.MAX_SAFE_INTEGER))return null;
  const roots:number[]=[];
  for(let i=1;i<points.length;i++){
    let left=points[i-1].spot,right=points[i].spot,fl=points[i-1].gex,fr=points[i].gex;
    // All-zero or numerically underflowed tails do not establish a gamma flip.
    if(fl===0||fr===0||fl*fr>=0)continue;
    for(let step=0;step<60&&right-left>1e-7*Math.max(1,left);step++){
      const middle=(left+right)/2,fm=gamma(middle);if(fm===0){left=right=middle;break;}
      if((fl<0)===(fm<0)){left=middle;fl=fm;}else{right=middle;fr=fm;}
    }
    roots.push((left+right)/2);
  }
  return {points,roots};
}
