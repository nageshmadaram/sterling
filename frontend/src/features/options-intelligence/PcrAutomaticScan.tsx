import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';
import {PcrJobMetadata} from './PcrJobMetadata';
import {PlanningReferences,validPlanning,type PlanningLevels} from './PcrPlanningReferences';

const base='/api/v1/kite/research-workspace/pcr';
export type Card={dynamic_levels?:import('./PcrLevels').DynamicLevels|null;overnight_coverage?:'partial';underlying:string;exchange:string;expiry:string;mode:string;side:'call'|'put'|'dual';
 strike:number;symbol:string;spot:number;ltp:number;max_entry:number;entry_reference:number;quantity:number;quote_ms:number;signal_ms:number;full_loss_reference:number;planning?:PlanningLevels;intelligence?:unknown};
type Row={underlying:string;exchange:string;expiry:string;mode:string;observations:number;
 state:'pending'|'collecting'|'candidate'|'wait'|'incomplete';reason:string|null;card:Card|null;evaluated_ms:number|null};
type UniverseCoverage={universe_id:string;market_date:string;listed_families:number;eligible_families:number;
 excluded_families:number;unidentified_option_rows:number;page_index:number;page_count:number;page_size:number;
 selected_families:number;not_enrolled_this_job:number;market_wide:false;provider_capacity_verified:false;
 excluded:{underlying:string;exchange:string;instrument_class:string;reason:string}[]};
type SweepCoverage=Omit<UniverseCoverage,'page_index'|'page_count'|'page_size'|'not_enrolled_this_job'>;
export type Job={version:string;account_id:string;job_id:string;state:'running'|'completed'|'interrupted'|'stopped';reason:string|null;
 started_ms:number;ended_ms:number|null;enrolled:number;rows:Row[];market_wide:false;qualified:false;live_entry_authorized:false;
 provider_capacity_verified:false;performance_verified:false;retention:'transient_memory_only';automatic_restart:false;deadline_ms?:number|null;planned_sweeps?:number;completed_sweeps?:number;completed_evaluations?:number;history_retention_enabled?:boolean;saved_history_count?:number;universe_coverage?:UniverseCoverage|null;sweep_coverage?:SweepCoverage|null};
