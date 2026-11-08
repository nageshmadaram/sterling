import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import type {ConfigurationCapabilities} from '../../hooks/useConfigurationCapabilities';
import {GitHubConnection} from '../kite/DeliveryFlowView';
type Person={id:string;username:string;active:boolean};
export function AssignedGitHub({person,onAccess}:{person:Person;currentUserId?:string;onAccess?:()=>void}){
 return <article className="admin-connection"><h3>{person.username} · GitHub viewing access</h3>
  <p>This user uses the admin-managed connection. No personal Client ID, GitHub account or sign-in is needed. Enable GitHub & integrations → Allow GitHub viewing in this user’s access settings to permit PR and CI viewing. Configuration and merging remain admin-only.</p>
  {onAccess&&<button type="button" className="bac-btn" onClick={onAccess}>Open this user’s access settings</button>}
 </article>;
}
export function GitHubConnections(_props:{users:Person[];currentUserId?:string}){
 return <section className="admin-wide"><h2>GitHub connection</h2><GitHubConnection/></section>;
}

export function GitHubAccessSummary({userId,onEdit,onConfigure}:{userId:string;onEdit:()=>void;onConfigure?:()=>void}){
 const query=useQuery({queryKey:['admin-configuration',userId],queryFn:()=>api.get<ConfigurationCapabilities>(`/api/v1/auth/users/${encodeURIComponent(userId)}/configuration-access`),staleTime:5000,refetchInterval:10000,refetchOnWindowFocus:true,retry:false});
 const policy=query.data;
 const valid=policy?.user_id===userId&&typeof policy.active==='boolean'&&typeof policy.administrator==='boolean'&&typeof policy.sections?.integrations?.visible==='boolean';
 const status=query.isError||(!query.isLoading&&!valid)?'Unavailable':query.isLoading?'Checking…':!policy?.active?'Inactive':policy?.administrator?'Administrator':policy?.sections?.integrations?.visible?'Enabled':'Disabled';
 return <span className="directory-github-access" data-enabled={status==='Enabled'||status==='Administrator'}>GitHub<strong>{status}</strong><button type="button" onClick={status==='Administrator'&&onConfigure?onConfigure:onEdit}>{status==='Administrator'?'Manage GitHub connection':'Edit GitHub access'}</button>{status==='Unavailable'&&<button type="button" onClick={()=>void query.refetch()}>Retry GitHub access</button>}</span>;
}
