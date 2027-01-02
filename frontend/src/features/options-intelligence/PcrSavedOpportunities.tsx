import {scalpLevels} from './pcrScalpObservation';
import {exitHit} from './PcrLevels';
import {PcrDecisionRow,PcrSignalRow} from './PcrSignalRow';
import {PcrLiveLevels,useObservedLevels} from './PcrLiveLevels';
import {BtstSignal} from './BtstSignal';
import {PcrCompactSignalCard,PcrCardPlanning} from './PcrCompactSignalCard';
import {PcrSignalIntelligence} from './PcrSignalIntelligence';
import {validDecisionCard,type Card} from './PcrAutomaticScan';
import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';
import {PcrLifecycleCard,validLifecycle,type LifecycleResult} from './PcrLifecycle';
import {PcrScalpObservationCard} from './PcrScalpObservationCard';
import type {ScalpSignal} from './pcrScalpObservation';
import {PcrArchiveOutcomeSummary} from './PcrArchiveOutcomeSummary';
import type {ArchiveObservation,Outcome} from './pcrArchiveSummary';
type Strategy='All'|'Scalp'|'Intraday'|'BTST'|'Expiry'|'Dual';
type Asset='All'|'index'|'stock'|'unknown';
type ContinuationRow={id:string;created_ms:number;strategy:'Intraday';subtype:'continuation';instrument_class:'unknown';
 underlying:string;exchange:'NFO'|'BFO';expiry:string;status:'candidate'|'wait';qualified:false;live:false;
 request:Record<string,unknown>;later_snapshot_ids:string[];result:Omit<LifecycleResult,'decision'>};
type ScalpRow=Omit<ContinuationRow,'strategy'|'subtype'|'instrument_class'|'result'> & {
 strategy:'Scalp';subtype:'stock_stream';instrument_class:'stock';
 result:{version:string;qualified:false;live_entry_authorized:false;actual_net_pnl:null;
 status:'candidate'|'wait';reason:string|null;exchange_sequence_verified:false;performance_verified:false;
 signal:ScalpSignal|null;
 replay:null|{qualified:false;status:'completed'|'incomplete'|'missed_entry';reason:string;
 entry_ms:number|null;exit_ms:number|null;entry_debit:number|null;exit_credit:number|null;net_pnl:number|null;
 net_points:number|null;last_mark_net_points:number|null;mfe_points:number|null;mae_points:number|null;missed_entry_quotes:number}};
};
type ContextRow=Omit<ContinuationRow,'strategy'|'subtype'|'result'> & {
 strategy:'Intraday'|'BTST'|'Expiry'|'Dual';subtype:string;
 result:{version:string;qualified:false;live_entry_authorized:false;actual_net_pnl:null;
 status:'candidate'|'wait';reason:string;performance_verified:false;receipt_causality_verified:false;context_authority_verified:false;
 selection:{strike:number|null;side:'call'|'put'|'dual'|null};
 outcome:null|{qualified:false;status:string;reason:string;entry_ms:number|null;exit_ms:number|null;
 entry_debit:number|null;exit_credit:number|null;net_pnl:number|null}};
};
type AutomaticRow=Omit<ContinuationRow,'strategy'|'subtype'|'result'|'instrument_class'> & {
 instrument_class:'index'|'unknown';
 strategy:'Intraday'|'BTST'|'Expiry'|'Dual';subtype:'automatic_observation'|'historical_reconstruction';
 result:{version:'pcr-automatic-history-v1'|'pcr-historical-reconstruction-v1';qualified:false;live_entry_authorized:false;actual_net_pnl:null;
 performance_verified:false;status:'candidate'|'wait';reason:string|null;evaluated_ms:number;card:Card|null};
};
type TransientRow=Omit<ContinuationRow,'strategy'|'subtype'|'instrument_class'|'result'> & {
 strategy:'Scalp';subtype:'transient_decision';instrument_class:'stock';
 result:{version:string;evaluated_ms:number;hit?:'target'|'sl';entry_reference?:number;stop_reference?:number;target_reference?:number;entry_cap:number;quantity:number;qualified:false;
 live_entry_authorized:false;actual_net_pnl:null;performance_verified:false}};
type Row=(TransientRow|ContinuationRow|ScalpRow|ContextRow|AutomaticRow)&{hit?:'target'|'sl';history_ms?:number;history_time_basis?:string};
type Index={account_id:string;rows:Row[];truncated:boolean;coverage:string;qualified_count:number;connected_strategies:string[];market_wide:false;history_days?:number;from_ms?:number;until_ms?:number;strategy?:Strategy;matching_count?:number;next_cursor?:string|null;as_of_ms?:number;archive_count?:number;candidate_count?:number;wait_count?:number;
 history_policy?:string;stored_chain_captures?:number;stored_stream_sessions?:number;stored_chain_receipt_count?:number;archive_record_limit?:number;recovery_status?:'no_chain_or_stream_inputs'|'stored_inputs_require_replay_validation'|'chain_receipt_evidence_missing';view_from_ms?:number;view_until_ms?:number;view_matching?:number;view_candidates?:number;view_wait?:number};
