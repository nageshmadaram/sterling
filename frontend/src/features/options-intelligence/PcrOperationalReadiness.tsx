import {useRef,useState} from 'react';
import {api} from '../../utils/api';

type Readiness={account_id:string;observed_ms:number;active_account_matches:boolean;connected_real_account:boolean;
 shared_ticker_connected:boolean;shared_subscribed_tokens:number|null;last_tick_age_ms:number|null;archive_capacity_available:boolean;
 provider_entitlement_verified:false;provider_capacity_verified:false;retention_authorized:false;automatic_recording:false;
 market_wide:false;qualified:false;live_entry_authorized:false;blockers:string[]};
function valid(x:Readiness,account:string){
 try{
  return x.account_id===account&&Number.isSafeInteger(x.observed_ms)&&x.observed_ms>0&&
    [x.active_account_matches,x.connected_real_account,x.shared_ticker_connected,x.archive_capacity_available].every(v=>typeof v==='boolean')&&
    [x.shared_subscribed_tokens,x.last_tick_age_ms].every(v=>v===null||Number.isSafeInteger(v)&&v>=0)&&
    (!x.connected_real_account||x.active_account_matches)&&(!x.shared_ticker_connected||x.connected_real_account)&&
    (x.shared_ticker_connected||x.shared_subscribed_tokens===null&&x.last_tick_age_ms===null)&&
    [x.provider_entitlement_verified,x.provider_capacity_verified,x.retention_authorized,x.automatic_recording,x.market_wide,x.qualified,x.live_entry_authorized].every(v=>v===false)&&
    Array.isArray(x.blockers)&&x.blockers.length>0&&x.blockers.every(v=>typeof v==='string'&&v.length>0);
 }catch{return false;}
}
export function PcrOperationalReadiness({account}:{account:string}){
 const [result,setResult]=useState<Readiness|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const lock=useRef(false);
 async function check(){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError('');setResult(null);
  try{
   const x=await api.get<Readiness>('/api/v1/kite/research-workspace/pcr/operational-readiness?'+new URLSearchParams({account_id:account}));
   if(!valid(x,account))throw new Error('Operational evidence scope or safety flags not verified');
   setResult(x);
  }catch(e){setError(e instanceof Error?e.message:'Operational status unavailable');}
  finally{lock.current=false;setBusy(false);}
 }
 const yn=(v:boolean)=>v?'Observed':'Not confirmed';
 return <section className="pcr-coverage" aria-label="PCR operational readiness">
  <h4>Operational readiness</h4>
  <button type="button" disabled={busy} onClick={()=>void check()}>{busy?'Checking…':'Check broker and recorder readiness'}</button>
  {error&&<p role="alert">{error}</p>}
  {result&&<><p>Local server state at {new Date(result.observed_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST. No new subscriptions or broker request.</p>
  <dl>
   <div><dt>Selected active account</dt><dd>{yn(result.active_account_matches)}</dd></div>
   <div><dt>Connected non-paper account</dt><dd>{yn(result.connected_real_account)}</dd></div>
   <div><dt>Existing shared ticker connected</dt><dd>{yn(result.shared_ticker_connected)}</dd></div>
   <div><dt>Subscribed tokens</dt><dd>{result.shared_subscribed_tokens??'Unavailable'}</dd></div>
   <div><dt>Local last tick age (ms)</dt><dd>{result.last_tick_age_ms??'Unavailable'}</dd></div>
   <div><dt>Logical archive capacity</dt><dd>{yn(result.archive_capacity_available)}</dd></div>
   <div><dt>Provider entitlement / retention authorization</dt><dd>Unverified</dd></div>
   <div><dt>Automatic recording / live entries</dt><dd>Not authorized</dd></div>
  </dl><ul>{result.blockers.map(b=><li key={b}>{b}</li>)}</ul></>}
 </section>;
}
