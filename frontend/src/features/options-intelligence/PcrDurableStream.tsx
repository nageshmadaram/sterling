import {useRef,useState} from 'react';
import {api} from '../../utils/api';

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
export function PcrDurableStream({account,onSaved}:{account:string;onSaved:()=>void}){
 const [busy,setBusy]=useState(false),[reply,setReply]=useState<Reply|null>(null),[error,setError]=useState('');
 const lock=useRef(false);
 async function run(){
  if(lock.current)return;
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
  <p>One bounded capture of up to 32 approved contracts already present on the existing ticker. Requires reviewed retention, storage and publication authority. Results are historical sampled research, not fills or qualified entries. No retry or new subscriptions.</p>
  <button type="button" disabled={busy} onClick={()=>void run()}>{busy?'Recording and evaluating…':'Run approved durable stream cycle'}</button>
  {error&&<p role="alert">{error}</p>}
  {reply&&<><p role="status">{reply.saved}/{reply.enrolled} saved research results · {reply.results.filter(r=>r.status==='candidate').length} candidates · 0 qualified</p>
   <p>Capture {reply.capture_id.slice(0,12)} · Saved historical opportunities contains the candidate and WAIT cards.</p></>}
 </section>;
}