const base='/api/v1/kite/research-workspace/pcr/opportunities';
const id=(s:unknown)=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
function validContinuation(r:ContinuationRow,account:string){
  if(!r||!id(r.id)||!Number.isSafeInteger(r.created_ms)||r.created_ms<=0||r.strategy!=='Intraday'||
      r.subtype!=='continuation'||r.instrument_class!=='unknown'||r.qualified!==false||r.live!==false||
      typeof r.underlying!=='string'||!r.underlying||!['NFO','BFO'].includes(r.exchange)||
      typeof r.expiry!=='string'||!['candidate','wait'].includes(r.status)||!r.request||
      r.request.account_id!==account||r.request.underlying!==r.underlying||r.request.exchange!==r.exchange||
      r.request.expiry!==r.expiry||r.request.mode!=='continuation'||
      !Array.isArray(r.later_snapshot_ids)||r.later_snapshot_ids.length>117||
      !r.later_snapshot_ids.every(id)||new Set(r.later_snapshot_ids).size!==r.later_snapshot_ids.length||
      !r.result||('decision' in r.result))return false;
  if(r.status==='candidate'?!r.result.card:r.result.card!==null)return false;
  return validLifecycle({account_id:account,underlying:r.underlying,exchange:r.exchange,
    request:r.request,later_snapshot_ids:r.later_snapshot_ids,result:{...r.result,decision:undefined}},
    r.request,undefined,r.later_snapshot_ids);
}
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const positive=(v:unknown):v is number=>finite(v)&&v>0;
const stamp=(v:unknown):v is number=>positive(v)&&Number.isSafeInteger(v)&&v<=4102444800000;
const nullable=(v:unknown)=>v===null||finite(v);
function validScalp(r:ScalpRow,account:string){
 const req=r.request,x=r.result,c=req.contract as Record<string,unknown>,sig=x.signal,p=x.replay;
 if(!id(r.id)||!stamp(r.created_ms)||r.subtype!=='stock_stream'||r.instrument_class!=='stock'||
    r.qualified!==false||r.live!==false||r.exchange!=='NFO'||typeof r.underlying!=='string'||!r.underlying||
    typeof r.expiry!=='string'||req.account_id!==account||req.underlying!==r.underlying||
    req.exchange!==r.exchange||req.expiry!==r.expiry||req.mode!=='stock_stream'||req.window_policy!=='first_three_then_later'||
    typeof req.capture_id!=='string'||!/^[a-f0-9]{32}$/.test(req.capture_id)||
    !(req.capture_digest===null||id(req.capture_digest))||!c||c.account!==account||c.provider!=='kite'||
    c.instrument_kind!=='stock_option'||c.venue!=='NFO'||c.underlying!==r.underlying||c.expiry!==r.expiry||
    typeof c.symbol!=='string'||!c.symbol||!positive(c.token)||!Number.isSafeInteger(c.token)||
    !positive(c.lot_size)||!Number.isSafeInteger(c.lot_size)||!positive(c.tick_size)||!['call','put'].includes(String(c.side))||
    !Array.isArray(r.later_snapshot_ids)||r.later_snapshot_ids.length!==0||
    x.version!=='pcr-scalp-archive-outcome-v1'||x.qualified!==false||x.live_entry_authorized!==false||x.actual_net_pnl!==null||
    x.performance_verified!==false||x.exchange_sequence_verified!==false||x.status!==r.status||
    typeof x.reason!=='string'||!['candidate','wait'].includes(x.status)||('decision' in x))return false;
 if(x.status==='wait')return sig===null&&p===null;
 if(!sig||!id(req.capture_digest)||req.recording_state!=='stopped'||!req.rules||
    !stamp(sig.source_ms)||!stamp(sig.callback_ms)||sig.source_ms>sig.callback_ms||
    ![sig.spot,sig.bid,sig.ask,sig.entry_cap,sig.quantity].every(positive)||sig.bid>sig.ask||
    !Number.isSafeInteger(sig.quantity))return false;
 if(p===null)return true;
 if(p.qualified!==false||!['completed','incomplete','missed_entry'].includes(p.status)||typeof p.reason!=='string'||
    ![p.entry_ms,p.exit_ms].every(v=>v===null||stamp(v))||
    ![p.entry_debit,p.exit_credit,p.net_pnl,p.net_points,p.last_mark_net_points,p.mfe_points,p.mae_points].every(nullable)||
    !Number.isSafeInteger(p.missed_entry_quotes)||p.missed_entry_quotes<0||
    (p.entry_ms===null)!==(p.entry_debit===null)||
    (p.entry_ms!==null&&(!positive(p.entry_debit)||p.entry_ms<=sig.callback_ms)))return false;
 return p.status==='completed'?finite(p.net_pnl)&&finite(p.net_points)&&stamp(p.entry_ms)&&stamp(p.exit_ms)&&
    p.exit_ms>p.entry_ms&&positive(p.exit_credit):p.net_pnl===null&&p.net_points===null&&p.exit_ms===null&&p.exit_credit===null;
}
const contextModes:Record<string,string>={continuation:'Intraday',breakout:'Intraday',reversal:'Intraday',btst:'BTST',directional:'Expiry',dual:'Dual',hero_zero:'Expiry'};
function validContext(r:ContextRow,account:string){
 const req=r.request,x=r.result,p=x.outcome,s=x.selection;
 if(!id(r.id)||!stamp(r.created_ms)||r.instrument_class!=='unknown'||r.qualified!==false||r.live!==false||
    !['NFO','BFO'].includes(r.exchange)||typeof r.underlying!=='string'||!r.underlying||typeof r.expiry!=='string'||
    req.account_id!==account||req.underlying!==r.underlying||req.exchange!==r.exchange||req.expiry!==r.expiry||
    typeof req.mode!=='string'||contextModes[req.mode]!==r.strategy||r.subtype!=='context_'+req.mode||
    !stamp(req.start_ms)||!stamp(req.end_ms)||req.end_ms<=req.start_ms||req.end_ms-req.start_ms>8*86400000||
    !Array.isArray(req.decision_ids)||req.decision_ids.length>3||!req.decision_ids.every(id)||
    !Array.isArray(r.later_snapshot_ids)||r.later_snapshot_ids.length>117||!r.later_snapshot_ids.every(id)||
    !Array.isArray(req.receipt_evidence)||!req.rules||
    x.version!=='pcr-contextual-archive-outcome-v1'||x.qualified!==false||x.live_entry_authorized!==false||
    x.actual_net_pnl!==null||x.performance_verified!==false||x.receipt_causality_verified!==false||
    x.context_authority_verified!==false||x.status!==r.status||!['candidate','wait'].includes(x.status)||
    typeof x.reason!=='string'||!s||!(s.strike===null||positive(s.strike))||
    ![null,'call','put','dual'].includes(s.side)||('decision' in x))return false;
 const ids=[...req.decision_ids,...r.later_snapshot_ids];
 if(new Set(ids).size!==ids.length||req.receipt_evidence.length!==ids.length||
    !req.receipt_evidence.every((e,i)=>e&&e.id===ids[i]))return false;
 if(x.status==='wait')return p===null;
 if(!positive(s.strike)||s.side===null||req.decision_ids.length!==3)return false;
 if(p===null)return true;
 if(r.strategy==='Intraday'||p.qualified!==false||!['completed','incomplete','missed_entry'].includes(p.status)||
    typeof p.reason!=='string'||![p.entry_debit,p.exit_credit,p.net_pnl].every(nullable)||
    ![p.entry_ms,p.exit_ms].every(v=>v===null||stamp(v))||
    (p.entry_ms===null)!==(p.entry_debit===null))return false;
 return p.status==='completed'?stamp(p.entry_ms)&&stamp(p.exit_ms)&&p.exit_ms>p.entry_ms&&positive(p.entry_debit)&&positive(p.exit_credit)&&finite(p.net_pnl):
    p.net_pnl===null&&p.exit_ms===null&&p.exit_credit===null;
}
function isAutomatic(r:Row):r is AutomaticRow{return r.subtype==='automatic_observation'||r.subtype==='historical_reconstruction';}
function validAutomatic(r:AutomaticRow,account:string){
 const req=r.request,x=r.result;
 const modes:Record<string,string>={...contextModes,context_continuation:'Intraday'};
 const reconstructed=r.subtype==='historical_reconstruction';
 const ids=req.decision_ids,receipts=req.receipt_evidence;
 const provenance=reconstructed?req.mode==='continuation'&&req.policy==='current_approved_rules_retroactive_nonoverlapping_v1'&&
   id(req.reconstruction_id)&&!!req.rules&&typeof req.rules==='object'&&Array.isArray(ids)&&ids.length===3&&ids.every(id)&&new Set(ids).size===3&&
   (req.forward_method==='futures'?id(req.curve_id)&&!ids.includes(req.curve_id):req.forward_method==='parity'&&req.curve_id===null)&&
   Array.isArray(receipts)&&receipts.length===(req.curve_id?4:3)&&receipts.every((e,i)=>e&&e.id===(i<3?ids[i]:req.curve_id)&&
     stamp(e.receipt?.requested_ms)&&stamp(e.receipt?.payload_available_ms)&&stamp(e.receipt?.ready_ms)&&stamp(e.receipt?.persisted_ms)&&
     e.receipt.requested_ms<=e.receipt.payload_available_ms&&e.receipt.payload_available_ms<=e.receipt.ready_ms&&
     e.receipt.ready_ms<=x.evaluated_ms&&e.receipt.ready_ms<=e.receipt.persisted_ms&&e.receipt.persisted_ms<=r.created_ms)
   :typeof req.job_id==='string'&&/^[a-f0-9]{32}$/.test(req.job_id)&&typeof req.evaluation_ordinal==='number'&&
     Number.isSafeInteger(req.evaluation_ordinal)&&req.evaluation_ordinal>0&&req.evaluation_ordinal<=1024;
 return provenance&&id(r.id)&&stamp(r.created_ms)&&(r.instrument_class==='unknown'||(r.instrument_class==='index'&&!reconstructed&&['Expiry','BTST','Dual'].includes(r.strategy)&&((r.exchange==='NFO'&&r.underlying==='NIFTY')||(r.exchange==='BFO'&&r.underlying==='SENSEX'))))&&r.qualified===false&&r.live===false&&
   typeof r.underlying==='string'&&r.underlying.length>0&&['NFO','BFO'].includes(r.exchange)&&/^\d{4}-\d{2}-\d{2}$/.test(r.expiry)&&
   req.account_id===account&&req.underlying===r.underlying&&req.exchange===r.exchange&&req.expiry===r.expiry&&
   typeof req.mode==='string'&&modes[req.mode]===r.strategy&&id(req.plan_sha256)&&
   req.observations===3&&Array.isArray(r.later_snapshot_ids)&&r.later_snapshot_ids.length===0&&
   x.version===(reconstructed?'pcr-historical-reconstruction-v1':'pcr-automatic-history-v1')&&x.qualified===false&&x.live_entry_authorized===false&&x.actual_net_pnl===null&&x.performance_verified===false&&
   x.status===r.status&&stamp(x.evaluated_ms)&&x.evaluated_ms<=r.created_ms&&
   (x.reason===null||typeof x.reason==='string')&&
   (r.status==='wait'?x.card===null:r.status==='candidate'&&validDecisionCard(x.card,{underlying:r.underlying,exchange:r.exchange,expiry:r.expiry,mode:req.mode,evaluated_ms:x.evaluated_ms}));
}
function AutomaticCard({row,comfy}:{row:AutomaticRow;comfy:boolean}){
 const c=row.result.card;
 if(c?.mode==='btst')return <BtstSignal card={c}/>;
 return <PcrCompactSignalCard underlying={row.underlying} expiry={row.expiry} strike={c?.strike??null} side={c?.side??null}
   horizon={row.strategy==='BTST'?'BTST':row.strategy==='Dual'?'DU':row.strategy==='Expiry'?'EX':'IN'}
   timestamp={c?.signal_ms??row.result.evaluated_ms} premium={c?.ltp??null} change={c?c.ltp-c.entry_reference:null}
   status={row.subtype==='historical_reconstruction'?'Reconstructed research · '+(c?'Candidate':'WAIT'):'Historical · '+(c?'Recorded research':'WAIT')} className={comfy?'pcr-lifecycle-comfy':''}>
   <PcrCardPlanning stop={c?.mode==='btst'?null:c?.planning?.stop_reference} entry={c?.entry_reference} target={c?.planning?.target_reference} observed={c?.ltp} pair={c?.side==='dual'}/>
   <PcrSignalIntelligence card={c}/><p>{row.result.reason}</p><p>{row.subtype==='historical_reconstruction'?'Retrospective current-rule decision from saved receipts; not an original recorded signal. No actual fill or verified performance.':'Saved at evaluation time. No replay, actual fill, or current entry authorization.'}</p>
 </PcrCompactSignalCard>;
}
function isTransient(r:Row):r is TransientRow{return r.subtype==='transient_decision';}
function isContext(r:Row):r is ContextRow{return r.subtype.startsWith('context_');}
function validRow(r:Row,account:string){
 if(!r||typeof r.subtype!=='string')return false;
 if(isTransient(r)){
  const x=r.result,q=r.request;
  return id(r.id)&&stamp(r.created_ms)&&r.strategy==='Scalp'&&r.instrument_class==='stock'&&r.exchange==='NFO'&&
   r.status==='candidate'&&r.live===false&&r.qualified===false&&typeof r.underlying==='string'&&!!r.underlying&&
   /^\d{4}-\d{2}-\d{2}$/.test(r.expiry)&&q?.account_id===account&&typeof q.symbol==='string'&&
   (q.side==='call'||q.side==='put')&&typeof q.strike==='number'&&q.strike>0&&Array.isArray(r.later_snapshot_ids)&&!r.later_snapshot_ids.length&&
   x?.version==='pcr-transient-decision-v1'&&stamp(x.evaluated_ms)&&x.evaluated_ms<=r.created_ms&&
   Number.isFinite(x.entry_cap)&&x.entry_cap>0&&Number.isSafeInteger(x.quantity)&&x.quantity>0&&
   x.qualified===false&&x.live_entry_authorized===false&&x.actual_net_pnl===null&&x.performance_verified===false;
 }
 if(isAutomatic(r))return validAutomatic(r,account);
 if(isContext(r))return validContext(r,account);
 return r.strategy==='Scalp'?validScalp(r,account):r.strategy==='Intraday'&&validContinuation(r,account);
}
function ContextCard({row,comfy}:{row:ContextRow;comfy:boolean}){
 const r=row.result,s=r.selection,p=r.outcome;
 const fmt=(n:number|null|undefined)=>n==null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:2});
 return <PcrCompactSignalCard underlying={row.underlying} expiry={row.expiry} strike={s.strike} side={s.side}
   horizon={row.strategy==='BTST'?'BTST':row.strategy==='Dual'?'DU':row.strategy==='Expiry'?'EX':'IN'}
   timestamp={null} premium={null} change={null} status={'Historical · '+(row.status==='wait'?'WAIT':p?.status??'Decision only')}
   className={comfy?'pcr-lifecycle-comfy':''}>
   <PcrCardPlanning stop={null} entry={null} target={null} observed={null}/>
   <PcrSignalIntelligence card={null}/>
   <p>Quote, entry reference and intelligence context unavailable in this legacy archive. Saved at {new Date(row.created_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST.</p>
   <p>{r.reason}</p><dl><div><dt>Hypothetical entry debit / exit credit (₹)</dt><dd>{fmt(p?.entry_debit)} / {fmt(p?.exit_credit)}</dd></div>
   <div><dt>Sampled net P&amp;L (₹)</dt><dd>{fmt(p?.net_pnl)}</dd></div><div><dt>Actual P&amp;L</dt><dd>Unavailable</dd></div></dl>
   <p>Trusted context interface only; provider authority and receipt causality unverified. No live or qualified signal.</p>
 </PcrCompactSignalCard>;
}
function ScalpCard({row,comfy}:{row:ScalpRow;comfy:boolean}){
 const c=row.request.contract as Record<string,unknown>,s=row.result.signal,p=row.result.replay;
 const fmt=(n:number|null|undefined)=>n==null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:2});
 return <PcrScalpObservationCard underlying={row.underlying} symbol={String(c.symbol)} expiry={row.expiry} side={c.side==='call'?'call':'put'}
  signal={s} statusText={(row.status==='wait'?'WAIT':p?.status??'Incomplete')+' · Historical'} comfy={comfy}>
   <p>{row.result.reason}</p><dl>
     <div><dt>Decision bid / ask</dt><dd>{fmt(s?.bid)} / {fmt(s?.ask)}</dd></div>
     <div><dt>Hypothetical entry debit / exit credit (₹)</dt><dd>{fmt(p?.entry_debit)} / {fmt(p?.exit_credit)}</dd></div>
     <div><dt>Sampled net P&amp;L (₹)</dt><dd>{fmt(p?.net_pnl)}</dd></div>
     <div><dt>Net premium points</dt><dd>{fmt(p?.net_points)}</dd></div>
     <div><dt>Last mark / MFE / MAE (points)</dt><dd>{fmt(p?.last_mark_net_points)} / {fmt(p?.mfe_points)} / {fmt(p?.mae_points)}</dd></div>
     <div><dt>Actual P&amp;L</dt><dd>Unavailable</dd></div>
   </dl><p>Archived callback research under the saved rule specification, not current prices or an original live signal. PCR context, packet completeness and performance unverified.</p>
 </PcrScalpObservationCard>;
}
export function validOpportunityIndex(x:Index,account:string){
  try{return x.account_id===account&&x.market_wide===false&&x.qualified_count===0&&
    x.coverage==='saved_historical_results_only'&&typeof x.truncated==='boolean'&&
    Array.isArray(x.connected_strategies)&&x.connected_strategies.length===5&&['Intraday','Scalp','BTST','Expiry','Dual'].every(k=>x.connected_strategies.includes(k))&&
    Array.isArray(x.rows)&&x.rows.length<=50&&x.rows.every(r=>validRow(r,account))&&new Set(x.rows.map(r=>r.id)).size===x.rows.length;
  }catch{return false;}
}
function archiveObservation(r:Row):ArchiveObservation{
 const base={id:r.id,horizon:r.strategy};
 if(r.status==='wait')return {...base,outcome:'wait',sampledNet:null};
 if(isTransient(r)||isAutomatic(r))return {...base,outcome:'decision_only',sampledNet:null};
 if(isContext(r)||r.strategy==='Scalp'){
  const p=isContext(r)?r.result.outcome:r.result.replay;
  if(p?.status==='completed'&&typeof p.net_pnl==='number')return {...base,outcome:'completed',sampledNet:p.net_pnl};
  const outcome:Outcome=p?.status==='missed_entry'?'missed_entry':p?.status==='incomplete'?'incomplete':'decision_only';
  return {...base,outcome,sampledNet:null};
 }
 const x=r.result;
 if(x.sampled_state==='sampled_closed'&&typeof x.sampled_net_pnl==='number')return {...base,outcome:'completed',sampledNet:x.sampled_net_pnl};
 return {...base,outcome:x.setup_state==='MISSED'?'missed_entry':x.sampled_state==='incomplete'?'incomplete':'decision_only',sampledNet:null};
}
export function filterOpportunities(rows:Row[],strategy:Strategy,asset:Asset,includeWait:boolean){
 return rows.filter(r=>(strategy==='All'||r.strategy===strategy)&&(asset==='All'||r.instrument_class===asset)&&(includeWait||r.status!=='wait'));
}

