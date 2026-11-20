import {useConfirm} from '../kite/ConfirmDialog';
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import type { User } from '../kite/SterlingUsersPanel';
import type { KiteAccount } from '../../types/kite';
import './BrokerAccountsStudio.css';
import {BrokerAccessPanel} from '../../features/brokers/BrokerAccessPanel';

const BASE = '/api/v1/admin/brokers';
type Preference = { user_id:string; account_id:string|null; revision:number };
type Inventory = { brokers:KiteAccount[]; preferred_login_by_user?: Record<string,Preference> };
export function BrokerCard({ broker, users, targetUser }: { broker: KiteAccount; users: User[]; targetUser?:string }) {
  const qc = useQueryClient();
  const confirm=useConfirm();
  const loginStatus=useQuery({queryKey:['admin-broker-login',broker.id,broker.user_id],queryFn:()=>api.get<{password_saved:boolean}>(BASE+'/'+encodeURIComponent(broker.id)+'/login-credentials')});
  const inventory=useQuery({queryKey:['admin-brokers'],queryFn:()=>api.get<Inventory>(BASE),retry:false});
  const preferred=inventory.data?.preferred_login_by_user?.[broker.user_id];
  const isPreferred=preferred?.account_id===broker.id;
  const makePreferred=useMutation({mutationFn:()=>api.post(BASE+'/'+encodeURIComponent(broker.id)+'/preferred-login',{
    expected_user_id:broker.user_id,expected_updated_at_ms:broker.updated_at_ms,
    expected_revision:preferred?.revision??0,
  }),onSuccess:()=>{setNotice('Preferred sign-in saved. The user’s active trading account was not changed.');void qc.invalidateQueries({queryKey:['admin-brokers']});}});
  const [editing, setEditing] = useState(false);
  const [label, setLabel] = useState(broker.label);
  const [key, setKey] = useState(''), [secret, setSecret] = useState('');
  const [loginUser,setLoginUser]=useState(broker.kite_user_id||''),[loginPassword,setLoginPassword]=useState('');
  const login=useMutation({mutationFn:()=>api.put(BASE+'/'+encodeURIComponent(broker.id)+'/login-credentials',{username:loginUser,password:loginPassword,expected_user_id:broker.user_id,expected_updated_at_ms:broker.updated_at_ms}),onSuccess:()=>{setLoginPassword('');setNotice('Kite login credentials saved.');void qc.invalidateQueries({queryKey:['admin-broker-login',broker.id]});},onError:()=>setLoginPassword('')});
  const [notice, setNotice] = useState('');
  const [assignee, setAssignee] = useState(targetUser && targetUser!==broker.user_id?targetUser:'');
  const assign = useMutation({ mutationFn: () => api.post<KiteAccount>(BASE + '/' + encodeURIComponent(broker.id) + '/assignment', { user_id: assignee, expected_user_id: broker.user_id, expected_updated_at_ms: broker.updated_at_ms }), onSuccess: changed => { setNotice('Assigned to '+(users.find(u=>u.id===changed.user_id)?.username||changed.user_id)+'. Saved broker session and password cleared; fresh authorized sign-in required.'); setAssignee(''); void qc.invalidateQueries({ queryKey: ['admin-brokers'] }); }, });
  const save = useMutation({ mutationFn: () => api.patch(BASE + '/' + encodeURIComponent(broker.id), {
    label, expected_updated_at_ms: broker.updated_at_ms, ...(key.trim() ? { api_key: key.trim() } : {}), ...(secret.trim() ? { api_secret: secret.trim() } : {}),
  }), onSuccess: () => { setKey(''); setSecret(''); setEditing(false); setNotice('Connection saved. Reconnect from the assigned Kite workspace if credentials changed.'); void qc.invalidateQueries({ queryKey: ['admin-brokers'] }); },
  onError: () => { setKey(''); setSecret(''); } });
  const remove = useMutation({ mutationFn: () => api.delete(BASE + '/' + encodeURIComponent(broker.id)),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin-brokers'] }) });
  return <article className="admin-connection broker-studio__card" aria-label={`Broker connection ${broker.label}`} data-preferred={isPreferred}><div className="admin-connection-heading"><div>
    <span className="broker-studio__provider">Zerodha Kite · SterlingHQ user connection</span>
    <h3>{broker.label}</h3>
    <p>Assigned to <strong>{users.find(user => user.id === broker.user_id)?.username || broker.user_id}</strong></p>
    </div><span className="broker-studio__connection-state" data-stored={broker.connected}>{broker.connected ? 'Session stored · verify with Kite' : 'Sign-in required'}</span></div>
    <div className="broker-studio__flags"><span>{broker.kite_user_id || 'Broker identity not yet verified'}</span>
      {isPreferred && <span className="broker-studio__preferred">Preferred sign-in</span>}
      {broker.is_active && <span className="broker-studio__execution">Active execution selection</span>}
    </div>
    <dl><dt>Broker identity</dt><dd>{broker.kite_user_id || 'Awaiting broker verification'}</dd><dt>Automatic login</dt><dd>{loginStatus.isError?'Unavailable':loginStatus.isLoading?'Checking…':loginStatus.data?.password_saved?'Credentials saved':'Password not saved'}</dd><dt>API credentials</dt><dd>{broker.has_credentials ? 'Configured · masked' : 'Not configured'}</dd></dl>
    <section className="broker-studio__default" aria-label="Preferred login setting">
      <div><strong>Default sign-in</strong><p>{isPreferred ? 'Users will see this profile first when connecting.' : 'Let this user see this account first in the Kite sign-in picker.'} This never changes order or trading routing.</p></div>
      <button className="bac-btn" disabled={isPreferred || makePreferred.isPending || inventory.isLoading || inventory.isError} type="button" onClick={()=>makePreferred.mutate()}>{isPreferred ? 'Preferred' : makePreferred.isPending ? 'Saving…' : 'Make preferred'}</button>
      {makePreferred.error && <p role="alert">{makePreferred.error.message}</p>}
    </section>
    <div className="admin-checks"><button className="bac-btn" onClick={() => { setEditing(!editing); setKey(''); setSecret(''); }}> {editing ? 'Cancel edit' : 'Edit connection'}</button>
      <button className="bac-btn" disabled={remove.isPending} onClick={async() => { if (await confirm({title:`Remove ${broker.label}?`,body:"Removal requires verified clear exposure and pending broker activity.",confirmLabel:"Remove connection",danger:true})) remove.mutate(); }}>Remove connection</button></div>
    <details className="admin-assign-panel"><summary>Change assigned SterlingHQ user</summary><p>Map this Kite profile to another SterlingHQ user. Reassignment requires a verified flat broker account with no pending activity. The broker session AND saved login password are cleared; the new user must authenticate independently.</p>
      <div className="admin-assignees">{users.filter(user=>user.active && user.role==='user').map(user=><button type="button" key={user.id} disabled={user.id===broker.user_id||assign.isPending} aria-pressed={assignee===user.id} onClick={()=>setAssignee(user.id)}>{user.username}{user.id===broker.user_id?' · Assigned':''}</button>)}</div>
      <button type="button" className="bac-btn bac-btn-primary" disabled={!assignee || assign.isPending} onClick={async() => { if(await confirm({title:`Assign ${broker.label}?`,body:`${users.find(u=>u.id===broker.user_id)?.username||broker.user_id} → ${users.find(u=>u.id===assignee)?.username||assignee}. The broker session and saved login password will be removed. The new user signs in independently.`,confirmLabel:"Assign broker"})) assign.mutate(); }}>{assign.isPending ? 'Verifying assignment…' : 'Save assignment'}</button>
      {assign.error && <p role="alert">{assign.error.message}</p>}
    </details>
    <details><summary>Advanced · Saved Kite login</summary><p className="broker-studio__hint">Use broker-hosted authentication whenever possible. Do not share passwords or TOTP setup keys between SterlingHQ users.</p><form className="admin-secret-form" onSubmit={e=>{e.preventDefault();login.mutate();}}><label>Kite user ID<input required value={loginUser} onChange={e=>setLoginUser(e.target.value)} autoComplete="off"/></label><label>Kite password<input type="password" required value={loginPassword} onChange={e=>setLoginPassword(e.target.value)} autoComplete="new-password"/></label><button disabled={login.isPending}>Save login credentials</button>{login.error&&<p role="alert">{login.error.message}</p>}</form></details>
    {editing && <form className="admin-secret-form" onSubmit={event => { event.preventDefault(); save.mutate(); }}>
      <label>Connection label<input className="bac-input" required maxLength={100} value={label} onChange={event => setLabel(event.target.value)} /></label>
      <label>Replacement API key<input className="bac-input" autoComplete="off" value={key} onChange={event => setKey(event.target.value)} placeholder="Blank keeps saved key" /></label>
      <label>Replacement API secret<input className="bac-input" type="password" autoComplete="new-password" value={secret} onChange={event => setSecret(event.target.value)} placeholder="Blank keeps saved secret" /></label>
      <p>Existing secrets are never loaded into this form. Credential changes require verified safe broker state.</p>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending}>Save connection</button>
    </form>}
    {(save.error || remove.error) && <p role="alert">{(save.error || remove.error)?.message}</p>}{notice && <p role="status">{notice}</p>}
  </article>;
}
export function CentralConnections({ users }: { users: User[] }) {
  const qc = useQueryClient();
  const brokers = useQuery({ queryKey: ['admin-brokers'], queryFn: () => api.get<Inventory>(BASE), retry: false });
  const [owner, setOwner] = useState(''), [label, setLabel] = useState(''), [key, setKey] = useState(''), [secret, setSecret] = useState('');
  const [search,setSearch]=useState('');
  const [ownerFilter,setOwnerFilter]=useState('all');
  const [connectionFilter,setConnectionFilter]=useState('all');
  const [makePreferredAfterCreate,setMakePreferredAfterCreate]=useState(false);
  const [creationNotice,setCreationNotice]=useState('');
  const ownerOptions=users.filter(u=>u.active && u.role==='user');
  const all=brokers.data?.brokers||[];
  const visible=all.filter(a=>{
    const userName=users.find(u=>u.id===a.user_id)?.username || a.user_id;
    const matchesSearch=[a.label,a.kite_user_id||'',userName].join(' ').toLowerCase().includes(search.trim().toLowerCase());
    const matchesOwner=ownerFilter==='all' || ownerFilter===a.user_id;
    const matchesState=connectionFilter==='all' || (connectionFilter==='stored' ? a.connected : !a.connected);
    return matchesSearch && matchesOwner && matchesState;
  }).sort((a,b)=>a.label.localeCompare(b.label));
  const create = useMutation({ mutationFn: () => api.post<KiteAccount>(BASE, { user_id: owner, label, api_key: key, api_secret: secret }),
    onSuccess: async created => {
      setLabel(''); setKey(''); setSecret('');
      const requestedPreferred=makePreferredAfterCreate;
      setMakePreferredAfterCreate(false);
      if (requestedPreferred) {
        try {
          await api.post(BASE+'/'+encodeURIComponent(created.id)+'/preferred-login',{
            expected_user_id:created.user_id,expected_updated_at_ms:created.updated_at_ms,
            expected_revision:brokers.data?.preferred_login_by_user?.[created.user_id]?.revision??0,
          });
          setCreationNotice('Connection created and preferred sign-in selected. The user still needs to authenticate with Kite.');
        } catch {
          setCreationNotice('Connection created, but the preferred sign-in was NOT set. Use Make preferred on the new connection after refreshing.');
        }
      } else setCreationNotice('Connection created. The assigned user can connect after administrator-approved login access.');
      void qc.invalidateQueries({ queryKey: ['admin-brokers'] });
    },
    onError: () => { setKey(''); setSecret(''); setCreationNotice(''); } });
  return <section className="admin-wide broker-studio" aria-label="Broker accounts studio"><BrokerAccessPanel/>
    <header className="broker-studio__hero"><div><span className="broker-studio__provider" style={{textTransform:"none"}}>SterlingHQ / Connections</span><h2>Broker Accounts Studio</h2><p>Register, assign and organize broker connections. Every Kite account belongs to exactly one SterlingHQ user; no admin trading identity is created.</p></div></header>
    <div className="broker-studio__stats" role="group" aria-label="Broker connection summary">
      <div><strong>{all.length}</strong><span>Registered connections</span></div>
      <div><strong>{new Set(all.map(a=>a.user_id)).size}</strong><span>SterlingHQ users assigned</span></div>
      <div><strong>{all.filter(a=>a.connected).length}</strong><span>Stored sessions · unverified</span></div>
    </div>
    <div className="broker-studio__filters" role="group" aria-label="Filter broker connections">
      <label>Search connections<input type="search" placeholder="Account, broker ID or SterlingHQ user" value={search} onChange={e=>setSearch(e.target.value)}/></label>
      <label>SterlingHQ user<select value={ownerFilter} onChange={e=>setOwnerFilter(e.target.value)}><option value="all">All SterlingHQ users</option>{ownerOptions.map(u=><option key={u.id} value={u.id}>{u.username}</option>)}</select></label>
      <label>Connection state<select value={connectionFilter} onChange={e=>setConnectionFilter(e.target.value)}><option value="all">All states</option><option value="stored">Session stored</option><option value="missing">Sign-in required</option></select></label>
    </div>
    <div className="admin-connections-layout"><div>{brokers.isLoading && <p role="status">Loading connections…</p>}{brokers.isError && <p role="alert">{brokers.error.message}</p>}
      {visible.map(broker => <BrokerCard key={broker.id} broker={broker} users={users} />)}
      {all.length===0&&!brokers.isLoading&&<p className="broker-studio__empty">No broker connections registered yet. Create one with the wizard.</p>}{all.length>0&&visible.length===0&&<p className="broker-studio__empty">No connections match these filters. Clear the search or choose another user.</p>}</div>
      <form className="admin-connection admin-secret-form" onSubmit={event => { event.preventDefault(); create.mutate(); }}><span className="broker-studio__provider">CREATE / KITE</span><h3>Add a broker connection</h3>
        <p>Step 1 · Select the SterlingHQ user. Step 2 · Save their broker API credentials. Step 3 · Let the authorized user sign in.</p>
        <fieldset className="admin-assignees"><legend>Assign to user</legend>{users.filter(user=>user.active && user.role==='user').map(user=><button type="button" key={user.id} aria-pressed={owner===user.id} onClick={()=>setOwner(user.id)}>{user.username}</button>)}</fieldset>
        <label>Connection label<input className="bac-input" required maxLength={100} value={label} onChange={event => setLabel(event.target.value)} /></label>
        <label>API key<input className="bac-input" required maxLength={512} autoComplete="off" value={key} onChange={event => setKey(event.target.value)} /></label>
        <label>API secret<input className="bac-input" type="password" required maxLength={512} autoComplete="new-password" value={secret} onChange={event => setSecret(event.target.value)} /></label>
        <label className="broker-studio__create-pref"><input type="checkbox" checked={makePreferredAfterCreate} onChange={e=>setMakePreferredAfterCreate(e.target.checked)}/><span>Make this the user’s preferred sign-in after saving (does not change trading account)</span></label>
        <p>Access is separate: the administrator must grant Kite login management before the user can authenticate. This profile does not transfer passwords or grant trading authority.</p><button className="bac-btn bac-btn-primary" disabled={create.isPending || !owner}>Save broker connection</button>
        {create.isError && <p role="alert">{create.error.message}</p>}{creationNotice && <p role="status">{creationNotice}</p>}
      </form></div>
  </section>;
}
