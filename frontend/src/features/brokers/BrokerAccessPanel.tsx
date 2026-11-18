import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import './brokers.css';

type Grant={id:string;username:string;enabled:boolean;revision:number;expires_at_ms:number|null};
export function BrokerAccessPanel(){
  const [open,setOpen]=useState(false),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const query=useQuery({queryKey:['native-broker-access-users'],enabled:open,queryFn:async()=>{const r=await api.get<{users:Grant[]}>('/api/v1/brokers/access/users');if(!Array.isArray(r.users))throw new Error('Broker permissions could not be read.');return r.users;},retry:false,refetchOnWindowFocus:false});
  return <section className="broker-access" aria-label="Multi-broker login access"><header><div><h3>Multi-broker login</h3><p>Allow regular Sterling users to connect Upstox, FYERS and Dhan. This is separate from Kite login and never enables order routing. Users also need trading-workspace access.</p></div><button type="button" className="broker-button" onClick={()=>setOpen(!open)}>{open?'Close broker access':'Manage broker access'}</button></header>
    {open&&<>{query.isFetching&&<p role="status">Loading broker permissions…</p>}{(error||query.isError)&&<p role="alert">{error||'Unable to read broker access. Reload to retry.'}</p>}{!query.isError&&query.data?.map(user=><div className="broker-access__row" key={user.id}><div><strong>{user.username}</strong><p>{user.enabled?'Multi-broker login allowed':'Multi-broker login not allowed'}{user.expires_at_ms?' · Expires '+new Date(user.expires_at_ms).toLocaleString('en-IN'):''}</p></div><button className="broker-button" disabled={!!busy} onClick={async()=>{setBusy(user.id);setError('');try{await api.put('/api/v1/brokers/access/'+encodeURIComponent(user.id),{enabled:!user.enabled,expires_at_ms:null,revision:user.revision});await query.refetch();}catch(cause){setError(cause instanceof Error?cause.message:'Broker access could not be saved.');}finally{setBusy('');}}}>{busy===user.id?'Saving…':user.enabled?'Revoke broker login':'Allow broker login'}</button></div>)}</>}
  </section>;
}