function scalpSymbol(r:Row){
 if(isTransient(r))return String(r.request.symbol);
 if(!isAutomatic(r)&&!isContext(r)&&r.strategy==='Scalp')return String((r.request.contract as Record<string,unknown>).symbol);
 return '';
}
function SavedSignal({row:r}:{row:Row}){
 const signalData=!isAutomatic(r)&&!isTransient(r)&&!isContext(r)&&r.strategy==='Scalp'?r.result.signal:null;
 const levels=scalpLevels(signalData);
 const live=useObservedLevels(r.exchange,scalpSymbol(r),signalData?.callback_ms??r.created_ms,
   levels.stop&&levels.target?{stop_reference:levels.stop,target_reference:levels.target}:null);
 const common={mode:r.strategy,expiry:r.expiry,state:'Saved research',historical:true};
 if(isAutomatic(r))return r.result.card?<PcrDecisionRow hit={r.hit} card={r.result.card} reconstructed={r.subtype==='historical_reconstruction'}/>:null;
 if(isTransient(r))return <PcrSignalRow {...common} contract={String(r.request.symbol)} historical={false} ltp={live.price} hit={r.result.hit} entry={r.result.entry_reference} stop={r.result.stop_reference} target={r.result.target_reference} cap={r.result.entry_cap} quantity={r.result.quantity} time={r.result.evaluated_ms}/>;
 if(isContext(r)){
  const {strike,side}=r.result.selection;
  return <PcrSignalRow {...common} contract={[r.underlying,strike,side==='dual'?'CE + PE':side==='call'?'CE':side==='put'?'PE':''].join(' ')}
    hit={exitHit(r.result.outcome)} state="Historical · Entry unavailable"/>;
 }
 if(r.strategy==='Scalp'){
  const signal=r.result.signal;
  return <PcrSignalRow {...common} contract={String((r.request.contract as Record<string,unknown>).symbol)}
    ltp={live.price} historical={false} hit={exitHit(r.result.replay)} state={'Replay · '+(r.result.replay?.status??'Incomplete')} time={signal?.callback_ms}
    {...scalpLevels(signal)} cap={signal?.entry_cap} quantity={signal?.quantity}/>;
 }
 const c=r.result.card;
 return c?<PcrSignalRow {...common} contract={c.symbol} time={c.signal_ms} state={r.result.setup_state==='RESEARCH_CANDIDATE'?'Saved research':r.result.setup_state==='MISSED'?'Missed':'Invalidated'}
   ltp={c.ltp} hit={exitHit({...r.result,status:r.result.sampled_state})} entry={c.entry_reference} cap={c.max_entry} quantity={c.quantity} stop={c.stop_reference} target={c.target_reference}/>:null;
}

