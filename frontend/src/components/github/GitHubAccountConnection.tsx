import {useEffect,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';

type Connection={connected:boolean;configured:boolean;can_connect?:boolean;access_allowed?:boolean;
 needs_reconnect?:boolean;login?:string|null;error?:string|null};
type Authorization={authorization_url:string};

/** Do not follow an arbitrary URL returned by an endpoint or reverse proxy. */
export function safeGitHubAuthorizationUrl(value:unknown):value is string{
 if(typeof value!=='string'||value.length>2048)return false;
 try{
  const url=new URL(value);
  return url.origin==='https://github.com'&&url.pathname==='/login/oauth/authorize'
   &&/^[A-Za-z0-9_-]{32,128}$/.test(url.searchParams.get('state')||'')
   &&/^[A-Za-z0-9_-]{43}$/.test(url.searchParams.get('code_challenge')||'')
   &&url.searchParams.get('code_challenge_method')==='S256'
   &&url.searchParams.get('redirect_uri')==='https://www.sterlinghq.me/api/v1/ops/github-connection/callback'
   &&/^(?:Iv1\.|Iv23)[A-Za-z0-9]{6,100}$/.test(url.searchParams.get('client_id')||'')
   &&!url.username&&!url.password&&!url.hash;
 }catch{return false;}
}

export function GitHubAccountConnection(){
 const client=useQueryClient();
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [result,setResult]=useState('');
 const status=useQuery({queryKey:['sterling-github-connection'],
  queryFn:()=>api.get<Connection>('/api/v1/ops/github-connection'),
  staleTime:30_000,refetchInterval:30_000,refetchIntervalInBackground:false,retry:false,
 });
 useEffect(()=>{
  const url=new URL(window.location.href);
  const outcome=url.searchParams.get('github');
  if(!['connected','failed','denied','access-denied'].includes(outcome||''))return;
  setResult(outcome==='connected'?'GitHub returned to Sterling. Verifying your account…':
   outcome==='denied'?'GitHub authorization was cancelled.':
   outcome==='access-denied'?'Your Sterling Releases permission changed.':'GitHub could not be linked. Try again.');
  url.searchParams.delete('github');
  window.history.replaceState(window.history.state,'',url);
  void client.invalidateQueries({queryKey:['sterling-github-connection']});
 },[client]);

 const connect=async()=>{
  if(busy||status.data?.can_connect!==true||status.data?.access_allowed===false)return;
  setBusy(true);setError('');setResult('');
  try{
   const authorization=await api.post<Authorization>('/api/v1/ops/github-connection/start',{});
   if(!safeGitHubAuthorizationUrl(authorization.authorization_url)){
    throw new Error('Unexpected GitHub authorization URL');
   }
   window.location.assign(authorization.authorization_url);
  }catch{
   setError('GitHub authorization could not start. Confirm your Sterling access and try again.');
   setBusy(false);
  }
 };
 const disconnect=async()=>{
  if(busy)return;
  setBusy(true);setError('');setResult('');
  try{
   await api.delete('/api/v1/ops/github-connection');
   client.removeQueries({queryKey:['sterling-pr-report']});
   client.removeQueries({queryKey:['sterling-delivery-view']});
   client.removeQueries({queryKey:['sterling-release-tracker-index']});
   await client.invalidateQueries({queryKey:['sterling-github-connection']});
   setResult('GitHub disconnected from your Sterling account.');
  }catch{setError('Could not disconnect GitHub. Try again.');}
  finally{setBusy(false);}
 };
 if(status.isLoading)return <p className="github-account-connection" role="status">Checking your GitHub connection…</p>;
 if(status.isError)return <div className="github-account-connection"><p role="alert">GitHub connection status is unavailable.</p>
  <button type="button" onClick={()=>void status.refetch()}>Retry</button></div>;
 if(status.data?.access_allowed===false)return <p className="github-account-connection">Ask your Sterling administrator to enable Releases access for your account.</p>;
 const connected=status.data?.connected===true;
 return <div className="github-account-connection">
  <div className="github-account-connection__status">
   <strong>{connected?'GitHub connected':'Your GitHub account'}</strong>
   <p>{connected?<>Connected as <b>@{status.data?.login||'GitHub user'}</b>. Repository access is limited by your own GitHub permissions.</>:
   'Connect your GitHub account securely. No private keys, access-token copying or setup forms.'}</p>
  </div>
  {status.data?.configured===false?<p role="status">GitHub sign-in is not yet configured on the Sterling server. The operator must register the App once; individual users never handle credentials.</p>:
   connected?<button type="button" className="github-account-connection__secondary" disabled={busy} onClick={()=>void disconnect()}>{busy?'Disconnecting…':'Disconnect GitHub'}</button>:
    <button type="button" className="github-account-connection__primary" disabled={busy||status.data?.can_connect!==true} onClick={()=>void connect()}>
     {busy?'Opening GitHub…':'Continue with GitHub'}
    </button>}
  {status.data?.needs_reconnect&&<p role="status">Your previous GitHub authorization expired or was revoked. Connect again.</p>}
  {status.data?.error&&<p role="status">{status.data.error}</p>}
  {result&&<p role="status">{connected&&result.startsWith('GitHub returned')?'GitHub connection verified.':result}</p>}
  {error&&<p role="alert">{error}</p>}
  {!connected&&status.data?.can_connect&&<p className="github-account-connection__footnote">GitHub will ask for authorization, then return you to Sterling. You must already have access to the private repository.</p>}
 </div>;
}
