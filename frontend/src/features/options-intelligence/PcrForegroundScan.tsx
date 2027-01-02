import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';
import type {ReplayScope} from './PcrReplay';
import {explicitNumber} from './pcrReplaySelection';
import {strikeFields,continuationFields,istInstant} from './PcrStrikeComparison';
import {CurrentLifecycleCard,validCurrentLifecycle,type CurrentLifecycle} from './PcrCurrentLifecycle';
import {PlanningReferences,validPlanning,type PlanningLevels} from './PcrPlanningReferences';

const base='/api/v1/kite/research-workspace/pcr';
const fields=[...strikeFields,...continuationFields,['scenario_seconds','Scenario horizon (seconds)',1,600,true] as const];
type Mode='continuation'|'context_continuation'|'breakout'|'reversal'|'directional'|'dual'|'hero_zero'|'btst';
const contextual=(m:Mode)=>m==='context_continuation'||m==='breakout'||m==='reversal';
const expiryMode=(m:Mode)=>m==='directional'||m==='dual'||m==='hero_zero';
const contextFields=[
 ['context_min_relative_volume','Minimum relative cash volume',.000001,1000,false],
 ['context_min_directional_breadth','Minimum directional F&O stock breadth',.5,1,false],
 ['context_min_wall_reduction','Minimum opposing OI reduction fraction',.000001,1,false],
 ['context_breakout_buffer_bps','Opening range buffer (bps)',0,1000,false],
] as const;
const expiryFields=[
 ['expiry_stop_rupees','Assumed net stop (₹; research only)',.000001,1e9,false],
 ['expiry_min_minutes','Minimum minutes to expiry',.000001,1440,false],
 ['expiry_max_minutes','Maximum minutes to expiry',.000001,1440,false],
 ['expiry_min_wall_reduction','Minimum expiry wall reduction fraction',.000001,1,false],
 ['expiry_min_gamma','Minimum forward gamma',.000001,1e9,false],
 ['expiry_max_theta_cost','Maximum daily theta cost (₹)',.000001,1e9,false],
 ['expiry_max_hero_premium','Maximum Hero Zero premium (points)',.000001,1e9,false],
] as const;
const lifecycleFields=[
 ['min_entry_delay_ms','Minimum later entry delay (ms)',1,180000,true],
 ['max_entry_delay_ms','Maximum entry window (ms)',1,180000,true],
 ['max_gap_ms','Maximum observation gap (ms)',1,180000,true],
 ['max_hold_ms','Maximum sampled hold (ms)',1,600000,true],
 ['stop_rupees','Net stop reference (₹)',.000001,1e9,false],
 ['trail_activation_rupees','Trailing activation (₹)',.000001,1e9,false],
 ['trail_distance_rupees','Trailing distance (₹)',.000001,1e9,false],
] as const;
const btstFields=[
 ['min_close_location','Minimum directional closing location',.5,1,false],
 ['min_breadth','Minimum directional reviewed basket breadth',.5,1,false],
 ['max_calendar_nights','Maximum calendar nights',1,7,true],
] as const;
type BtstEvidence={next_session:string;exit_start_ms:number;exit_cutoff_ms:number;
 reference_future:string;reference_price:number;reference_vwap:number;market_count:number;sector_count:number;
 event_evidence_id:string;membership_evidence_id:string;event_coverage_through_ms:number|null;
 event_authority_independently_verified:false;overnight_stop_guaranteed:false;overnight_outcome:null};
const modeLabels:Record<Mode,string>={continuation:'Continuation',context_continuation:'Contextual continuation',breakout:'Breakout',reversal:'Reversal',directional:'Expiry directional',dual:'Expiry dual premium',hero_zero:'Hero Zero',btst:'BTST'};
type Card={overnight_coverage?:'partial';underlying:string;exchange:string;expiry:string;strike:number;side:'call'|'put'|'dual';symbol:string;
 signal_ms:number;quote_ms:number;spot:number;ltp:number;bid:number;ask:number;entry_reference:number;
 max_entry:number;quantity:number;debit:number;full_loss_reference:number;planning?:PlanningLevels;
 mode?:Mode;context_source_id?:string|null;valuation_source_id?:string;btst_evidence?:BtstEvidence;forward_method:'futures'|'parity';forward_proxy:number;forward_low:number|null;forward_high:number|null};