export function PcrSavedOpportunities({account,strategy,compact=false,live=false,autoLoad=false,refreshRevision=0,historyDays}:{account:string;strategy:Strategy;compact?:boolean;live?:boolean;autoLoad?:boolean;refreshRevision?:number;historyDays?:7|15}){
  const [index,setIndex]=useState<Index|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [recoveryMessage,setRecoveryMessage]=useState(''),[recovering,setRecovering]=useState(false);
  const [newHistory,setNewHistory]=useState(false);const lastRevision=useRef(refreshRevision);
  const [asset,setAsset]=useState<Asset>('All'),[wait,setWait]=useState(false),[comfy,setComfy]=useState(false);
  const lock=useRef(false),pending=useRef(false),alive=useRef(true);
  const binding=account+':'+(historyDays?strategy:'all-archive'),scope=useRef(binding),latestLoad=useRef<()=>void>(()=>{});scope.current=binding;
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  async function load(mode:'refresh'|'more'|'earlier'='refresh'){
    if(lock.current){if(mode==='refresh')pending.current=true;return;}
    const previous=mode==='refresh'?null:index;
    if(mode!=='refresh'&&(!historyDays||!previous||
      (mode==='more'?!previous.next_cursor:!!previous.next_cursor)))return;
    const requestedScope=binding;lock.current=true;setBusy(true);if(!previous){setIndex(null);setNewHistory(false);}setError('');
    try{
      const query=new URLSearchParams({account_id:account});
      const days=mode==='earlier'?7:mode==='more'?previous!.history_days:historyDays;
      const until=mode==='earlier'?previous!.from_ms:mode==='more'?previous!.until_ms:undefined;
      if(historyDays){
        query.set('strategy',strategy);query.set('days',String(days));
        if(previous?.as_of_ms)query.set('as_of_ms',String(previous.as_of_ms));
        if(until!==undefined)query.set('until_ms',String(until));
        if(mode==='more')query.set('cursor',previous!.next_cursor!);
      }
      const x=await api.get<Index>(base+(historyDays?'/history':'')+'?'+query);
      if(!validOpportunityIndex(x,account))throw new Error('Saved opportunity scope or evidence not verified');
      if(historyDays){
        const count=(n:unknown):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0&&n<=4096;
        if(!(x.history_days===days&&stamp(x.from_ms)&&stamp(x.until_ms)&&stamp(x.as_of_ms)&&
          x.until_ms-x.from_ms===days!*86400000&&(until===undefined||x.until_ms===until)&&
          (!previous||x.as_of_ms===previous.as_of_ms)&&x.strategy===strategy&&
          count(x.archive_count)&&count(x.matching_count)&&count(x.candidate_count)&&count(x.wait_count)&&
          x.candidate_count+x.wait_count===x.matching_count&&x.matching_count<=x.archive_count&&x.matching_count>=x.rows.length&&
          x.history_policy==='observed_signal_time_else_explicit_saved_time_no_backfill'&&
          (x.next_cursor===null||typeof x.next_cursor==='string'&&/^[0-9]{1,16}:[a-f0-9]{64}$/.test(x.next_cursor))&&
          x.truncated===(x.next_cursor!==null)&&x.rows.every(r=>stamp(r.history_ms)&&r.history_ms>=x.from_ms!&&r.history_ms<x.until_ms!&&
            r.created_ms<=x.as_of_ms!&&(strategy==='All'||r.strategy===strategy)&&(r.subtype==='historical_reconstruction'?r.history_time_basis==='reconstructed_decision_time':['signal_observation','saved_at_only'].includes(r.history_time_basis??'')))&&
          (!x.next_cursor||x.rows.length===50&&x.next_cursor===x.rows[49].history_ms+':'+x.rows[49].id))||
          previous&&(x.archive_count!==previous.archive_count||(()=>{const known=new Set(previous.rows.map(old=>old.id));return x.rows.some(r=>known.has(r.id));})())||
          mode==='more'&&(x.matching_count!==previous!.matching_count||x.candidate_count!==previous!.candidate_count||x.wait_count!==previous!.wait_count))
          throw new Error('History window or pagination not verified');
        const same=mode==='more';
        const next={...x,rows:previous?[...previous.rows,...x.rows]:x.rows,
          view_from_ms:x.from_ms,view_until_ms:previous?.view_until_ms??x.until_ms,
          view_matching:(previous?.view_matching??0)+(same?0:x.matching_count!),
          view_candidates:(previous?.view_candidates??0)+(same?0:x.candidate_count!),
          view_wait:(previous?.view_wait??0)+(same?0:x.wait_count!)};
        if(next.rows.length>next.view_matching||next.view_matching>x.archive_count!||
          (!x.next_cursor&&next.rows.length!==next.view_matching))throw new Error('Historical archive coverage inconsistent');
        if(alive.current&&scope.current===requestedScope)setIndex(next);
      }else if(alive.current&&scope.current===requestedScope)setIndex(x);
    }catch(e){if(alive.current&&scope.current===requestedScope)setError(e instanceof Error?e.message:'Saved opportunity archive unavailable');}
    finally{lock.current=false;if(alive.current){setBusy(false);if(pending.current){pending.current=false;latestLoad.current();}}}
  }
  async function recover(){
    if(!index||busy||recovering||lock.current)return;
    const requestedScope=binding;setRecovering(true);setRecoveryMessage('');setError('');
    try{
      const result=await api.post<{account_id:string;policy:string;from_ms:number;until_ms:number;retained_decisions:number;candidates:number;wait:number;skipped_windows:number;windows:number;unpaired_captures:number;live_entry_authorized:false;performance_verified:false}>(base+'/recover',
        {account_id:account,from_ms:index.from_ms,until_ms:index.until_ms});
      if(result.account_id!==account||result.policy!=='current_approved_rules_retroactive_nonoverlapping_v1'||
         result.from_ms!==index.from_ms||result.until_ms!==index.until_ms||result.live_entry_authorized!==false||result.performance_verified!==false||
         ![result.retained_decisions,result.candidates,result.wait,result.skipped_windows,result.windows,result.unpaired_captures].every(n=>Number.isSafeInteger(n)&&n>=0)||
         result.candidates+result.wait!==result.retained_decisions||result.skipped_windows+result.retained_decisions!==result.windows)
         throw Error('Recovery response scope or evidence not verified');
      if(alive.current&&scope.current===requestedScope){setRecoveryMessage(result.retained_decisions+' retrospective decisions retained ('+result.candidates+' candidates, '+result.wait+' WAIT); '+result.skipped_windows+' windows skipped for missing or invalid evidence. Refresh history to include them.');setNewHistory(result.retained_decisions>0);}
    }catch(e){if(alive.current&&scope.current===requestedScope)setError(e instanceof Error?e.message:'Historical recovery unavailable');}
    finally{if(alive.current)setRecovering(false);}
  }
  async function recoverScalp(){
    if(!index||busy||recovering||lock.current)return;
    const requestedScope=binding;setRecovering(true);setRecoveryMessage('');setError('');
    try{
      const x=await api.post<{account_id:string;policy:string;from_ms:number;until_ms:number;input_sessions:number;previously_published:number;skipped_sessions:number;eligible_sessions:number;completed_sessions:number;remaining_sessions:number;retained_decisions:number;candidates:number;wait:number;live_entry_authorized:false;performance_verified:false}>(base+'/recover-scalp',
        {account_id:account,from_ms:index.from_ms,until_ms:index.until_ms});
      if(x.account_id!==account||x.policy!=='owned_stopped_stream_current_rules_v1'||x.from_ms!==index.from_ms||x.until_ms!==index.until_ms||
        x.live_entry_authorized!==false||x.performance_verified!==false||
        ![x.input_sessions,x.previously_published,x.skipped_sessions,x.eligible_sessions,x.completed_sessions,x.remaining_sessions,x.retained_decisions,x.candidates,x.wait].every(n=>Number.isSafeInteger(n)&&n>=0)||
        x.input_sessions!==x.previously_published+x.skipped_sessions+x.eligible_sessions||x.eligible_sessions!==x.completed_sessions+x.remaining_sessions||
        x.completed_sessions>8||x.retained_decisions>x.completed_sessions*32||x.retained_decisions<x.completed_sessions||
        x.retained_decisions!==x.candidates+x.wait)throw Error('Scalp recovery response scope or evidence not verified');
      if(alive.current&&scope.current===requestedScope){setRecoveryMessage(x.retained_decisions+' scalp research decisions retained ('+x.candidates+' candidates, '+x.wait+' WAIT); '+x.previously_published+' sessions already published, '+x.skipped_sessions+' skipped, '+x.remaining_sessions+' eligible sessions remaining. Refresh to include new results.');setNewHistory(x.retained_decisions>0);}
    }catch(e){if(alive.current&&scope.current===requestedScope)setError(e instanceof Error?e.message:'Stored stream recovery unavailable');}
    finally{if(alive.current)setRecovering(false);}
  }
  latestLoad.current=()=>{void load();};
  useEffect(()=>{setIndex(null);setNewHistory(false);setRecoveryMessage('');if(autoLoad)void load();},[account,autoLoad,historyDays,historyDays?strategy:null]);
  useEffect(()=>{
    if(lastRevision.current===refreshRevision)return;
    lastRevision.current=refreshRevision;
    if(!autoLoad)return;
    // Keep older windows and multi-page browsing stable; explicit Refresh starts a new snapshot.
    if(historyDays&&index&&((index.view_until_ms!-index.view_from_ms!)>historyDays*86400000||index.rows.length>50)){setNewHistory(true);return;}
    if(historyDays&&busy){setNewHistory(true);return;}
    void load();
  },[refreshRevision,autoLoad]);
  const simple=!!historyDays&&(compact||strategy==="BTST");
  const rows=filterOpportunities(index?.rows??[],strategy,asset,wait);
  const today=Math.floor((Date.now()+19800000)/86400000);
  const symbols=live&&simple?rows.flatMap(r=>{
   const c=isAutomatic(r)?r.result.card:null;
   if(Math.floor(((c?.signal_ms??r.history_ms??r.created_ms)+19800000)/86400000)!==today||r.subtype==='historical_reconstruction')return [];
   const symbol=c?.symbol??scalpSymbol(r);
   return symbol?symbol.split(' + ').map(s=>r.exchange+':'+s):[];
  }):[];
  const day=(r:Row)=>new Date(r.history_ms??r.created_ms).toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',year:'numeric'});
  return <section className={historyDays?'pcr-history':'pcr-coverage'} aria-label="Saved historical opportunities">
    <div className={historyDays?'pcr-history-toolbar':undefined}><h4>{simple?(strategy==='All'?'Saved signals':strategy)+' · '+(index?.view_until_ms&&index.view_from_ms?Math.round((index.view_until_ms-index.view_from_ms)/86400000):historyDays)+' days':historyDays?'Historical signals · last '+historyDays+' days':'Saved historical opportunities'}</h4>
    <button type="button" aria-label={historyDays?'Refresh history':undefined} disabled={busy} onClick={()=>void load()}>{historyDays?'Refresh':index?'Refresh saved opportunities':'Load saved opportunities'}</button></div>
    {!historyDays&&<p>Account archive, not live signals. All research horizon publication adapters exist; contextual and scalp adapters still require trusted provider authorization. Instrument class is unknown unless enrolled stock metadata is available.</p>}
    {historyDays&&busy&&<p role="status">Loading recorded signals…</p>}
    {historyDays&&newHistory&&<p role="status">New saved evaluations available. Refresh to start a new 15/7-day history snapshot.</p>}
    {!simple&&historyDays&&index&&<div className="pcr-history-range"><p>{new Date(index.view_from_ms!).toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata'})} – {new Date(index.view_until_ms!-1).toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata'})} IST · {index.view_candidates} candidates · {index.view_wait} WAIT · {index.rows.length}/{index.view_matching} loaded</p><small>{index.archive_count===0?'No saved evaluations exist for this account.': 'Only saved evaluations or explicitly reconstructed research; absent dates do not prove that no opportunity occurred.'}</small>{typeof index.stored_chain_captures==='number'&&typeof index.stored_stream_sessions==='number'&&<small>Most recently requested period, all horizons: {index.stored_chain_captures} stored chain observations · {index.stored_stream_sessions} stream recording manifests. These counts describe archived inputs, not replayable or complete market coverage.</small>}{typeof index.stored_chain_receipt_count==='number'&&<small>{index.stored_chain_receipt_count} chain observations with chronological saved receipts. {index.recovery_status==='no_chain_or_stream_inputs'?'No stored inputs to recover from in this period.':index.recovery_status==='chain_receipt_evidence_missing'?'Chain receipt evidence missing; no receipt-aware reconstruction.':'Stored inputs require replay validation before historical reconstruction.'} {index.archive_count}/{index.archive_record_limit??4096} account result slots used.</small>}</div>}
    {!simple&&historyDays&&index&&(strategy==='All'||strategy==='Intraday')&&typeof index.stored_chain_receipt_count==='number'&&index.stored_chain_receipt_count>=3&&<><button type="button" disabled={busy||recovering} onClick={()=>void recover()}>{recovering?'Recovering saved inputs…':'Recover continuation from saved inputs'}</button><small>Current approved continuation rules only; retrospective results are labeled separately.</small></>}
    {!simple&&historyDays&&index&&(strategy==='All'||strategy==='Scalp')&&typeof index.stored_stream_sessions==='number'&&index.stored_stream_sessions>0&&<><button type="button" disabled={busy||recovering} onClick={()=>void recoverScalp()}>{recovering?'Recovering saved inputs…':'Recover stored scalp research'}</button><small>Normally stopped owned recordings under current approved contract rules only. No original live-signal or new broker-data claim.</small></>}
    {recoveryMessage&&<p role="status">{recoveryMessage}</p>}
    {error&&<p role="alert">{error}</p>}
    {index&&<>
      {!simple&&(!historyDays||index.rows.length>0)&&<details className="pcr-history-options" open={!historyDays}><summary>History filters and details</summary><nav aria-label="Saved opportunity instrument class">
        {([['All','All instruments'],['index','Indices'],['stock','Stocks'],['unknown','Unknown class']] as const).map(([v,label])=><button key={v} type="button" aria-pressed={asset===v} onClick={()=>setAsset(v)}>{label}</button>)}
      </nav>
      {historyDays?<details><summary>Outcome coverage</summary><PcrArchiveOutcomeSummary rows={filterOpportunities(index.rows,strategy,asset,true).map(archiveObservation)} truncated={index.truncated} selected={strategy}/></details>:<PcrArchiveOutcomeSummary rows={filterOpportunities(index.rows,strategy,asset,true).map(archiveObservation)} truncated={index.truncated} selected={strategy}/>}
      <label><input type="checkbox" checked={wait} onChange={e=>setWait(e.target.checked)}/> Include WAIT</label>
      <button type="button" aria-pressed={comfy} onClick={()=>setComfy(v=>!v)}>{comfy?'Compact':'Comfy'} view</button>
      <p role="status">{rows.length} matching / {index.rows.length} loaded{historyDays?'':' · 0 qualified'}{index.truncated?(historyDays?' · More history available':' · Latest 50 saved results only'):''}</p>
      {strategy!=='All'&&!index.connected_strategies.includes(strategy)&&<p>{strategy} publication adapter not connected.</p>}
      </details>}
      {simple&&!rows.length&&!index.next_cursor&&strategy!=='Intraday'&&strategy!=='All'&&<p>No saved {strategy} signals.</p>}
      {!simple&&!rows.length&&<div className="pcr-feed-empty"><p>{historyDays?(index.view_wait!>0&&index.view_candidates===0?'Only WAIT evaluations in this date range. Enable Include WAIT to inspect them.':'No recorded signals match this date range and filters.'):'No matching saved research outcomes.'}</p>{historyDays&&<small>Only saved observations and explicitly reconstructed research appear here. Missing inputs cannot be reconstructed.</small>}</div>}
      {!simple&&historyDays&&index.next_cursor&&<button type="button" disabled={busy} onClick={()=>void load('more')}>Load more results in this period</button>}
      {!simple&&historyDays&&!index.next_cursor&&<button type="button" disabled={busy} onClick={()=>void load('earlier')}>Load earlier 7 days</button>}
      <PcrLiveLevels symbols={symbols}><div className="pcr-card-grid">{rows.map((r,i)=><div key={r.id}>
        {historyDays&&(!i||day(rows[i-1])!==day(r))&&<h4>{day(r)}</h4>}
        {!simple&&historyDays&&r.history_ms&&<p>{r.history_time_basis==='saved_at_only'?'Saved time (original signal time unavailable)':r.history_time_basis==='reconstructed_decision_time'?'Reconstructed decision time':'Signal observation'}: {new Date(r.history_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
        {simple?<SavedSignal row={r}/>:isTransient(r)?<PcrCompactSignalCard underlying={r.underlying} expiry={r.expiry}
          strike={Number(r.request.strike)} side={r.request.side==='call'?'call':'put'} horizon="SC"
          timestamp={r.result.evaluated_ms} premium={null} change={null} status="Recorded research">
          <p>{String(r.request.symbol)} · Entry cap ₹{r.result.entry_cap.toFixed(2)} · Qty {r.result.quantity}</p>
        </PcrCompactSignalCard>:isAutomatic(r)?<AutomaticCard row={r} comfy={comfy}/>:isContext(r)?<ContextCard row={r} comfy={comfy}/>:r.strategy==='Scalp'?<ScalpCard row={r} comfy={comfy}/>:<PcrLifecycleCard result={{...r.result,decision:undefined}} comfy={comfy}/>}
        {!simple&&r.strategy!=='BTST'&&<details><summary>Saved research provenance · {r.id.slice(0,12)}</summary><p>{r.underlying} · {r.exchange} · {r.expiry} · {r.instrument_class==='stock'?'Enrolled stock option':r.instrument_class==='index'?'Index':'Unknown instrument class'}</p>
        <pre>{JSON.stringify({identity:r.id,request:r.request,later_snapshot_ids:r.later_snapshot_ids},null,2)}</pre></details>}
      </div>)}</div></PcrLiveLevels>
      {simple&&<button type="button" disabled={busy} onClick={()=>void load(index.next_cursor?'more':'earlier')}>{index.next_cursor?'Load more':'Older signals'}</button>}
    </>}
  </section>;
}
