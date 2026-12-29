import {useEditionStore} from '../../studio/editionStore';
import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';
import {PcrJobMetadata} from './PcrJobMetadata';

type Result={id:string;underlying:string;expiry:string;status:'candidate'|'wait'};
type Reply={version:string;account_id:string;capture_id:string;state:'completed';enrolled:number;saved:number;
 results:Result[];qualified:false;live_entry_authorized:false;actual_net_pnl:null;provider_entitlement_verified:false;
 market_wide:false;new_subscriptions:0;exchange_sequence_verified:false;automatic_restart:false};

export function validStreamCycle(x:Reply,account:string){
 try{
  return x.version==='pcr-durable-stream-cycle-v1'&&x.account_id===account&&/^[a-f0-9]{32}$/.test(x.capture_id)&&
   x.state==='completed'&&Number.isSafeInteger(x.enrolled)&&x.enrolled>=1&&x.enrolled<=32&&
   x.saved===x.enrolled&&Array.isArray(x.results)&&x.results.length===x.saved&&
   new Set(x.results.map(r=>r.id)).size===x.saved&&
   x.results.every(r=>/^[a-f0-9]{64}$/.test(r.id)&&typeof r.underlying==='string'&&r.underlying.length>0&&
    /^\d{4}-\d{2}-\d{2}$/.test(r.expiry)&&['candidate','wait'].includes(r.status))&&
   x.qualified===false&&x.live_entry_authorized===false&&x.actual_net_pnl===null&&
   x.provider_entitlement_verified===false&&x.market_wide===false&&x.new_subscriptions===0&&
   x.exchange_sequence_verified===false&&x.automatic_restart===false;
 }catch{return false;}
}
export function PcrDurableStream({account,onSaved,canStart=true,canRepeat=true,autoReconnect=false}:{account:string;onSaved:()=>void;canStart?:boolean;canRepeat?:boolean;autoReconnect?:boolean}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const [busy,setBusy]=useState(false),[reply,setReply]=useState<Reply|null>(null),[error,setError]=useState('');
 const lock=useRef(false);
 async function run(){
  if(lock.current||!canStart)return;
  lock.current=true;setBusy(true);setReply(null);setError('');
  try{
   const x=await api.post<Reply>('/api/v1/kite/research-workspace/pcr/durable-stream-cycle',{account_id:account});
   if(!validStreamCycle(x,account))throw new Error('Durable stream result scope or provenance unavailable');
   setReply(x);onSaved();
  }catch(e){setError(e instanceof Error?e.message:'Durable stream cycle unavailable');}
  finally{lock.current=false;setBusy(false);}
 }
 return <section className="pcr-coverage" aria-label="Durable stock stream research">
  <h4>Record and evaluate approved stock streams</h4>
  {studio?<details><summary>Capture rules</summary><p>One bounded capture of up to 32 approved contracts already present on the existing ticker. Requires reviewed retention, storage and publication authority. Results are historical sampled research, not fills or qualified entries. No retry or new subscriptions.</p></details>:<p>One bounded capture of up to 32 approved contracts already present on the existing ticker. Requires reviewed retention, storage and publication authority. Results are historical sampled research, not fills or qualified entries. No retry or new subscriptions.</p>}
  <button type="button" disabled={busy||!canStart} onClick={()=>void run()}>{busy?'Recording and evaluating…':studio?'Record approved stream':'Run approved durable stream cycle'}</button>
  {error&&<p role="alert">{error}</p>}
  {reply&&<><p role="status">{reply.saved}/{reply.enrolled} saved research results · {reply.results.filter(r=>r.status==='candidate').length} candidates · 0 qualified</p>
   <p>Capture {reply.capture_id.slice(0,12)} · Saved historical opportunities contains the candidate and WAIT cards.</p></>}
  <PcrStreamRepeat key={account} account={account} onSaved={onSaved} canStart={canStart&&canRepeat&&!busy} autoReconnect={autoReconnect}/>
 </section>;
}

type StreamJob={version:string;account_id:string;job_id:string;state:'running'|'completed'|'interrupted'|'stopped';
 reason:string|null;planned:number;completed:number;captures:{capture_id:string;saved:number}[];stop_requested:boolean;
 qualified:false;live_entry_authorized:false;market_wide:false;automatic_restart:false;status_retention:'process_local'};
