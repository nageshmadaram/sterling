import {comparePcr,type PcrObservation} from './pcrResearchModel';
import {analyzeVisibleChain,indiaMarketDate} from './model';

// Research snapshot bounds, not entry thresholds or a historical archive.
export const PCR_HISTORY_LIMIT=60;
export const PCR_HISTORY_MAX_GAP_MS=180_000;
export const PCR_HISTORY_MAX_LEG_SKEW_MS=30_000;
export type History={frames:PcrObservation[];reason:string};
export const emptyHistory=():History=>({frames:[],reason:'Waiting for a timestamped snapshot'});
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const validTime=(x:unknown):x is number=>finite(x)&&Number.isSafeInteger(x)&&x>0&&x<=8.64e15;
function aligned(o:PcrObservation,now:number){
  if(!validTime(now)||!validTime(o.sourceTime)||o.sourceTime>now||now-o.sourceTime>PCR_HISTORY_MAX_GAP_MS||!o.rows.length)return false;
  return o.rows.every(r=>[r.call,r.put].every(l=>validTime(l.quoteTime)&&l.quoteTime>=o.sourceTime&&l.quoteTime<=now&&
    l.quoteTime-o.sourceTime<=PCR_HISTORY_MAX_LEG_SKEW_MS&&indiaMarketDate(new Date(l.quoteTime))===indiaMarketDate(new Date(o.sourceTime))));
}
function ratio(o:PcrObservation){
  return analyzeVisibleChain(o.rows.map(r=>({strike:r.strike,call:{oi:r.call.oi},put:{oi:r.put.oi}})));
}
function sameScope(a:PcrObservation,b:PcrObservation){
  return a.provider===b.provider&&a.account===b.account&&a.venue===b.venue&&a.underlying===b.underlying&&a.expiry===b.expiry;
}
function sameContracts(a:PcrObservation,b:PcrObservation){
  return a.rows.length===b.rows.length&&a.rows.every((r,i)=>r.strike===b.rows[i].strike&&r.call.symbol===b.rows[i].call.symbol&&r.put.symbol===b.rows[i].put.symbol);
}
export function appendObservation(h:History,o:PcrObservation,now:number):History{
  if(!aligned(o,now)||!ratio(o))return {frames:[],reason:'Snapshot rejected: invalid OI, source time or leg alignment'};
  // A future-dated spot is never admitted to aligned price research even if
  // the broader research adapter tolerated broker clock skew for display.
  if(o.spotTime!=null&&(!validTime(o.spotTime)||o.spotTime>now))o={...o,spotTime:null};
  const last=h.frames[h.frames.length-1];
  if(!last)return {frames:[o],reason:'Baseline captured'};
  if(!sameScope(last,o)||!sameContracts(last,o)||indiaMarketDate(new Date(last.sourceTime))!==indiaMarketDate(new Date(o.sourceTime)))
    return {frames:[o],reason:'Baseline reset: source, contracts or session changed'};
  if(o.sourceTime<last.sourceTime)return {frames:[],reason:'Snapshot rejected: source clock regressed'};
  for(let i=0;i<o.rows.length;i++)for(const side of ['call','put'] as const){
    const a=last.rows[i][side],b=o.rows[i][side];
    if(!validTime(a.quoteTime)||!validTime(b.quoteTime)||b.quoteTime<a.quoteTime||
       (b.quoteTime===a.quoteTime&&(b.oi!==a.oi||b.volume!==a.volume||b.premium!==a.premium))||
       (a.volume!==null&&b.volume!==null&&b.volume<a.volume))
      return {frames:[],reason:'Snapshot rejected: inconsistent leg timestamps or session volume'};
  }
  if(o.sourceTime===last.sourceTime)return h;
  if(o.sourceTime-last.sourceTime>PCR_HISTORY_MAX_GAP_MS)return {frames:[o],reason:'Baseline reset: observation gap'};
  if(!comparePcr(last,o))return {frames:[],reason:'Snapshot rejected: comparison failed'};
  return {frames:[...h.frames,o].slice(-PCR_HISTORY_LIMIT),reason:'Ordered snapshots admitted'};
}
export function premiumOiState(before:{premium:number|null;oi:number},after:{premium:number|null;oi:number}){
  if(!finite(before.premium)||!finite(after.premium)||before.premium<=0||after.premium<=0)return 'Unknown';
  const p=after.premium-before.premium,oi=after.oi-before.oi;
  if(p===0||oi===0)return 'No joint change';
  return (p>0?'Premium up':'Premium down')+' / '+(oi>0?'OI up':'OI down');
}
export function summarizeHistory(h:History){
  const n=h.frames.length;if(n<2)return null;
  const a=h.frames[n-2],b=h.frames[n-1],m=ratio(b),prior=ratio(a),change=comparePcr(a,b);
  if(!m||!prior||!change)return null;
  const dt=(b.sourceTime-a.sourceTime)/60_000;
  const velocity=m.pcr!==null&&prior.pcr!==null&&dt>0?(m.pcr-prior.pcr)/dt:null;
  let acceleration:number|null=null;
  if(n>=3&&velocity!==null){
    const c=h.frames[n-3],old=ratio(c),prevDt=(a.sourceTime-c.sourceTime)/60_000;
    if(old&&old.pcr!==null&&prior.pcr!==null&&prevDt>0)acceleration=(velocity-(prior.pcr-old.pcr)/prevDt)/((prevDt+dt)/2);
  }
  const shift=(x:number|null,y:number|null)=>x===null||y===null?null:x-y;
  // Source-time correlation requires timestamped spot in both frames, aligned
  // to each option leg; older LTP-only spot values cannot qualify.
  const spotAligned=(o:PcrObservation)=>validTime(o.spotTime)&&o.spot!==null&&o.spot>0&&
    o.rows.every(r=>[r.call,r.put].every(l=>validTime(l.quoteTime)&&Math.abs(l.quoteTime-o.spotTime!)<=PCR_HISTORY_MAX_LEG_SKEW_MS))&&
    indiaMarketDate(new Date(o.spotTime))===indiaMarketDate(new Date(o.sourceTime));
  const spotReturn=spotAligned(a)&&spotAligned(b)&&b.spotTime!>a.spotTime!?(b.spot!/a.spot!-1)*100:null;
  let callVolume=0,putVolume=0,volumeValid=true;
  const rows=b.rows.map((r,i)=>{
    const old=a.rows[i];
    for(const side of ['call','put'] as const){
      const x=old[side].volume,y=r[side].volume;
      if(x===null||y===null||y<x)volumeValid=false;
      else if(side==='call')callVolume+=y-x;else putVolume+=y-x;
    }
    return {strike:r.strike,callDelta:r.call.oi-old.call.oi,putDelta:r.put.oi-old.put.oi,
      callState:premiumOiState(old.call,r.call),putState:premiumOiState(old.put,r.put)};
  });
  return {change,velocity:finite(velocity)?velocity:null,acceleration:finite(acceleration)?acceleration:null,
    callWallShift:shift(m.callWall,prior.callWall),putWallShift:shift(m.putWall,prior.putWall),
    intervalVolumePcr:volumeValid&&Number.isSafeInteger(callVolume)&&Number.isSafeInteger(putVolume)&&callVolume>0?putVolume/callVolume:null,
    spotReturn:finite(spotReturn)?spotReturn:null,intervalSeconds:dt*60,rows};
}
