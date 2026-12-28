/** Read state only. Never turns an unsuccessful response into an empty result. */
export function ArcReadState({label,pending=false,empty=false,retry,busy=false,error,detail}:{label:string;pending?:boolean;empty?:boolean;retry?:()=>unknown;busy?:boolean;error?:unknown;detail?:string}){
 const denied=(error as {status?:number}|null)?.status===403;
 return <section className="su-read-state" role={pending||empty?'status':'alert'} aria-busy={pending||busy}>
  <h3>{pending?`Loading ${label}…`:denied?'Access unavailable':empty?label:`${label} unavailable`}</h3>
  {pending?<div className="su-read-skeleton" aria-hidden="true"><i/><i/><i/></div>:<><p>{detail||(denied?`You don’t have access to ${label}.`:empty?'No records for this instrument.':'No data received.')}</p>{retry&&!denied&&<button type="button" disabled={busy} onClick={()=>void retry()}>{empty?'Refresh':'Retry'}</button>}</>}
 </section>;
}