type Response={account_id:string;underlying:string;exchange:string;expiry:string;monitor_id:string;remaining:number;observations:number;
 mode?:Mode;enrolled_scopes?:number;cycle?:number;evaluated_ms:number;qualified:false;live_entry_authorized:false;market_wide:false;provider_capacity_verified:false;
 retention:'transient_memory_only';performance_verified:false;
 lifecycle?:CurrentLifecycle|null;result:{status:'candidate'|'wait';reason:string|null;card:Card|null;decision:unknown}};
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const positive=(v:unknown):v is number=>finite(v)&&v>0;
const integer=(v:unknown):v is number=>positive(v)&&Number.isSafeInteger(v);
const id=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{32}$/.test(v);
const fmt=(v:number)=>v.toLocaleString('en-IN',{maximumFractionDigits:2});
function validBtst(e:BtstEvidence|undefined,c:Card){
 return !!e&&/^\d{4}-\d{2}-\d{2}$/.test(e.next_session)&&e.next_session<c.expiry&&
 integer(e.exit_start_ms)&&integer(e.exit_cutoff_ms)&&e.exit_start_ms>c.signal_ms&&e.exit_cutoff_ms>e.exit_start_ms&&
 (c.overnight_coverage==='partial'?e.event_coverage_through_ms===null:e.event_coverage_through_ms!==null&&integer(e.event_coverage_through_ms)&&e.event_coverage_through_ms>=e.exit_cutoff_ms)&&
 typeof e.reference_future==='string'&&e.reference_future.startsWith(c.exchange+':')&&positive(e.reference_price)&&positive(e.reference_vwap)&&
 integer(e.market_count)&&e.market_count<=250&&integer(e.sector_count)&&e.sector_count>=2&&e.sector_count<=e.market_count&&
 [e.event_evidence_id,e.membership_evidence_id].every(v=>typeof v==='string'&&v.length>0&&v.length<=128)&&
 e.event_authority_independently_verified===false&&e.overnight_stop_guaranteed===false&&e.overnight_outcome===null;
}
export function validForeground(x:Response,scope:ReplayScope,expiry:string,previous:string|null,now:number,method:'futures'|'parity'='futures',mode:Mode='continuation'){
 try{
  if(x.account_id!==scope.account||x.underlying!==scope.underlying||x.exchange!==scope.venue||x.expiry!==expiry||
    !id(x.monitor_id)||(previous!==null&&x.monitor_id!==previous)||!Number.isSafeInteger(x.remaining)||x.remaining<0||x.remaining>5||
    !integer(x.observations)||x.observations>3||!integer(x.evaluated_ms)||now-x.evaluated_ms>30000||x.evaluated_ms-now>5000||
    x.qualified!==false||x.live_entry_authorized!==false||x.market_wide!==false||x.provider_capacity_verified!==false||
    x.performance_verified!==false||x.retention!=='transient_memory_only')return false;
  if((x.mode??'continuation')!==mode)return false;
  if(x.lifecycle!=null&&(!validCurrentLifecycle(x.lifecycle,x,now)|| (mode==='dual'?x.lifecycle.side!=='dual':x.lifecycle.side==='dual')))return false;
  const r=x.result,c=r.card;
  if(x.lifecycle!=null&&r.status==='candidate'&&(x.lifecycle.state!=='watching'||!c||x.lifecycle.symbol!==c.symbol||x.lifecycle.strike!==c.strike))return false;
  if(r.status==='wait')return c===null&&typeof r.reason==='string';
  return r.status==='candidate'&&r.reason===null&&x.observations===3&&!!c&&c.underlying===scope.underlying&&c.exchange===scope.venue&&
    c.expiry===expiry&&(c.mode??'continuation')===mode&&((contextual(mode)||mode==='btst')?typeof c.context_source_id==='string'&&/^[a-f0-9]{64}$/.test(c.context_source_id):c.context_source_id==null)&&(!(expiryMode(mode)||mode==='btst')||typeof c.valuation_source_id==='string'&&/^[a-f0-9]{64}$/.test(c.valuation_source_id))&&(mode==='btst'?validBtst(c.btst_evidence,c)&&x.lifecycle==null&&x.remaining===0:c.btst_evidence==null)&&c.forward_method===method&&positive(c.forward_proxy)&&
    (method==='futures'?c.forward_low===null&&c.forward_high===null:positive(c.forward_low)&&positive(c.forward_high)&&c.forward_low<=c.forward_proxy&&c.forward_proxy<=c.forward_high)&&(mode==='dual'?c.side==='dual':['call','put'].includes(c.side))&&typeof c.symbol==='string'&&!!c.symbol&&
    [c.strike,c.spot,c.ltp,c.bid,c.ask,c.entry_reference,c.max_entry,c.debit,c.full_loss_reference].every(positive)&&integer(c.quantity)&&
    integer(c.signal_ms)&&integer(c.quote_ms)&&c.quote_ms<=c.signal_ms&&c.signal_ms<=x.evaluated_ms&&
    now-c.quote_ms<=30000&&c.bid<=c.ask&&c.entry_reference<=c.max_entry&&c.full_loss_reference>=c.debit&&validPlanning(c.planning,c.entry_reference,c.quantity,mode);
 }catch{return false;}
}
function GateReport({decision}:{decision:unknown}){
 if(!decision||typeof decision!=='object')return null;
 const d=decision as Record<string,unknown>;
 if(d.version!=='pcr-continuation-ablation-v1'||typeof d.baseline_candidate!=='boolean')return null;
 const checks=d.checks as Record<string,unknown>|undefined;
 const rows=[['Momentum',d.baseline_candidate],['OI additions',checks?.net_additions],
  ['OI reductions',checks?.net_reductions],['PCR direction',checks?.pcr_change],['Premium',checks?.premium_confirmation]] as const;
 return <ul className="kite-pcr-gates" aria-label="Continuation checks">{rows.map(([label,value])=>
   <li key={label}>{label} <strong>{value===true?'Pass':value===false?'Fail':'Skipped'}</strong></li>)}</ul>;
}

