import {PcrSignalRow} from './PcrSignalRow';
import {readScalpObservation} from './pcrScalpObservation';
import {useEffect,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {PcrScalpObservationCard} from './PcrScalpObservationCard';
import {freshScalpRows,validScalpProgress,type ScalpProgress} from './pcrScalpProgress';

export function PcrScalpProgress({account,enabled,compact=false}:{account:string;enabled:boolean;compact?:boolean}){
 const [now,setNow]=useState(Date.now);
 useEffect(()=>{
  const update=()=>setNow(Date.now());
  update();
  if(!enabled)return;
  const timer=setInterval(update,250);
  window.addEventListener('focus',update);document.addEventListener('visibilitychange',update);
  return()=>{clearInterval(timer);window.removeEventListener('focus',update);document.removeEventListener('visibilitychange',update);};
 },[enabled,account]);
 const progress=useQuery({
  queryKey:['pcr-scalp-capture-progress',account],enabled,
  queryFn:async({signal})=>{
   const x=await api.get<ScalpProgress>('/api/v1/kite/research-workspace/pcr/scalp-capture-progress?'+new URLSearchParams({account_id:account}),{signal});
   if(!validScalpProgress(x,account))throw Error('Scalp capture scope or provenance unavailable');
   return x;
  },refetchInterval:1000,refetchIntervalInBackground:false,retry:false,staleTime:0,
 });
 const data=enabled&&!progress.isError?progress.data:undefined;
 const fresh=freshScalpRows(data,now);
 if(compact)return <>
  {enabled&&progress.isError&&<p role="alert">Scalp feed unavailable.</p>}
  {fresh.map(r=><PcrSignalRow key={r.symbol} contract={r.symbol} expiry={r.expiry} mode="Scalp" state="Provisional"
    time={r.signal?.callback_ms} entry={readScalpObservation(r.signal)?.entry_reference} cap={r.signal?.entry_cap} quantity={r.signal?.quantity}/>)}
 </>;
 return <section className="pcr-signal-workspace" aria-label="Provisional Scalp observations">
  {!compact&&<><div className="pcr-signal-line"><h3>Scalp capture observations</h3><small>{fresh.length} provisional</small></div>
  <p className="pcr-intel-note">First decision window of each authorized active capture. Observations expire after 3 seconds. Not confirmed trades or final saved outcomes.</p></>}
  {!enabled?<p role="status">Regular session and approved capture required.</p>:
   progress.isError?<p role="status">Capture progress unavailable. No current observations shown.</p>:
   progress.isPending?<p role="status">Checking active capture…</p>:
   !data?.capture_id?<p role="status">No active authorized capture.</p>:
   <p role="status">{data.rows.length} enrolled contracts · {data.rows.filter(r=>r.state==='collecting').length} collecting · {fresh.length} current provisional observations.</p>}
  {fresh.map(r=><PcrScalpObservationCard key={data!.capture_id+':'+r.symbol} underlying={r.underlying}
   symbol={r.symbol} expiry={r.expiry} side={r.side} signal={r.signal} statusText="Provisional">
    <p>Capture still in progress. A later continuity, storage or authorization failure can invalidate the observation. No order or actual fill.</p>
   </PcrScalpObservationCard>)}
 </section>;
}