const integer=(n:unknown):n is number=>typeof n==='number'&&Number.isSafeInteger(n);
const positive=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n)&&n>0;
const stamp=(n:unknown):n is number=>integer(n)&&n>0&&n<4102444800000;
const modes=['continuation','context_continuation','breakout','reversal','directional','dual','hero_zero','btst'];
export function validDecisionCard(c:Card|null,r:{underlying:string;exchange:string;expiry:string;mode:string;evaluated_ms:number|null}){
 return stamp(r.evaluated_ms)&&!!c&&c.underlying===r.underlying&&c.exchange===r.exchange&&c.expiry===r.expiry&&c.mode===r.mode&&
    (r.mode==='dual'?c.side==='dual':['call','put'].includes(c.side))&&typeof c.symbol==='string'&&c.symbol.length>0&&
    [c.strike,c.spot,c.ltp,c.max_entry,c.entry_reference,c.quantity,c.full_loss_reference].every(positive)&&integer(c.quantity)&&
    c.entry_reference<=c.max_entry&&stamp(c.quote_ms)&&stamp(c.signal_ms)&&c.quote_ms<=c.signal_ms&&c.signal_ms<=r.evaluated_ms&&validPlanning(c.planning,c.entry_reference,c.quantity,c.mode);
}
export function validAutomaticJob(j:Job,account:string){
 try{
  if(j.version!=='pcr-automatic-scan-v1'||j.account_id!==account||!/^[a-f0-9]{32}$/.test(j.job_id)||
   !['running','completed','interrupted','stopped'].includes(j.state)||!stamp(j.started_ms)||
   (j.state==='running'?j.ended_ms!==null:!stamp(j.ended_ms)||j.ended_ms<j.started_ms)||
   !integer(j.enrolled)||j.enrolled<1||j.enrolled>(j.sweep_coverage?1024:32)||!Array.isArray(j.rows)||j.rows.length!==j.enrolled||
   j.market_wide!==false||j.qualified!==false||j.live_entry_authorized!==false||j.provider_capacity_verified!==false||
   j.performance_verified!==false||j.retention!=='transient_memory_only'||j.automatic_restart!==false||
   new Set(j.rows.map(r=>JSON.stringify([r.underlying,r.exchange,r.expiry,r.mode]))).size!==j.enrolled)return false;
  if((j.history_retention_enabled!==undefined&&typeof j.history_retention_enabled!=='boolean')||
   (j.saved_history_count!==undefined&&(!integer(j.saved_history_count)||j.saved_history_count<0||j.saved_history_count>(j.completed_evaluations??0)||(!j.history_retention_enabled&&j.saved_history_count!==0))))return false;
  if(j.deadline_ms!==undefined&&j.deadline_ms!==null&&(!stamp(j.deadline_ms)||j.deadline_ms<=j.started_ms))return false;
  if(j.planned_sweeps!==undefined&&(!integer(j.planned_sweeps)||j.planned_sweeps<1||j.planned_sweeps>32||j.planned_sweeps*j.enrolled>1024))return false;
  if(j.completed_sweeps!==undefined&&(!integer(j.completed_sweeps)||j.completed_sweeps<0||j.completed_sweeps>(j.planned_sweeps??1)))return false;
  if(j.completed_evaluations!==undefined&&(!integer(j.completed_evaluations)||j.completed_evaluations<0||j.completed_evaluations>(j.planned_sweeps??1)*j.enrolled||
     j.completed_evaluations<(j.completed_sweeps??0)*j.enrolled||
     j.state==='completed'&&j.completed_evaluations!==(j.planned_sweeps??1)*j.enrolled))return false;
  const sw=j.sweep_coverage;
  if(sw!=null&&(j.universe_coverage!=null||!(/^[a-f0-9]{64}$/.test(sw.universe_id))||!/^\d{4}-\d{2}-\d{2}$/.test(sw.market_date)||
   ![sw.listed_families,sw.eligible_families,sw.excluded_families,sw.unidentified_option_rows,sw.selected_families].every(v=>integer(v)&&v>=0)||
   sw.eligible_families!==j.enrolled||sw.selected_families!==j.enrolled||sw.eligible_families>sw.listed_families||
   sw.eligible_families+sw.excluded_families>1024||sw.market_wide!==false||sw.provider_capacity_verified!==false||
   !Array.isArray(sw.excluded)||sw.excluded.length!==sw.excluded_families||
   !sw.excluded.every(r=>typeof r.underlying==='string'&&['NFO','BFO'].includes(r.exchange)&&['stock','index','unknown'].includes(r.instrument_class)&&typeof r.reason==='string')||
   j.rows.some(r=>r.mode!=='continuation')||(j.state==='completed'&&j.rows.some(r=>!['candidate','wait'].includes(r.state)||r.observations!==3))))return false;
  const u=j.universe_coverage;
  if(u!=null&&(!/^[a-f0-9]{64}$/.test(u.universe_id)||!/^\d{4}-\d{2}-\d{2}$/.test(u.market_date)||
    ![u.listed_families,u.eligible_families,u.excluded_families,u.unidentified_option_rows,u.page_index,u.page_count,
      u.page_size,u.selected_families,u.not_enrolled_this_job].every(v=>integer(v)&&v>=0)||
    u.eligible_families>u.listed_families||u.eligible_families+u.excluded_families>1024||
    u.page_size<1||u.page_size>32||u.page_count!==Math.ceil(u.eligible_families/u.page_size)||u.page_index>=u.page_count||
    u.selected_families!==j.enrolled||u.selected_families!==Math.min(u.page_size,u.eligible_families-u.page_index*u.page_size)||
    u.not_enrolled_this_job!==u.eligible_families-j.enrolled||u.market_wide!==false||u.provider_capacity_verified!==false||
    !Array.isArray(u.excluded)||u.excluded.length!==u.excluded_families||
    !u.excluded.every(r=>typeof r.underlying==='string'&&['NFO','BFO'].includes(r.exchange)&&
       ['stock','index','unknown'].includes(r.instrument_class)&&typeof r.reason==='string')||
    j.rows.some(r=>r.mode!=='continuation')))return false;
  return j.rows.every(r=>{
   if(typeof r.underlying!=='string'||!r.underlying||!['NFO','BFO'].includes(r.exchange)||!/^\d{4}-\d{2}-\d{2}$/.test(r.expiry)||
    !modes.includes(r.mode)||!integer(r.observations)||r.observations<0||r.observations>3||
    !['pending','collecting','candidate','wait','incomplete'].includes(r.state)||
    (j.state!=='running'&&['pending','collecting'].includes(r.state)))return false;
   if(r.state!=='candidate')return r.card===null;
   return r.observations===3&&validDecisionCard(r.card,r);
  });
 }catch{return false;}
}
export function PcrAutomaticScan({account}:{account:string}){
 const [job,setJob]=useState<Job|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[clock,setClock]=useState(Date.now);
 const lock=useRef(false);
 const [autoPages,setAutoPages]=useState(false);
 const cooldownMs=35000;
 const remainingCooldown=job?.ended_ms==null?0:Math.max(0,job.ended_ms+cooldownMs-clock);
 const canNext=job?.state==='completed'&&!!job.universe_coverage&&job.universe_coverage.page_index+1<job.universe_coverage.page_count;
 const canStart=!busy&&job?.state!=='running'&&remainingCooldown===0;
 async function action(kind:'start'|'refresh'|'stop'|'discover'|'next'|'sweep'){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError('');
  try{
   let x:Job|null;
   if(kind==='start')x=await api.post<Job>(base+'/automatic-scan',{account_id:account});
   else if(kind==='sweep'){setAutoPages(false);x=await api.post<Job>(base+'/universe-scan',{account_id:account,scan_all:true});}
   else if(kind==='discover'||kind==='next'){
    const u=job?.universe_coverage;
    if(kind==='next'&&(!u||!canNext||Date.now()<(job?.ended_ms??0)+cooldownMs))return;
    x=await api.post<Job>(base+'/universe-scan',{account_id:account,page_index:kind==='discover'?0:u!.page_index+1,
      expected_universe_id:kind==='discover'?null:u!.universe_id});
   }else if(kind==='stop'){
    if(!job)return;
    setAutoPages(false);
    await api.post(base+'/automatic-stop',{account_id:account,job_id:job.job_id});
    const r=await api.get<{account_id:string;job:Job|null}>(base+'/automatic-scan?'+new URLSearchParams({account_id:account}));
    if(r.account_id!==account)throw new Error('Automatic scan scope mismatch');x=r.job;
   }else{
    const r=await api.get<{account_id:string;job:Job|null}>(base+'/automatic-scan?'+new URLSearchParams({account_id:account}));
    if(r.account_id!==account)throw new Error('Automatic scan scope mismatch');x=r.job;
   }
   if(x!==null&&!validAutomaticJob(x,account))throw new Error('Automatic research evidence unavailable');
   setJob(x);setClock(Date.now());
   if(!x||x.state==='interrupted'||x.state==='stopped'||(x.state==='completed'&&(!x.universe_coverage||x.universe_coverage.page_index+1>=x.universe_coverage.page_count)))setAutoPages(false);
  }catch(e){setAutoPages(false);setJob(null);setError(e instanceof Error?e.message:'Automatic scan status unavailable');}
  finally{lock.current=false;setBusy(false);}
 }
 useEffect(()=>{
  if(job?.state!=='running')return;
  const timer=setInterval(()=>void action('refresh'),5000);
  return()=>clearInterval(timer);
 },[job?.job_id,job?.state,account]);
 useEffect(()=>{if(!job)return;const t=setInterval(()=>setClock(Date.now()),1000);return()=>clearInterval(t);},[job?.job_id]);
 useEffect(()=>{
  if(!autoPages||busy||!canNext||remainingCooldown>0||!job)return;
  const timer=setTimeout(()=>void action('next'),0);
  return()=>clearTimeout(timer);
 },[autoPages,busy,canNext,remainingCooldown,job?.job_id,account]);
 const evaluated=job?.rows.filter(r=>['candidate','wait'].includes(r.state)).length??0;
 const current=job?.rows.filter(r=>r.card&&clock-r.card.quote_ms<=30000).length??0;
 const fmt=(n:number)=>n.toLocaleString('en-IN',{maximumFractionDigits:2});
 return <section className="pcr-coverage" aria-label="Automatic enrolled research scanner">
  <h4>Automatic enrolled research scanner</h4>
  <p>Runs the operator-approved list on the server, even when this panel is closed. Up to 32 plans per ordinary job; an explicitly authorized full sweep can enroll the discovered universe. Three observations each, serial reads and no automatic restart. Earlier observations can expire before the entire list finishes. No new subscriptions, persistent quote archive or orders.</p>
  <button type="button" disabled={!canStart||autoPages} onClick={()=>void action('start')}>Start approved scan</button>
  <button type="button" disabled={!canStart||autoPages} onClick={()=>void action('sweep')}>Scan all eligible scopes on server</button>
  <button type="button" disabled={!canStart} onClick={()=>void action('discover')}>Discover and scan first approved page</button>
  <button type="button" disabled={!canStart||!canNext||autoPages} onClick={()=>void action('next')}>Scan next discovered page</button>
  <label><input type="checkbox" checked={autoPages} disabled={busy&&!autoPages} onChange={e=>setAutoPages(e.target.checked)}/> Continue discovered pages automatically while this panel stays open</label>
  {remainingCooldown>0&&<p>Next scan available in {Math.ceil(remainingCooldown/1000)} seconds.</p>}
  <button type="button" disabled={busy} onClick={()=>void action('refresh')}>Refresh scan status</button>
  <button type="button" disabled={busy||job?.state!=='running'} onClick={()=>void action('stop')}>Stop approved scan</button>
  <PcrJobMetadata key={account} account={account} kind="universe_sweep"/>
  {error&&<p role="alert">{error}</p>}
  {job&&<><p role="status">{job.state} · {job.enrolled} enrolled plans · not market-wide</p>
    {job.reason&&<p>{job.reason}</p>}
    {job.sweep_coverage&&<><p>Evaluated {evaluated}/{job.enrolled} eligible scopes · {current} fresh candidates · {job.sweep_coverage.excluded_families} excluded</p>
     <p>Completed {job.completed_sweeps??0} of {job.planned_sweeps??1} approved sweeps of the frozen discovered universe, up to six hours or until the regular session ends. Earlier results expire; this is not simultaneous live coverage. Closing the panel does not stop the job. Refresh to reconnect.</p>
     <details><summary>Excluded scopes ({job.sweep_coverage.excluded_families})</summary><p>Unidentified option rows: {job.sweep_coverage.unidentified_option_rows}</p>{job.sweep_coverage.excluded.map(r=><p key={r.exchange+':'+r.underlying}>{r.underlying} · {r.exchange} · {r.reason}</p>)}</details></>}
    {job.universe_coverage&&<><p>Broker-listed families: {job.universe_coverage.listed_families} · eligible: {job.universe_coverage.eligible_families} · outside this page: {job.universe_coverage.not_enrolled_this_job} · page {job.universe_coverage.page_index+1}/{job.universe_coverage.page_count}</p>
     <p>Nearest later paired expiry; operator-authorized stock scope and verified calendar only. Earlier pages are not retained by this job. Automatic paging requires this panel to stay open and stops on any error.</p>
     <details><summary>Excluded scopes ({job.universe_coverage.excluded_families})</summary><p>Unidentified option rows: {job.universe_coverage.unidentified_option_rows}</p>{job.universe_coverage.excluded.map(r=><p key={r.exchange+':'+r.underlying}>{r.underlying} · {r.exchange} · {r.reason}</p>)}</details></>}
    {job.rows.map(r=><div key={JSON.stringify([r.underlying,r.exchange,r.expiry,r.mode])}>
      <p><strong>{r.underlying}</strong> · {r.mode.replaceAll('_',' ')} · {r.expiry} · {r.observations}/3 · {r.state}</p>
      {r.reason&&<small>{r.reason}</small>}
      {r.card&&<details className="pcr-radar-card">
       <summary><div className="pcr-radar-top"><strong>{r.card.underlying} <small>{fmt(r.card.spot)}</small></strong>
       <time>{new Date(r.card.signal_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})}</time></div>
       <div className="pcr-radar-main"><div><strong>{r.card.strike} {r.card.side==='call'?'CE':r.card.side==='put'?'PE':'CE + PE'}</strong><small>{r.expiry}</small></div>
        <div><strong>{fmt(r.card.ltp)}</strong><small>Observed premium</small></div></div>
       <small>{clock-r.card.quote_ms>30000?'Expired observation':'Unqualified research candidate'}</small></summary>
       <dl><div><dt>Entry reference / cap</dt><dd>{fmt(r.card.entry_reference)} / {fmt(r.card.max_entry)}</dd></div>
        <div><dt>Quantity</dt><dd>{r.card.quantity}</dd></div><div><dt>Full debit risk (₹)</dt><dd>{fmt(r.card.full_loss_reference)}</dd></div></dl>
       {r.card.planning&&<PlanningReferences planning={r.card.planning} dual={r.card.side==='dual'}/>}
       <p>Historical observation, not an actual fill or qualified entry.</p>
      </details>}
    </div>)}
   </>}
 </section>;
}