export function PcrForegroundScan({scope,expiry,initialMode='continuation',guided=false}:{scope:ReplayScope;expiry:string;initialMode?:Mode;guided?:boolean}){
 const [values,setValues]=useState<Record<string,string>>({}),[cutoff,setCutoff]=useState(''),[active,setActive]=useState(false),
 [busy,setBusy]=useState(false),[reply,setReply]=useState<Response|null>(null),[error,setError]=useState(''),[clock,setClock]=useState(Date.now);
 const [method,setMethod]=useState<'futures'|'parity'>('futures');
 const [mode,setMode]=useState<Mode>(initialMode);
 const activeFields=contextual(mode)?[...fields,...contextFields]:expiryMode(mode)?[...fields,...expiryFields]:mode==='btst'?fields.filter(([k])=>k!=='scenario_seconds'):fields;
 const [track,setTrack]=useState(false),[exitMode,setExitMode]=useState<'target'|'trailing'>('target'),[structure,setStructure]=useState(true);
 const exitParams=Object.fromEntries(lifecycleFields.map(([k,,min,max,isInt])=>[k,explicitNumber(values[k==='stop_rupees'&&expiryMode(mode)?'expiry_stop_rupees':k]??'',min,max,isInt)]));
 const [entryStart,setEntryStart]=useState(''),[nonconsecutive,setNonconsecutive]=useState(false);
 const btstParams=Object.fromEntries(btstFields.map(([k,,min,max,isInt])=>[k,explicitNumber(values[k]??'',min,max,isInt)]));
 const entryStartMs=istInstant(entryStart);
 const [entryCutoff,setEntryCutoff]=useState(''),[exitStart,setExitStart]=useState(''),[exitCutoff,setExitCutoff]=useState('');
 const entryMs=istInstant(entryCutoff),exitStartMs=istInstant(exitStart),exitCutoffMs=istInstant(exitCutoff);
 const [secondary,setSecondary]=useState(''),[secondaryVenue,setSecondaryVenue]=useState<'NFO'|'BFO'>('NFO'),
 [secondaryCutoff,setSecondaryCutoff]=useState('');
 const [events,setEvents]=useState<{time:number;description:string}[]>([]);
 const [coverage,setCoverage]=useState<Response[]>([]);
 const secondaryExpiryMs=istInstant(secondaryCutoff),secondaryExpiry=secondaryCutoff.slice(0,10);
 const secondarySymbol=secondary.trim().toUpperCase();
 const secondaryValid=!secondarySymbol||(/^[A-Z0-9 .&_/-]{1,50}$/.test(secondarySymbol)&&secondaryExpiryMs!==null&&
   (secondarySymbol!==scope.underlying||secondaryVenue!==scope.venue||secondaryExpiry!==expiry));
 const generation=useRef(0),timer=useRef<ReturnType<typeof setTimeout>|null>(null),session=useRef<string|null>(null),inflight=useRef(false);
 const params=Object.fromEntries(activeFields.map(([k,,min,max,isInt])=>[k,explicitNumber(values[k]??'',min,max,isInt)]));
 const expiryMs=istInstant(cutoff);
 const lifeValid=!track||(!secondarySymbol&&lifecycleFields.every(([k])=>exitParams[k]!==null)&&Number(exitParams.min_entry_delay_ms)<=Number(exitParams.max_entry_delay_ms)&&Number(exitParams.max_entry_delay_ms)<=Number(exitParams.max_gap_ms)&&Number(exitParams.trail_activation_rupees)>=Number(params.target_rupees));
 const btstValid=mode!=='btst'||(!track&&!secondarySymbol&&((scope.venue==='NFO'&&['NIFTY','NIFTY 50'].includes(scope.underlying))||(scope.venue==='BFO'&&scope.underlying==='SENSEX'))&&btstFields.every(([k])=>btstParams[k]!==null)&&entryStartMs!==null&&entryMs!==null&&exitStartMs!==null&&exitCutoffMs!==null&&expiryMs!==null&&entryStartMs<entryMs&&entryMs<exitStartMs&&exitStartMs<exitCutoffMs&&exitCutoffMs<expiryMs);
 const rawPlanningStop=values.planning_stop_rupees??'';
 const planningStop=explicitNumber(rawPlanningStop,.000001,1e9,false);
 const usePlanningStop=!track&&!expiryMode(mode)&&mode!=='btst'&&rawPlanningStop.trim()!=='';
 const planningStopValid=!usePlanningStop||(planningStop!==null&&planningStop>Number(params.cost_rupees)&&planningStop<=Number(params.loss_budget));
 const valid=planningStopValid&&btstValid&&lifeValid&&secondaryValid&&expiryMs!==null&&cutoff.slice(0,10)===expiry&&activeFields.every(([k])=>params[k]!==null)&&(!contextual(mode)||scope.venue==='NFO'&&(!secondarySymbol||secondaryVenue==='NFO'))&&(!expiryMode(mode)||(entryMs!==null&&exitStartMs!==null&&exitCutoffMs!==null&&entryMs<exitStartMs&&exitStartMs<=exitCutoffMs&&expiryMs>exitCutoffMs&&(!secondarySymbol||secondaryExpiry===expiry&&secondaryExpiryMs!==null&&secondaryExpiryMs>exitCutoffMs)));
 function release(identity:string|null){if(identity)void api.post(base+'/foreground-stop',{account_id:scope.account,monitor_id:identity}).catch(()=>{});}
 function cancel(update=true){
   generation.current++;
   if(timer.current!==null){clearTimeout(timer.current);timer.current=null;}
   const current=session.current;session.current=null;release(current);
   if(update){setActive(false);setReply(null);setCoverage([]);}
 }
 useEffect(()=>()=>cancel(false),[scope.account,scope.underlying,scope.venue,expiry]);
 useEffect(()=>{if(!reply)return;const interval=setInterval(()=>setClock(Date.now()),1000);return()=>clearInterval(interval);},[reply]);
 function start(){
   if(!valid||inflight.current||active)return;
   const req:Record<string,unknown>={...params,account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,expiry,expiry_ms:expiryMs,forward_method:method,mode};
   const enrolled=[{scope,expiry},...(secondarySymbol?[{scope:{account:scope.account,underlying:secondarySymbol,venue:secondaryVenue},expiry:secondaryExpiry}]:[])];
   if(secondarySymbol)req.secondary={underlying:secondarySymbol,exchange:secondaryVenue,expiry:secondaryExpiry,expiry_ms:secondaryExpiryMs};
   if(usePlanningStop)req.planning_stop_rupees=planningStop;
   if(track)req.lifecycle={...exitParams,exit_mode:exitMode,structure_exit:structure};
   if(mode==='btst')req.btst={...btstParams,entry_start_ms:entryStartMs,entry_cutoff_ms:entryMs,exit_start_ms:exitStartMs,exit_cutoff_ms:exitCutoffMs,allow_nonconsecutive_dates:nonconsecutive};
   if(expiryMode(mode))Object.assign(req,{expiry_entry_cutoff_ms:entryMs,expiry_exit_start_ms:exitStartMs,expiry_exit_cutoff_ms:exitCutoffMs});
   let cycle=0;
   const run=++generation.current;setEvents([]);setActive(true);setError('');setReply(null);setCoverage([]);
   async function step(){
     if(run!==generation.current)return;
     inflight.current=true;setBusy(true);
     try{
       const previous=session.current;
       const x=await api.post<Response>(base+'/foreground-scan',{...req,monitor_id:previous});
       if(run!==generation.current){if(id(x?.monitor_id)&&x.account_id===scope.account)release(x.monitor_id);return;}
       const now=Date.now();
       const expected=enrolled[cycle%enrolled.length];
       if(!validForeground(x,expected.scope,expected.expiry,previous,now,method,mode)||(!track&&x.lifecycle!=null)||(track&&x.result.status==='candidate'&&x.lifecycle==null)||
           (enrolled.length>1&&(x.enrolled_scopes!==enrolled.length||x.cycle!==cycle+1||
             x.observations!==Math.min(3,Math.floor(cycle/enrolled.length)+1)||x.remaining!==5-cycle))){
         if(id(x?.monitor_id)&&x.account_id===scope.account)release(x.monitor_id);
         throw new Error('Current research response could not be verified');
       }
       cycle++;
       if(guided){
         const card=x.result.card;
         const description=x.underlying+' · '+x.expiry+' · '+modeLabels[mode]+' · '+
           (card?card.symbol+' · research candidate':x.result.reason??'Waiting');
         setEvents(prev=>[...prev,{time:x.evaluated_ms,description}].slice(-6));
       }
       session.current=x.remaining?x.monitor_id:null;setClock(now);setReply(x);
       setCoverage(old=>[...old.filter(v=>v.underlying!==x.underlying||v.exchange!==x.exchange||v.expiry!==x.expiry),x]);
       if(x.remaining)timer.current=setTimeout(()=>void step(),35000);
       else setActive(false);
     }catch(e){
       if(run===generation.current){cancel();setError((e instanceof Error?e.message:'Foreground scan stopped')+(track?' — unresolved sampled lifecycle is incomplete, no exit inferred.':''));}
     }finally{
       inflight.current=false;setBusy(false);
     }
   }
   void step();
 }
 const fresh=reply&&clock-reply.evaluated_ms<=30000&&(!reply.result.card||clock-reply.result.card.quote_ms<=30000);
 const c=reply&&fresh&&!reply.lifecycle?reply.result.card:null;
 return <section className="pcr-coverage" aria-label="Current PCR research monitor">
  <h4>Current-market option research</h4>
  <p>Scan one or two explicitly enrolled underlying/expiry scopes in rotation. At most six acquisitions total, no saved quote history or orders. Choose exact-expiry futures or conditional option-parity valuation. Not qualified trading signals.</p>
  {guided&&<>
    <p>First decision after three observations, about 70 seconds for one symbol. Changing the symbol or leaving this view stops the monitor.</p>
    {!active&&<button type="button" disabled={busy} onClick={()=>{
      setMode('continuation');setTrack(false);setSecondary('');setCutoff(expiry+'T15:30');setMethod('parity');
      setValues({lots:'1',cost_rupees:'100',target_rupees:'500',loss_budget:'25000',max_spread_points:'2',
       annual_rate:'0.06',max_skew_ms:'15000',up_bps:'50',down_bps:'-50',iv_shift_pp:'0',
       min_spot_bps:'1',min_imbalance:'0.1',scenario_seconds:'60'});
      setReply(null);setCoverage([]);setError('');setEvents([]);
    }}>Fill example continuation settings</button>}
    {!active&&<p>Review these editable research assumptions before starting. The example uses option parity and an assumed 15:30 IST expiry cutoff.</p>}
  </>}
  <details open={!active&&!reply}><summary>Monitor assumptions</summary>
   <fieldset disabled={active||busy} className="pcr-replay-form">
    <label>Research hypothesis<select value={mode} onChange={e=>{const v=e.target.value;if(v==='continuation'||v==='context_continuation'||v==='breakout'||v==='reversal'||v==='directional'||v==='dual'||v==='hero_zero'||v==='btst'){setMode(v);if(v==='btst'){setTrack(false);setSecondary('');}setReply(null);setCoverage([]);}}}>{Object.entries(modeLabels).map(([k,label])=><option key={k} value={k}>{label}</option>)}</select></label>
    {contextual(mode)&&<p>NFO stock context only. Uses actual cash VWAP, completed 15-minute opening range, relative volume against the five previous regular sessions, and breadth across the returned F&amp;O stock universe. Missing data blocks the candidate.</p>}
    {expiryMode(mode)&&<><p>Expiry-day NIFTY/SENSEX cash-settled research only. Scenario horizon is measured from liquidation-window start. Hero Zero is limited to one lot. Combined dual-premium quotes do not establish atomic execution.</p>
     <label>Expiry entry cutoff (IST)<input type="datetime-local" value={entryCutoff} onChange={e=>{setEntryCutoff(e.target.value);setReply(null);setCoverage([]);}}/></label>
     <label>Expiry liquidation start (IST)<input type="datetime-local" value={exitStart} onChange={e=>{setExitStart(e.target.value);setReply(null);setCoverage([]);}}/></label>
     <label>Expiry liquidation cutoff (IST)<input type="datetime-local" value={exitCutoff} onChange={e=>{setExitCutoff(e.target.value);setReply(null);setCoverage([]);}}/></label>
    </>}
    {mode==='btst'&&<><p>Cash-settled NIFTY/SENSEX index research only, before expiry. Incomplete overnight coverage is flagged. Uses a reference future's own VWAP, not index VWAP. No overnight stop or outcome inferred.</p>
     <label>BTST closing window start (IST)<input type="datetime-local" value={entryStart} onChange={e=>{setEntryStart(e.target.value);setReply(null);setCoverage([]);}}/></label>
     <label>BTST closing cutoff (IST)<input type="datetime-local" value={entryCutoff} onChange={e=>{setEntryCutoff(e.target.value);setReply(null);setCoverage([]);}}/></label>
     <label>Next-session exit start (IST)<input type="datetime-local" value={exitStart} onChange={e=>{setExitStart(e.target.value);setReply(null);setCoverage([]);}}/></label>
     <label>Next-session exit cutoff (IST)<input type="datetime-local" value={exitCutoff} onChange={e=>{setExitCutoff(e.target.value);setReply(null);setCoverage([]);}}/></label>
     {btstFields.map(([k,label,min,max,isInt])=><label key={k}>{label}<input type="number" min={min} max={max} step={isInt?'1':'any'} value={values[k]??''} onChange={e=>{setValues(v=>({...v,[k]:e.target.value}));setReply(null);setCoverage([]);}}/></label>)}
     <label><input type="checkbox" checked={nonconsecutive} onChange={e=>{setNonconsecutive(e.target.checked);setReply(null);setCoverage([]);}}/> Allow nonconsecutive-date carry within explicit night limit</label>
    </>}
    <label>Forward valuation method<select value={method} onChange={e=>{setMethod(e.target.value==='parity'?'parity':'futures');setReply(null);setCoverage([]);}}><option value="futures">Exact-expiry futures</option><option value="parity">Conditional option parity (weekly or monthly)</option></select></label>
    <label>Assumed expiry cutoff (IST)<input type="datetime-local" value={cutoff} onChange={e=>{setCutoff(e.target.value);setReply(null);setCoverage([]);}}/></label>
    {mode!=='btst'&&<><label>Second underlying (optional)<input value={secondary} maxLength={50} onChange={e=>{setSecondary(e.target.value);setReply(null);setCoverage([]);}}/></label>
    {secondary.trim()&&<><label>Second venue<select value={secondaryVenue} onChange={e=>{setSecondaryVenue(e.target.value==='BFO'?'BFO':'NFO');setReply(null);setCoverage([]);}}><option value="NFO">NFO</option><option value="BFO">BFO</option></select></label>
      <label>Second assumed expiry cutoff (IST)<input type="datetime-local" value={secondaryCutoff} onChange={e=>{setSecondaryCutoff(e.target.value);setReply(null);setCoverage([]);}}/></label></>}
    {!track&&!expiryMode(mode)&&<label>Optional planned net stop (₹)<input type="number" min={0.000001} max={1e9} step="any" value={rawPlanningStop} onChange={e=>{setValues(v=>({...v,planning_stop_rupees:e.target.value}));setReply(null);setCoverage([]);}}/></label>}
    <label><input type="checkbox" checked={track} onChange={e=>{setTrack(e.target.checked);setReply(null);setCoverage([]);}}/> Track one frozen candidate (sampled research)</label>
    {track&&<><p>One scope only. Subsequent acquisitions track the frozen contract; stop/target and trailing outcomes are observed, not guaranteed. At six acquisitions unresolved states are incomplete.</p>
      <label>Sampled exit mode<select value={exitMode} onChange={e=>{setExitMode(e.target.value==='trailing'?'trailing':'target');setReply(null);setCoverage([]);}}><option value="target">Fixed target</option><option value="trailing">Trailing protection</option></select></label>
      <label><input type="checkbox" checked={structure} onChange={e=>{setStructure(e.target.checked);setReply(null);setCoverage([]);}}/> Invalidate directional underlying structure failure</label>
      {lifecycleFields.filter(([k])=>!expiryMode(mode)||k!=='stop_rupees').map(([k,label,min,max,isInt])=><label key={k}>{label}<input type="number" min={min} max={max} step={isInt?'1':'any'} value={values[k]??''} onChange={e=>{setValues(v=>({...v,[k]:e.target.value}));setReply(null);setCoverage([]);}}/></label>)}
    </>}
    </>}
    {activeFields.map(([k,label,min,max,isInt])=><label key={k}>{label}<input type="number" min={min} max={max} step={isInt?'1':'any'}
      value={values[k]??''} onChange={e=>{setValues(v=>({...v,[k]:e.target.value}));setReply(null);setCoverage([]);}}/></label>)}
   </fieldset>
  </details>
  <button type="button" disabled={!valid||active||busy} onClick={start}>Start bounded research monitor</button>
  <button type="button" disabled={!active} onClick={()=>cancel()}>Stop monitor</button>
  {busy&&<p role="status">Reading broker observations…</p>}
  {error&&<p role="alert">{error}</p>}
  {reply&&<p role="status">{reply.observations}/3 decision observations · {reply.remaining} acquisitions remaining · {fresh?reply.result.reason??'Unqualified research candidate':'Quote expired'}</p>}
  {guided&&reply&&mode==='continuation'&&<GateReport decision={reply.result.decision}/>}
  {guided&&events.length>0&&<div><strong>Last run · observations only · IST</strong>
    <ol>{events.map((e,i)=><li key={i}>{new Date(e.time).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false})} · {e.description}</li>)}</ol>
  </div>}
  {coverage.length>1&&<table><caption>Enrolled scope coverage (not market-wide)</caption><thead><tr><th>Scope</th><th>Observations</th><th>Latest result</th></tr></thead><tbody>
    {coverage.map(v=><tr key={[v.underlying,v.exchange,v.expiry].join(':')}><th>{v.underlying} · {v.exchange} · {v.expiry}</th><td>{v.observations}/3</td><td>{clock-v.evaluated_ms>30000||(v.result.card&&clock-v.result.card.quote_ms>30000)?'Expired':v.result.reason??'Unqualified candidate'}</td></tr>)}
  </tbody></table>}
  {reply?.lifecycle&&<CurrentLifecycleCard x={reply.lifecycle} now={clock}/>}
  {c&&<details className="pcr-radar-card"><summary>
    <div className="pcr-radar-top"><strong>{c.underlying} <small>{fmt(c.spot)}</small></strong><time>{new Date(c.signal_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})}</time></div>
    <div className="pcr-radar-main"><div><strong>{c.strike} {c.side==='call'?'CE':c.side==='put'?'PE':'CE + PE'}</strong><small>{c.expiry} · {modeLabels[c.mode??'continuation']}</small></div>
     <div><strong>{fmt(c.ltp)}</strong><small>{c.side==='dual'?'Combined observed premium':'Observed premium'}</small></div></div>
    <small>Current research candidate · Unqualified</small></summary>
    <dl><div><dt>Conditional forward proxy</dt><dd>{fmt(c.forward_proxy)} · {c.forward_method==='parity'?'Option parity midpoint':'Futures LTP'}</dd></div>
    {c.forward_low!==null&&c.forward_high!==null&&<div><dt>Parity interval</dt><dd>{fmt(c.forward_low)} – {fmt(c.forward_high)}</dd></div>}
    <div><dt>{c.side==='dual'?'Combined entry reference / cap':'Entry reference / cap'}</dt><dd>{fmt(c.entry_reference)} / {fmt(c.max_entry)}</dd></div>
    <div><dt>Bid / ask</dt><dd>{fmt(c.bid)} / {fmt(c.ask)}</dd></div><div><dt>{c.side==='dual'?'Quantity per leg':'Quantity'}</dt><dd>{c.quantity}</dd></div>
    <div><dt>Full debit risk (₹)</dt><dd>{fmt(c.full_loss_reference)}</dd></div></dl>
    {c.planning&&<PlanningReferences planning={c.planning} dual={c.side==='dual'}/>}
    {c.context_source_id&&<p>Context evidence: {c.context_source_id.slice(0,12)}</p>}
    {c.valuation_source_id&&<p>Conditional valuation evidence: {c.valuation_source_id.slice(0,12)}</p>}
    {c.overnight_coverage==='partial'&&<strong className="pcr-btst-warning">Overnight events unverified</strong>}
    {c.btst_evidence&&<dl><div><dt>Next admitted session</dt><dd>{c.btst_evidence.next_session}</dd></div><div><dt>Reference future / price / VWAP</dt><dd>{c.btst_evidence.reference_future} · {fmt(c.btst_evidence.reference_price)} / {fmt(c.btst_evidence.reference_vwap)}</dd></div><div><dt>Market / sector basket size</dt><dd>{c.btst_evidence.market_count} / {c.btst_evidence.sector_count}</dd></div><div><dt>Event reference</dt><dd>{c.btst_evidence.event_evidence_id}</dd></div><div><dt>Overnight outcome</dt><dd>Unavailable; no guaranteed stop</dd></div></dl>}
    <p>Conditional model cap only; no verified stop, target fill, performance or entry authorization.</p>
  </details>}
 </section>;
}