const jobBase='/api/v1/kite/research-workspace/pcr/durable-stream-job';
export function validStreamJob(x:StreamJob,account:string){
 try{return x.version==='pcr-stream-job-v1'&&x.account_id===account&&/^[a-f0-9]{32}$/.test(x.job_id)&&
 ['running','completed','interrupted','stopped'].includes(x.state)&&Number.isSafeInteger(x.planned)&&x.planned>=2&&x.planned<=32&&
 Number.isSafeInteger(x.completed)&&x.completed>=0&&x.completed<=x.planned&&(x.state!=='completed'||x.completed===x.planned)&&
 Array.isArray(x.captures)&&x.captures.length===x.completed&&new Set(x.captures.map(c=>c.capture_id)).size===x.completed&&
 x.captures.every(c=>/^[a-f0-9]{32}$/.test(c.capture_id)&&Number.isSafeInteger(c.saved)&&c.saved>=1&&c.saved<=32)&&
 typeof x.stop_requested==='boolean'&&x.qualified===false&&x.live_entry_authorized===false&&x.market_wide===false&&
 x.automatic_restart===false&&x.status_retention==='process_local';}catch{return false;}
}
function PcrStreamRepeat({account,onSaved,canStart,autoReconnect}:{account:string;onSaved:()=>void;canStart:boolean;autoReconnect:boolean}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const [job,setJob]=useState<StreamJob|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const lock=useRef(false),alive=useRef(true),seen=useRef(new Set<string>());
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
 async function act(kind:'start'|'stop'|'refresh'){
  if(lock.current||(kind==='start'&&!canStart))return;
  lock.current=true;setBusy(true);setError('');
  try{
   let x:StreamJob|null;
   if(kind==='start')x=await api.post<StreamJob>(jobBase,{account_id:account});
   else if(kind==='stop'&&job)x=await api.post<StreamJob>(jobBase+'-stop',{account_id:account,job_id:job.job_id});
   else {
    const reply=await api.get<{account_id:string;job:StreamJob|null}>(jobBase+'?'+new URLSearchParams({account_id:account}));
    if(reply.account_id!==account)throw new Error('Stream job account mismatch');x=reply.job;
   }
   if(x!==null&&!validStreamJob(x,account))throw new Error('Stream job evidence unavailable');
   if(!alive.current)return;
   setJob(x);
   if(x&&x.captures.some(c=>!seen.current.has(c.capture_id))){
    x.captures.forEach(c=>seen.current.add(c.capture_id));onSaved();
   }
  }catch(e){if(alive.current){setJob(null);setError(e instanceof Error?e.message:'Stream repeat status unavailable');}}
  finally{lock.current=false;if(alive.current)setBusy(false);}
 }
 useEffect(()=>{
  if(!autoReconnect)return;
  void act('refresh');
  const refresh=()=>void act('refresh');
  window.addEventListener('focus',refresh);
  return()=>window.removeEventListener('focus',refresh);
 },[account,autoReconnect]);
 useEffect(()=>{
  if(job?.state!=='running'&&!autoReconnect)return;
  const t=setInterval(()=>void act('refresh'),job?.state==='running'?5000:30000);
  return()=>clearInterval(t);
 },[job?.job_id,job?.state,account,autoReconnect]);
 return <div>
  <h5>Bounded server-side stream repeat</h5>
  <PcrJobMetadata key={account} account={account} kind="stream_repeat"/>
  {studio?<details><summary>Repeat rules</summary><p>Requires an explicit repeat grant. Runs up to 32 cycles, with at least 35 seconds between completed captures. Closing this panel does not stop an active job. No automatic restart; this workspace can reconnect to saved job status. Saved cards survive process restarts; job progress does not.</p></details>:<p>Requires an explicit repeat grant. Runs up to 32 cycles, with at least 35 seconds between completed captures. Closing this panel does not stop an active job. No automatic restart; this workspace can reconnect to saved job status. Saved cards survive process restarts; job progress does not.</p>}
  <button type="button" disabled={!canStart||busy||job?.state==='running'} onClick={()=>void act('start')}>Start approved stream repeat</button>
  <button type="button" disabled={busy} onClick={()=>void act('refresh')}>Refresh stream repeat</button>
  <button type="button" disabled={busy||job?.state!=='running'||job.stop_requested} onClick={()=>void act('stop')}>Stop after current capture</button>
  {error&&<p role="alert">{error}</p>}
  {job&&<p role="status">{job.completed}/{job.planned} cycles · {job.state}{job.stop_requested?' · stop requested':''}{job.reason?' · '+job.reason:''}</p>}
 </div>;
}
