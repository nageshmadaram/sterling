import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';

export type MetadataKind='universe_sweep'|'stream_repeat';
export type JobMetadata={version:'pcr-job-metadata-v1';account_id:string;kind:MetadataKind;job_id:string;
 started_ms:number;updated_ms:number;planned:number;checkpointed:number;state:'running'|'completed'|'stopped'|'interrupted';
 ended_ms:number|null;automatic_restart:false;contains_market_data:false};
const integer=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v);
const stamp=(v:unknown):v is number=>integer(v)&&v>0&&v<4102444800000;
export function validJobMetadata(x:JobMetadata,account:string,kind:MetadataKind){
 try{return x.version==='pcr-job-metadata-v1'&&x.account_id===account&&x.kind===kind&&/^[a-f0-9]{32}$/.test(x.job_id)&&
 stamp(x.started_ms)&&stamp(x.updated_ms)&&x.updated_ms>=x.started_ms&&integer(x.planned)&&x.planned>=1&&
 x.planned<=(kind==='universe_sweep'?1024:32)&&integer(x.checkpointed)&&x.checkpointed>=0&&x.checkpointed<=x.planned&&
 ['running','completed','stopped','interrupted'].includes(x.state)&&
 (x.state==='running'?x.ended_ms===null:stamp(x.ended_ms)&&x.ended_ms>=x.started_ms&&x.ended_ms===x.updated_ms)&&
 (x.state!=='completed'||x.checkpointed===x.planned)&&x.automatic_restart===false&&x.contains_market_data===false;
 }catch{return false;}
}
export function PcrJobMetadata({account,kind}:{account:string;kind:MetadataKind}){
 const [value,setValue]=useState<JobMetadata|null>(null),[checked,setChecked]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const generation=useRef(0),lock=useRef(false);
 useEffect(()=>{generation.current++;lock.current=false;setValue(null);setChecked(false);setBusy(false);setError('');return()=>{generation.current++;};},[account,kind]);
 async function refresh(){
  if(lock.current)return;
  lock.current=true;const run=generation.current;setBusy(true);setError('');setValue(null);setChecked(false);
  try{
   const x=await api.get<{account_id:string;kind:MetadataKind;metadata:JobMetadata|null}>('/api/v1/kite/research-workspace/pcr/job-metadata?'+new URLSearchParams({account_id:account,kind}));
   if(x.account_id!==account||x.kind!==kind||(x.metadata!==null&&!validJobMetadata(x.metadata,account,kind)))throw new Error('Recovered metadata scope or coverage invalid');
   if(run===generation.current){setValue(x.metadata);setChecked(true);}
  }catch(e){if(run===generation.current)setError(e instanceof Error?e.message:'Operational metadata unavailable');}
  finally{if(run===generation.current){lock.current=false;setBusy(false);}}
 }
 return <div>
  <button type="button" disabled={busy} onClick={()=>void refresh()}>Check saved {kind==='universe_sweep'?'scan':'stream'} progress</button>
  {error&&<p role="alert">{error}</p>}
  {checked&&!value&&<p>No saved progress for the current grant.</p>}
  {value&&<div aria-label="Recovered operational metadata">
   <p role="status">{value.checkpointed}/{value.planned} checkpointed {kind==='universe_sweep'?'scopes':'cycles'} · {value.state}</p>
   <p>Last checkpoint: {new Date(value.updated_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})}. Job {value.job_id.slice(0,12)}.</p>
   <p>{value.state==='running'?'Writer lease is active; this does not prove a current market feed. Refresh the current job to reconnect.':value.state==='interrupted'?'Abandoned or interrupted job; uncheckpointed work is unknown. No automatic resume.':'Terminal operational record; no automatic resume.'} No recovered quote prices or signal cards.</p>
  </div>}
 </div>;
}
