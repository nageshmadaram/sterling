import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';

const base='/api/v1/kite/research-workspace/pcr';
type ScopeRow={underlying:string;exchange:'NFO'|'BFO';attempts_saved:number;unique_snapshots:number;duplicates:number;last_saved_ms:number|null};
type Job={version:'pcr-durable-recorder-v1';account_id:string;job_id:string;started_ms:number;deadline_ms:number;updated_ms:number;
 capture_limit:number;captured:number;state:'running'|'completed'|'stopped'|'interrupted';reason:string|null;coverage:ScopeRow[];
 retention:'preserve_all_refuse_at_quota';automatic_restart:false;provider_capacity_verified:false;wire_receipt_verified:false;
 market_wide:false;qualified:false;live_entry_authorized:false};
const integer=(n:unknown):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0;
const stamp=(n:unknown):n is number=>integer(n)&&n>0&&n<4102444800000;
export function validDurableJob(x:Job,account:string){
 try{
 return x.version==='pcr-durable-recorder-v1'&&x.account_id===account&&/^[a-f0-9]{32}$/.test(x.job_id)&&
 ['running','completed','stopped','interrupted'].includes(x.state)&&[x.started_ms,x.deadline_ms,x.updated_ms].every(stamp)&&
 x.started_ms<x.deadline_ms&&x.updated_ms>=x.started_ms&&integer(x.capture_limit)&&x.capture_limit>=1&&x.capture_limit<=512&&
 integer(x.captured)&&x.captured<=x.capture_limit&&x.retention==='preserve_all_refuse_at_quota'&&x.automatic_restart===false&&
 x.provider_capacity_verified===false&&x.wire_receipt_verified===false&&x.market_wide===false&&x.qualified===false&&x.live_entry_authorized===false&&
 Array.isArray(x.coverage)&&x.coverage.length>=1&&x.coverage.length<=32&&
 new Set(x.coverage.map(r=>JSON.stringify([r.underlying,r.exchange]))).size===x.coverage.length&&
 x.coverage.every(r=>typeof r.underlying==='string'&&r.underlying.length>0&&['NFO','BFO'].includes(r.exchange)&&
  [r.attempts_saved,r.unique_snapshots,r.duplicates].every(integer)&&r.attempts_saved===r.unique_snapshots+r.duplicates&&
  (r.attempts_saved===0?r.last_saved_ms===null:stamp(r.last_saved_ms)&&r.last_saved_ms>=x.started_ms&&r.last_saved_ms<=x.updated_ms))&&
 x.coverage.reduce((n,r)=>n+r.attempts_saved,0)===x.captured;
 }catch{return false;}
}
export function PcrDurableRecorder({account}:{account:string}){
 const [job,setJob]=useState<Job|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const lock=useRef(false);
 async function act(kind:'start'|'refresh'|'stop'){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError('');
  try{
   let x:Job|null;
   if(kind==='start')x=await api.post<Job>(base+'/durable-recording',{account_id:account});
   else{
    if(kind==='stop'){
     if(!job)return;
     await api.post(base+'/durable-recording-stop',{account_id:account,job_id:job.job_id});
    }
    const r=await api.get<{account_id:string;job:Job|null}>(base+'/durable-recording?'+new URLSearchParams({account_id:account}));
    if(r.account_id!==account)throw new Error('Recorder account mismatch');
    x=r.job;
   }
   if(x!==null&&!validDurableJob(x,account))throw new Error('Recorder evidence could not be verified');
   setJob(x);
  }catch(e){setError(e instanceof Error?e.message:'Durable recording unavailable');}
  finally{lock.current=false;setBusy(false);}
 }
 useEffect(()=>{
  if(job?.state!=='running')return;
  const timer=setInterval(()=>void act('refresh'),10000);
  return()=>clearInterval(timer);
 },[job?.job_id,job?.state,account]);
 return <section className="pcr-coverage" aria-label="Authorized durable PCR recorder">
  <h4>Durable chain recorder</h4>
  <p>Repeated server-side captures of approved stock/index scopes. Requires reviewed retention and physical-storage permission, a valid authenticated session, and available archive capacity. Stops on quota, authorization failure or session end. No automatic deletion, restart or orders.</p>
  <button type="button" disabled={busy||job?.state==='running'} onClick={()=>void act('start')}>Start approved recording</button>
  <button type="button" disabled={busy} onClick={()=>void act('refresh')}>Refresh recording status</button>
  <button type="button" disabled={busy||job?.state!=='running'} onClick={()=>void act('stop')}>Stop approved recording</button>
  {error&&<p role="alert">{error}</p>}
  {job&&<><p role="status">{job.state} · {job.captured}/{job.capture_limit} saved attempts · {job.coverage.length} enrolled scopes</p>
   {job.reason&&<p>{job.reason}</p>}
   <table><caption>Durable observation coverage (not market-wide)</caption><thead><tr><th>Scope</th><th>New snapshots</th><th>Duplicates</th></tr></thead>
   <tbody>{job.coverage.map(r=><tr key={r.exchange+':'+r.underlying}><th>{r.underlying} · {r.exchange}</th><td>{r.unique_snapshots}</td><td>{r.duplicates}</td></tr>)}</tbody></table>
   <p>Saved observations are available to existing replay tools. Wire receipt and exchange completeness remain unverified.</p>
  </>}
 </section>;
}
