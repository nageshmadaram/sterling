import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import type {AccountTier} from '../kite/SterlingUsersPanel';
import {TIER_LABELS} from '../kite/SterlingUsersPanel';
import './EntitlementTopology.css';

type Feature='kite'|'radio'|'tv';
type Snapshot={user_id:string;revision:number;tier:AccountTier|'admin';
 features:Record<Feature,boolean>;visibility:Record<Feature,boolean>};
const explanations={
 identity:'The single designated administrator authenticates independently. There is no second administrator role.',
 tier:'The account tier limits eligibility. It does not create a workspace grant or enable broker execution.',
 features:'Kite, Echo and Space are controlled by separate durable, server-side feature grants and menu visibility.',
 configuration:'Pro+ may change only the resource-scoped configuration actions assigned by Admin. Saved-secret reveal requires a separate MFA-bound path and is unavailable in legacy flows.',
 safety:'Live broker execution is never authorized by a subscription tier, visual status or account-management setting.',
} as const;
type Selected=keyof typeof explanations;
const labels:Record<Selected,string>={
 identity:'Administrator',tier:'Account tier',features:'Workspace grants',
 configuration:'Edit authority',safety:'Execution safety',
};
export function EntitlementTopology({userId,tier}:{userId:string;tier:AccountTier|'admin'}){
 const [selected,setSelected]=useState<Selected>('tier');
 const query=useQuery({queryKey:['admin-features',userId],
  queryFn:()=>api.get<Snapshot>(`/api/v1/auth/users/${encodeURIComponent(userId)}/features`),
  staleTime:5_000,refetchInterval:10_000,retry:false});
 const p=query.isError?undefined:query.data;
 const currentTier=p?.tier||tier;
 const workspaces=p?(['kite','radio','tv'] as Feature[])
  .filter(key=>p.features[key]&&p.visibility[key]&&!(currentTier==='basic'&&key==='kite')):[];
 return <section className="entitlement-topology" aria-label="Account authorization topology">
  <div className="entitlement-topology-head"><div><span className="entitlement-topology-kicker">PERMISSION TOPOLOGY · READ-ONLY</span>
   <h3>How this account receives access</h3><p>Each layer must be independently authorized; no graphical state enables execution.</p></div>
   <span className="entitlement-topology-revision">{p?`Policy revision ${p.revision}`:'Policy unverified'}</span></div>
  <div className="entitlement-topology-body">
   <svg viewBox="0 0 680 205" role="img" aria-labelledby="entitlement-title entitlement-desc" preserveAspectRatio="xMidYMid meet">
    <title id="entitlement-title">Sterling account authorization layers</title>
    <desc id="entitlement-desc">Designated administrator assigns a tier, then independent feature and configuration grants. Live execution remains blocked regardless of account tier.</desc>
    <defs><linearGradient id="entitlement-node" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stopColor="#a1b8e5"/><stop offset="100%" stopColor="#5270ac"/></linearGradient>
      <linearGradient id="entitlement-final" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stopColor="#c58f7a"/><stop offset="100%" stopColor="#974b47"/></linearGradient>
    </defs>
    {[140,274,408,542].map(x=><g key={x}><path d={`M${x} 92 H${x+26}`} stroke="currentColor" opacity=".28" strokeWidth="2"/>
      <path d={`M${x+19} 85 L${x+27} 92 L${x+19} 99`} fill="none" stroke="currentColor" opacity=".4" strokeWidth="2"/></g>)}
    {(['identity','tier','features','configuration','safety'] as const).map((node,i)=>{
      const x=12+i*134,chosen=selected===node;
      return <g key={node}>
       <rect x={x+3} y={65} width="125" height="65" rx="15" fill="currentColor" opacity=".13"/>
       <rect x={x} y={59} width="125" height="65" rx="15"
        fill={node==='safety'?'url(#entitlement-final)':'url(#entitlement-node)'}
        stroke={chosen?'#ec9a56':'rgba(255,255,255,.3)'} strokeWidth={chosen?3:1}/>
       <text x={x+62} y="79" textAnchor="middle" fill="white" fontSize="10.5" fontWeight="700">{labels[node]}</text>
       <text x={x+62} y="102" textAnchor="middle" fill="white" fontSize="13" fontWeight="800">{i===0?'ONE ADMIN':
         i===1?currentTier==='admin'?'ADMIN':currentTier==='pro_plus'?'PRO+':currentTier.toUpperCase():
         i===2?p?workspaces.length+' GRANTED':'UNKNOWN':
         i===3?currentTier==='admin'?'ADMIN':currentTier==='pro_plus'?'SCOPED':'DENIED':'NO-GO'}</text>
       <text x={x+62} y="150" textAnchor="middle" fill="currentColor" fontSize="10.5" opacity=".8">
         {i===0?'Identity + sessions':i===1?'Eligibility':i===2?'Separately enabled':i===3?'Scoped actions':'Independent gates'}
       </text>
      </g>;
    })}
    <text x="340" y="188" fill="currentColor" fontSize="10" textAnchor="middle" opacity=".65">
      SOURCE: Sterling server policy · not a live trading authorization graph
    </text>
   </svg>
   <div className="entitlement-topology-inspector"><div className="entitlement-topology-selector" role="group" aria-label="Inspect authorization layer">
     {(Object.keys(labels) as Selected[]).map(id=><button type="button" key={id} aria-pressed={selected===id}
      onClick={()=>setSelected(id)}>{labels[id]}</button>)}</div>
    <strong>{labels[selected]}</strong><p>{explanations[selected]}</p>
    {selected==='features'&&<p>{p?
      `Server-authorized workspaces: ${workspaces.length?workspaces.map(v=>v==='kite'?'Kite':v==='radio'?'Echo':'Space').join(', '):'none'}. A hidden workspace remains inaccessible.`:
      'Grant inventory not yet verified. Refresh the feature policy before making changes.'}</p>}
    {selected==='tier'&&<p>{p?currentTier==='admin'?'Sole designated administrator':
      TIER_LABELS[currentTier as AccountTier]:'Displayed tier is provisional until the server policy loads.'}</p>}
    {query.isError&&<p role="alert">Authorization topology could not verify current grants. No access inferred.</p>}
   </div>
  </div>
 </section>;
}
