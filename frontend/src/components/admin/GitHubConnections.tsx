import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';
import type {ConfigurationCapabilities} from '../../hooks/useConfigurationCapabilities';
import {GitHubConnection} from '../kite/DeliveryFlowView';
type Person={id:string;username:string;active:boolean};
export function AssignedGitHub({person,onAccess}:{person:Person;currentUserId?:string;onAccess?:()=>void}){
 const client=useQueryClient();
 const key=['admin-configuration',person.id];
 const policy=useQuery({queryKey:key,
  queryFn:()=>api.get<ConfigurationCapabilities>(`/api/v1/auth/users/${encodeURIComponent(person.id)}/configuration-access`),
  staleTime:5000,refetchInterval:10000,refetchOnWindowFocus:true,retry:false});
 const permitted=policy.data?.user_id===person.id && policy.data.active===true;
 const administrator=permitted && policy.data?.administrator===true;
 const visible=permitted && policy.data?.sections?.releases?.visible===true;
 const save=useMutation({mutationFn:(next:boolean)=>{
  if(!policy.data||!permitted)throw new Error('Releases access unavailable');
  // Keep optional release actions only when the section remains enabled.
  const grants=next?(policy.data.sections.releases.grants||[]).map(
   ({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})):[];
  return api.put<ConfigurationCapabilities>(
   `/api/v1/auth/users/${encodeURIComponent(person.id)}/configuration-access`,
   {section:'releases',visible:next,grants,expected_revision:policy.data.revision});
 },onSuccess:(data)=>{
  client.setQueryData(key,data);
  void client.invalidateQueries({queryKey:['admin-directory']});
  void client.invalidateQueries({queryKey:['sterling-configuration-capabilities']});
 }});
 return <article className="admin-connection">
  <h3>{person.username} · Releases access</h3>
  <p>Allow this user to open Releases. They connect their own GitHub account through GitHub authorization; neither their identity nor private credentials are managed by administrators.</p>
  {policy.isLoading&&<p role="status">Checking Releases access…</p>}
  {policy.isError&&<p role="alert">Could not verify this user's access. <button type="button" onClick={()=>void policy.refetch()}>Retry</button></p>}
  {administrator&&<p role="status">Administrator access to Releases is already enabled. Connect your own GitHub account from the Releases page.</p>}
  {permitted&&!administrator&&<label className="admin-connection-toggle">
   <input type="checkbox" aria-label={`Show Releases page for ${person.username}`}
    checked={!!visible} disabled={save.isPending}
    onChange={event=>save.mutate(event.target.checked)}/>
   Show Releases page
  </label>}
  {save.isPending&&<p role="status">Updating Releases permission…</p>}
  {save.isSuccess&&<p role="status">Releases visibility saved. This does not grant GitHub repository membership or release-publishing authority.</p>}
  {save.isError&&<p role="alert">Releases access could not be saved. Refresh the user's permissions before retrying.</p>}
  {onAccess&&<button type="button" className="bac-btn" onClick={onAccess}>Advanced access settings</button>}
 </article>;
}
export function GitHubConnections(_props:{users:Person[];currentUserId?:string}){
 return <section className="admin-wide"><h2>GitHub connection</h2><GitHubConnection/></section>;
}

export function GitHubAccessSummary({userId,onEdit,onConfigure}:{userId:string;onEdit:()=>void;onConfigure?:()=>void}){
 const query=useQuery({queryKey:['admin-configuration',userId],queryFn:()=>api.get<ConfigurationCapabilities>(`/api/v1/auth/users/${encodeURIComponent(userId)}/configuration-access`),staleTime:5000,refetchInterval:10000,refetchOnWindowFocus:true,retry:false});
 const policy=query.data;
 const valid=policy?.user_id===userId&&typeof policy.active==='boolean'&&typeof policy.administrator==='boolean'&&typeof policy.sections?.releases?.visible==='boolean';
 const status=query.isError||(!query.isLoading&&!valid)?'Unavailable':query.isLoading?'Checking…':!policy?.active?'Inactive':policy?.administrator?'Administrator':policy?.sections?.releases?.visible?'Enabled':'Disabled';
 return <span className="directory-github-access" data-enabled={status==='Enabled'||status==='Administrator'}>Releases<strong>{status}</strong><button type="button" onClick={onEdit}>{'Edit Releases access'}</button>{status==='Unavailable'&&<button type="button" onClick={()=>void query.refetch()}>Retry GitHub access</button>}</span>;
}
