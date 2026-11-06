import {useState} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';

type Person={id:string;username:string;active:boolean};
type Connection={client_id:string;configured:boolean;connected:boolean;needs_reconnect:boolean};
export function AssignedGitHub({person}:{person:Person}){
 const cache=useQueryClient();
 const path='/api/v1/ops/github-connections/'+encodeURIComponent(person.id);
 const key=['admin-github',person.id];
 const status=useQuery({queryKey:key,queryFn:()=>api.get<Connection>(path),retry:false});
 const [clientId,setClientId]=useState('');
 const save=useMutation({mutationFn:()=>api.put(path,{client_id:clientId.trim()}),onSuccess:()=>{
  setClientId('');void cache.invalidateQueries({queryKey:key});
  void cache.invalidateQueries({queryKey:['sterling-github-connection']});
  void cache.invalidateQueries({queryKey:['sterling-delivery-view']});
 }});
 return <article className="admin-connection"><h3>{person.username} · GitHub</h3>
  {status.isLoading&&<p role="status">Loading connection…</p>}
  {status.isError&&<p role="alert">Could not read this connection.</p>}
  {status.data&&<><p>{status.data.connected?'GitHub connected':status.data.needs_reconnect?'User needs to reconnect':'Not connected'}</p>
   <p>Public Client ID: {status.data.client_id||'Not assigned'}</p>
   <form className="admin-secret-form" onSubmit={e=>{e.preventDefault();save.mutate();}}>
    <label>GitHub App client ID<input value={clientId} onChange={e=>setClientId(e.target.value)} placeholder="Paste a public Client ID" autoComplete="off" spellCheck={false}/></label>
    <button className="bac-btn bac-btn-primary" disabled={save.isPending||!/^Iv(?:1\.|23)[A-Za-z0-9]{6,100}$/.test(clientId.trim())}>Save assigned Client ID</button>
   </form></>}
  {save.isError&&<p role="alert">Client ID could not be saved. Check the value and retry.</p>}
  {save.isSuccess&&<p role="status">Assigned. This user must approve GitHub sign-in themselves.</p>}
 </article>;
}
export function GitHubConnections({users}:{users:Person[]}){
 const [selected,setSelected]=useState('');
 const active=users.filter(u=>u.active);
 const person=active.find(u=>u.id===selected)||active[0];
 return <section className="admin-wide"><h2>GitHub connections</h2>
  <p>Assign a public Client ID to a Sterling user, like assigning a broker connection. You cannot approve GitHub sign-in for them.</p>
  <p>In Users → Access → Integration settings, enable Visible to let the user connect. Allow Add/Edit connections if they may save their own Client ID.</p>
  {active.length?<><label>Assigned Sterling user<select value={person?.id||''} onChange={e=>setSelected(e.target.value)}>{active.map(u=><option key={u.id} value={u.id}>{u.username}</option>)}</select></label>
   {person&&<AssignedGitHub key={person.id} person={person}/>}</>:<p>No active users.</p>}
 </section>;
}
