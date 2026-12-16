import {PageHeader} from '../control/PageTemplate';
import {useAppearance} from '../appearance/store';
import {isControlPreset} from '../styles/controlTheme';
import {useStartupPending} from '../components/StartupCurtain';
import {useState,useEffect} from 'react';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {api} from '../utils/api';
import {useConfigurationCapabilities} from '../hooks/useConfigurationCapabilities';
import {AssignedGitHub,GitHubAccessSummary} from '../components/admin/GitHubConnections';
import {AccessEditor} from '../components/admin/AccessEditor';
import {AccessRequests,type AccessRequest} from '../components/admin/AccessRequests';
import {CentralConnections,BrokerCard} from '../components/admin/CentralConnections';
import {SystemTelegramBot, type Target} from '../components/admin/CentralIntegrations';
import {TelegramAccessHub, TelegramUserAccessCard} from '../components/admin/TelegramAccessHub';
import {SterlingUsersPanel,type User} from '../components/kite/SterlingUsersPanel';
import {reactivateSterlingAccount} from '../components/admin/reactivateSterlingAccount';
import {ReleaseAccessSummary} from '../components/admin/ReleaseAccessSummary';
import {useConfirm} from '../components/kite/ConfirmDialog';
import {hasUnsavedDraft} from '../components/kite/config/unsavedDraftGuard';
import type {KiteAccount} from '../types/kite';
import {NavigationIcon} from '../components/kite/NavigationIcon';
import {RouteBreadcrumbs} from '../components/navigation/RouteBreadcrumbs';
import '../styles/administration.css';

type Feature='kite'|'radio'|'tv';
type Activity={browser:string;os:string;device:string;ip:string;country:string;last_seen_ms:number;last_login_ms:number|null;online:boolean};
type AccountType='administrator'|'sterling_pro_plus'|'sterling_pro'|'sterling_basic'|'custom'|'suspended';
type Person=User&{features:Record<Feature,boolean>;revision:number;account_type?:AccountType;online:boolean;last_login_ms:number|null;activity:Activity[];brokers:KiteAccount[];telegram:Target[]};
type Directory={users:Person[];brokers:KiteAccount[];current_user_id:string};
type Section='github'|'people'|'requests'|'brokers'|'telegram'|'accounts'|'releases';
type Detail='github'|'overview'|'access'|'brokers'|'telegram'|'activity';
const features:Feature[]=['kite','radio','tv'];
const names:Record<Feature,string>={kite:'Kite',radio:'Echo',tv:'Space'};
const time=(value:number|null)=>value?new Date(value).toLocaleString():'Not recorded';
const accountLabels:Record<AccountType,string>={
 administrator:'Administrator',sterling_pro_plus:'SterlingHQ Pro+',sterling_pro:'SterlingHQ Pro',
 sterling_basic:'SterlingHQ Basic',custom:'Custom / restricted',suspended:'Suspended',
};
function tierFor(person:Person){
 // An older backend cannot certify a tier: do not infer elevated access
 // from frontend state or promote a customized legacy account.
 return person.account_type&&accountLabels[person.account_type]||'Tier unverified';
}
function Avatar({person}:{person:Person}){return person.photo?<img className="directory-avatar" src={person.photo} alt=""/>:<span className="directory-avatar" aria-hidden="true">{person.username.slice(0,2).toUpperCase()}</span>;}

export default function Administration({onHome,showBreadcrumb=false}:{onHome?:()=>void;showBreadcrumb?:boolean}={}){
  const control=useAppearance(s=>isControlPreset(s.settings.preset));
  const interfaceMode=useAppearance(s=>s.settings.interfaceMode);
  const qc=useQueryClient(),confirm=useConfirm();
  const capabilities=useConfigurationCapabilities();
  const allowed=!!capabilities.data?.administrator&&!!capabilities.data?.active&&!capabilities.isError;
  const directory=useQuery({queryKey:['admin-directory'],queryFn:({signal})=>api.get<Directory>('/api/v1/admin/directory',{signal}),refetchInterval:30_000,refetchIntervalInBackground:false,enabled:allowed});
  const inbox=useQuery({queryKey:['admin-access-requests'],queryFn:({signal})=>api.get<{requests:AccessRequest[]}>('/api/v1/admin/access-requests',{signal}),refetchInterval:30_000,refetchIntervalInBackground:false,enabled:allowed});
  useStartupPending(capabilities.isLoading||(allowed&&directory.isLoading));
  const [selected,setSelected]=useState(''),[checked,setChecked]=useState<string[]>([]);
  const [ascending,setAscending]=useState(true),[tierFilter,setTierFilter]=useState<string>('all'),[modelExpanded,setModelExpanded]=useState(false);
  const [search,setSearch]=useState(''),[status,setStatus]=useState('all'),[creating,setCreating]=useState(false),[createKey,setCreateKey]=useState(0);
  const [focusGitHub,setFocusGitHub]=useState(false);
  const [removalNotice,setRemovalNotice]=useState('');
  const [section,setSection]=useState<Section>('people'),[detail,setDetail]=useState<Detail>('overview'),[personOpen,setPersonOpen]=useState(false);
  const users=directory.data?.users||[],person=users.find(user=>user.id===selected);
  const shown=users.filter(user=>(tierFilter==='all'||tierFor(user)===tierFilter)&&(status==='all'||(status==='active'?user.active:!user.active))&&[user.username,user.id,...user.brokers.map(b=>b.kite_user_id||b.label)].join(' ').toLowerCase().includes(search.trim().toLowerCase())).sort((a,b)=>(ascending?1:-1)*a.username.localeCompare(b.username));
  const pending=inbox.data?.requests.filter(request=>request.status==='pending')||[];
  const selectedUsers=users.filter(user=>user.active&&checked.includes(user.id));
  useEffect(()=>{if(users.length&&!users.some(user=>user.id===selected))setSelected(users[0].id);},[users,selected]);
  useEffect(()=>qc.getMutationCache().subscribe(event=>{
    if(event.type==='updated'&&event.mutation.state.status==='success')void qc.invalidateQueries({queryKey:['admin-directory']});
  }),[qc]);
  const bulk=useMutation({mutationFn:({feature,enabled}:{feature:Feature;enabled:boolean})=>api.patch<{updated:number}>('/api/v1/admin/directory/access',{
    users:selectedUsers.map(user=>({user_id:user.id,expected_revision:user.revision})),features:{[feature]:enabled},
  }),onSuccess:()=>{void qc.invalidateQueries({queryKey:['admin-directory']});void qc.invalidateQueries({queryKey:['admin-features']});}});
  const reactivate=useMutation({
    mutationFn:(target:Person)=>reactivateSterlingAccount(target),
    onSuccess:result=>{
      setRemovalNotice(`Login reactivated for ${result.username}. Previously revoked workspace grants remain disabled; review Access.`);
      void qc.invalidateQueries({queryKey:['admin-directory']});
      void qc.invalidateQueries({queryKey:['sterling-users']});
    },
  });
  const remove = useMutation({
    mutationFn: async (target:Person) => {
      const result = await api.post<{ok:boolean;archived?:boolean}>(
        `/api/v1/auth/users/${encodeURIComponent(target.id)}/archive`,
        {confirm_username:target.username});
      if(!result?.ok || result.archived !== true)
        throw new Error('Server only suspended this login. Deploy the matching backend to remove users from the directory.');
      return result;
    },
    onSuccess: () => {
      setPersonOpen(false);setSelected('');setChecked([]);
      setRemovalNotice('User removed from directory. Audit history retained.');
      void qc.invalidateQueries({queryKey:['admin-directory']});
      void qc.invalidateQueries({queryKey:['sterling-users']});
    },
  });
  async function reactivateUser(target:Person){
    if(!await leave())return;
    setRemovalNotice('');
    if(!await confirm({
      title:`Reactivate login for ${target.username}?`,
      body:'This restores sign-in only. Previously revoked workspace, settings and trading permissions remain disabled.',
      confirmLabel:'Reactivate login',
    }))return;
    reactivate.mutate(target);
  }
  async function removeUser(target:Person){
    if(!await leave())return;
    setRemovalNotice('');
    if(!await confirm({
      title:`Remove ${target.username}?`,
      body:'This revokes sign-in, MFA, user permissions and saved Telegram destinations. The account disappears from normal user lists, but immutable audit identity remains. Broker accounts must be safely reassigned or removed first. This cannot be undone.',
      confirmLabel:'Remove user',danger:true,
    }))return;
    remove.mutate(target);
  }
  async function leave(){return !hasUnsavedDraft()||await confirm({title:'Discard unsaved changes?',confirmLabel:'Discard',danger:true});}
  async function chooseUser(id:string){if((id!==selected||detail!=='overview')&&!await leave())return;setSelected(id);setDetail('overview');setPersonOpen(true);}
  async function openCreate(){if(!await leave())return;setCreating(true);setCreateKey(key=>key+1);setSection('accounts');}
  async function chooseSection(next:Section){if((next!==section||next==='people')&&!await leave())return;setSection(next);setCreating(false);if(next==='people'){setPersonOpen(false);setDetail('overview');}}
  async function chooseDetail(next:Detail,focus=false){if(next!==detail&&!await leave())return;setFocusGitHub(next==='access'&&focus);setDetail(next);}
  async function chooseTier(tier:string){
    if(!await leave())return;
    setSearch('');setStatus('all');setSection('people');setCreating(false);setPersonOpen(false);setDetail('overview');
    setTierFilter(current=>current===tier?'all':tier);
  }
  async function changeBulk(feature:Feature,enabled:boolean){
    if(!enabled&&!await confirm({title:`Revoke ${names[feature]} access?`,body:selectedUsers.map(user=>user.username).join(', '),confirmLabel:'Revoke access',danger:true}))return;
    bulk.mutate({feature,enabled});
  }
  const tierStatistics=<section className="admin-tier-statistics" aria-label="Observed SterlingHQ account tiers">
    {(['Administrator','SterlingHQ Pro+','SterlingHQ Pro','SterlingHQ Basic','Custom / restricted','Suspended','Tier unverified'] as const).map(tier=>
      <button type="button" key={tier} aria-pressed={tierFilter===tier} onClick={()=>void chooseTier(tier)}>
        <strong>{users.filter(u=>tierFor(u)===tier).length}</strong><span>{tier}</span>
      </button>)}
  </section>;
  if(capabilities.isLoading)return null;
  if(capabilities.isError)return <main className="administration"><p role="alert">Administration unavailable.</p><button className="bac-btn" onClick={()=>void capabilities.refetch()}>Retry</button></main>;
  if(!allowed)return <main className="administration"><p role="alert">Administrator access required.</p></main>;
  return <main id="sterling-main" tabIndex={-1} data-page-kind="directory" className="administration admin-directory" data-person-open={personOpen}>
    {showBreadcrumb&&<RouteBreadcrumbs items={[{label:'Home',onSelect:onHome||(()=>window.dispatchEvent(new Event('sterling-configured-home')))}, {label:'Administration'}]}/>}
    {control ? <PageHeader title="People & access" description="Manage people, scoped permissions and service connections." context="Administration" actions={<button className="sdl-btn sdl-btn--primary sdl-btn--regular" onClick={()=>void openCreate()}>Add user</button>}/> : (<header className="directory-heading"><div><span className="admin-brand" style={{textTransform:"none"}}>SterlingHQ · Administrator</span><h1>Administration</h1><p>Manage people, permissions and service connections.</p></div><button className="bac-btn bac-btn-primary" onClick={()=>void openCreate()}>Add user</button></header>)}
    <div className="admin-workspace">
    <nav className="admin-tabs admin-sections" aria-label="Administration sections">
      {([['people',`Users · ${users.length}`,'account'],['requests',`Requests${pending.length?' · '+pending.length:''}`,'orders'],['brokers','Brokers','connect'],['telegram','Telegram','command'],['accounts','Login accounts','settings']] as const).map(([id,label,icon])=><button type="button" key={id} aria-current={section===id?'page':undefined} onClick={()=>void chooseSection(id)}><NavigationIcon id={icon} size={16}/><span>{label}</span></button>)}
    </nav>
    <div className="admin-content">
    <section className="admin-summary" aria-label="Administration overview"><div><strong>{users.length}</strong><span>Total users</span></div><div><strong>{users.filter(u=>u.active).length}</strong><span>Active logins</span></div><div><strong>{users.filter(u=>u.online).length}</strong><span>Online now</span></div><button onClick={()=>void chooseSection('requests')}><strong>{pending.length}</strong><span>Pending requests</span></button></section>
    <section className="admin-account-hero" aria-label="Account architecture">
      <div className="admin-account-hero-copy">
        <span className="admin-hero-eyebrow">ACCESS ARCHITECTURE · SINGLE OPERATOR</span>
        <h2>One administrator. Three SterlingHQ experiences.</h2>
        <p>Account tiers represent observed grants, not standalone authority. All permission changes are verified and persisted by SterlingHQ's server.</p>
        <div className="admin-tier-legend">
          <span>Administrator <b>1 designated identity</b></span>
          <span>Pro+ <b>Scoped configuration edits</b></span>
          <span>Pro <b>Granted workspaces</b></span>
          <span>Basic <b>Echo + Space</b></span>
        </div>
      </div>
      <div className="admin-account-model">
        <div className="admin-model-stage" data-expanded={modelExpanded} role="img" aria-label="Layered permissions: Basic media, Pro workspaces, Pro Plus scoped editing, and a separate single administrator. No tier permits live trading.">
          <div className="admin-model-base"></div>
          <div className="admin-model-slab admin-model-slab-basic"><strong>BASIC</strong><small>MEDIA</small></div>
          <div className="admin-model-slab admin-model-slab-pro"><strong>PRO</strong><small>WORKSPACES</small></div>
          <div className="admin-model-slab admin-model-slab-plus"><strong>PRO+</strong><small>SCOPED EDIT</small></div>
          <div className="admin-model-core"><span>ADMIN</span></div>
        </div>
        <button className="admin-model-toggle" type="button" aria-pressed={modelExpanded}
          onClick={()=>setModelExpanded(value=>!value)}>{modelExpanded?'Collapse layers':'Explore access layers'}</button>
      </div>
    </section>
    {interfaceMode==='new'
      ? <details className="admin-tier-statistics-disclosure"><summary>Account tier counts</summary>{tierStatistics}</details>
      : tierStatistics}

    {removalNotice&&<p role="status">{removalNotice}</p>}
    {remove.error&&<p role="alert">Could not remove user: {remove.error.message}</p>}
     {reactivate.error&&<p role="alert">Could not reactivate user: {reactivate.error.message}</p>}
    {directory.error&&<p role="alert">{directory.error.message} <button onClick={()=>void directory.refetch()}>Retry</button></p>}
    {section==='people'&&selectedUsers.length>0&&<section className="directory-bulk" aria-label="Bulk access"><header><h2>{selectedUsers.length} selected</h2><button type="button" onClick={()=>setChecked([])}>Clear</button></header>{features.map(feature=><div key={feature}><strong>{names[feature]}</strong><button disabled={bulk.isPending} onClick={()=>void changeBulk(feature,true)}>Enable</button><button disabled={bulk.isPending} onClick={()=>void changeBulk(feature,false)}>Revoke</button></div>)}{bulk.error&&<p role="alert">{bulk.error.message}</p>}{bulk.isSuccess&&<p role="status">Access updated for {bulk.data.updated} users.</p>}</section>}
    {section==='requests'?<AccessRequests requests={inbox.data?.requests||[]}/>:section==='github'?<section className="admin-wide"><h2>GitHub setup has moved</h2><p>Connect GitHub and manage releases from the single Releases workspace.</p><a className="bac-btn bac-btn-primary" href="/github?view=setup">Open Releases</a></section>:section==='brokers'?<CentralConnections users={users}/>:section==='releases'?<section className="admin-wide"><h2>Release control has moved</h2><p>View the live release, safe-fetch status and PR blockers in Releases.</p><a className="bac-btn bac-btn-primary" href="/github?view=control">Open Releases</a></section>:section==='telegram'?<TelegramAccessHub />:section==='accounts'?<SterlingUsersPanel key={createKey} standalone initialCreate={creating} onCreated={async id=>{await directory.refetch();setSelected(id);setSection('people');setPersonOpen(true);setDetail('overview');setCreating(false);}}/>:
    <div className="directory-layout">
      <section className="directory-people" aria-label="User directory">
        <div className="directory-list-heading"><div><h2>People</h2><span>{shown.length} {shown.length===1?'account':'accounts'}</span></div><button type="button" aria-label={ascending?'Sort names descending':'Sort names ascending'} onClick={()=>setAscending(value=>!value)}>Name {ascending?'↑':'↓'}</button></div>
        <div className="directory-search"><label>Find a user<input type="search" placeholder="Name or broker identity" value={search} onChange={e=>setSearch(e.target.value)}/></label><label>Account status<select value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All accounts</option><option value="active">Active logins</option><option value="suspended">Suspended logins</option></select></label><label>Account tier<select value={tierFilter} onChange={e=>setTierFilter(e.target.value)}><option value="all">All tiers</option>{(['Administrator','SterlingHQ Pro+','SterlingHQ Pro','SterlingHQ Basic','Custom / restricted','Suspended','Tier unverified'] as const).map(tier=><option key={tier} value={tier}>{tier}</option>)}</select></label></div>
        <label className="directory-select-all"><input type="checkbox" disabled={bulk.isPending} checked={shown.some(user=>user.active)&&shown.filter(user=>user.active).every(user=>checked.includes(user.id))} onChange={event=>setChecked(event.target.checked?shown.filter(user=>user.active).map(user=>user.id):[])}/>Select all</label>
        {!shown.length&&<p className="admin-empty">{users.length?'No users match your search.':'No users to display.'}</p>}
        {shown.map(user=><div className={`directory-person ${selected===user.id?'selected':''}`} key={user.id}>
          <input aria-label={`Select ${user.username}`} type="checkbox" disabled={!user.active||bulk.isPending} checked={checked.includes(user.id)} onChange={event=>setChecked(event.target.checked?[...checked,user.id]:checked.filter(id=>id!==user.id))}/>
          <button type="button" aria-pressed={selected===user.id} onClick={()=>void chooseUser(user.id)}><Avatar person={user}/><span className="directory-person-text"><strong>{user.username}</strong><span className="directory-presence" data-online={user.online}>{!user.active?'Suspended':user.online?'Online':'Offline'}</span><span className="directory-grants"><b className="admin-tier-badge" data-tier={tierFor(user)}>{tierFor(user)}</b>{!user.primary&&features.filter(feature=>user.features[feature]).map(feature=><b key={feature}>{names[feature]}</b>)}</span></span></button>
        </div>)}
      </section>
      <section className="directory-detail" aria-label="Selected user">
        <button type="button" className="directory-back bac-btn" onClick={()=>{if(!hasUnsavedDraft())setPersonOpen(false);else void leave().then(ok=>{if(ok)setPersonOpen(false);});}}>‹ Users</button>

        {!person&&!directory.isLoading&&<div className="admin-empty"><h2>Select a user</h2><p>Review workspace access, settings permissions, connections and activity.</p></div>}
        {person&&<>
          <header className="directory-user-heading"><Avatar person={person}/><div><h2>{person.username}</h2><span>{tierFor(person)} · {person.active?'Active login':'Suspended login'}</span></div><span className="directory-presence" data-online={person.online}>{person.online?'Online':'Offline'}</span>
            {!person.active&&!person.primary&&person.id!==directory.data?.current_user_id&&<button type="button"
              className="bac-btn bac-btn-primary" disabled={reactivate.isPending||remove.isPending}
              onClick={()=>void reactivateUser(person)}>{reactivate.isPending?'Reactivating…':'Reactivate login'}</button>}
            {!person.primary&&person.role==='user'&&person.id!==directory.data?.current_user_id&&<button type="button" className="bac-btn bac-btn-danger" disabled={remove.isPending} onClick={()=>void removeUser(person)}>{remove.isPending?'Removing…':'Remove user'}</button>}
          </header>
          <nav className="directory-detail-tabs" aria-label="User management">{([['overview','Overview'],['access','Access'],['brokers',`Brokers · ${person.brokers.length}`],['telegram',`Telegram · ${person.telegram.length}`],['github','GitHub'],['activity','Activity']] as const).map(([id,label])=><button type="button" key={id} aria-current={detail===id?'page':undefined} onClick={()=>void chooseDetail(id)}>{label}</button>)}</nav>
          {pending.some(request=>request.user_id===person.id)&&<AccessRequests requests={pending.filter(request=>request.user_id===person.id)}/>}
          {detail==='overview'&&<div className="directory-overview">
            <dl className="directory-facts"><div><dt>Last login</dt><dd>{time(person.last_login_ms)}</dd></div><div><dt>Last active</dt><dd>{time(person.activity[0]?.last_seen_ms||null)}</dd></div><div><dt>Browser / device</dt><dd>{person.activity[0]?[person.activity[0].browser,person.activity[0].device].join(' · '):'Not recorded'}</dd></div><div><dt>IP / country</dt><dd>{person.activity[0]?[person.activity[0].ip,person.activity[0].country].filter(Boolean).join(' · '):'Not recorded'}</dd></div></dl>
            <section><div className="directory-section-heading"><h3>Access</h3><button onClick={()=>void chooseDetail('access')}>Edit access</button></div><div className="directory-access-summary">{features.map(feature=><span key={feature} data-enabled={person.features[feature]}>{names[feature]}<strong>{person.features[feature]?'Enabled':'Disabled'}</strong></span>)}<GitHubAccessSummary userId={person.id} onEdit={()=>void chooseDetail('access',true)} onConfigure={()=>window.location.assign('/github?view=setup')}/></div></section>
            <section><div className="directory-section-heading"><h3>Broker connections</h3><button onClick={()=>void chooseDetail('brokers')}>Manage assignments</button></div>{person.brokers.length?person.brokers.map(broker=><article className="directory-broker-summary" key={broker.id}><strong>{broker.label}</strong><span>{broker.kite_user_id||'Identity not verified'}</span><span>{broker.connected?'Session stored':'Disconnected'}</span><span>Assigned to {person.username}</span></article>):<p>None assigned</p>}</section>
            <section><div className="directory-section-heading"><h3>Release Control</h3><button onClick={()=>void chooseDetail('access')}>Edit permissions</button></div><p>View and safe-fetch permissions can be configured independently for each user. Backend restarts, CI overrides and live trading are never delegated.</p><ReleaseAccessSummary userId={person.id} onEdit={()=>void chooseDetail('access')}/></section>
            <section><div className="directory-section-heading"><h3>Authenticator</h3><button onClick={()=>void chooseSection('accounts')}>Manage MFA</button></div>
              <p>{person.mfa ? person.mfa.enrolled ? 'TOTP active' : person.mfa.enrollment_pending ? 'Enrollment incomplete' : 'Authenticator setup required' : 'Authenticator state unknown'} · Each account has its own credential.</p>
              <p>Administrators manage new users, passwords, suspensions, and authenticator resets in Login accounts.</p>
            </section>
            <section><div className="directory-section-heading"><h3>Telegram</h3><button onClick={()=>void chooseDetail('telegram')}>Manage destinations</button></div><p>{person.telegram.length} destinations</p></section>
          </div>}
          {detail==='access'&&<AccessEditor key={person.id} userId={person.id} focusGitHub={focusGitHub}/>}
          {detail==='brokers'&&<section aria-label={`Broker connections for ${person.username}`}>
            <header className="directory-section-heading"><h3>{person.username} · Broker assignments</h3>
              <button type="button" onClick={()=>void chooseSection('brokers')}>Open Broker Accounts Studio</button>
            </header>
            {directory.data?.brokers.filter(broker=>broker.user_id===person.id).map(broker=>
              <BrokerCard key={`${person.id}:${broker.id}`} broker={broker} users={users} targetUser={person.id}/>)}
            {!directory.data?.brokers.some(broker=>broker.user_id===person.id)&&
              <p>No broker profiles are assigned to this SterlingHQ user. Open Broker Accounts Studio to create or reassign one.</p>}
          </section>}
          {detail==='telegram'&&(person.id==='default'?<SystemTelegramBot/>:<TelegramUserAccessCard userId={person.id} name={person.username} onOpenBotSetup={() => void chooseSection('telegram')}/>)}
          {detail==='github'&&(person.active?<AssignedGitHub key={person.id} person={person} currentUserId={directory.data?.current_user_id} onAccess={()=>void chooseDetail('access',true)}/>:<p>This account is inactive. Activate it before granting GitHub viewing access. GitHub setup is managed from Releases.</p>)}
          {detail==='activity'&&(person.activity.length?<div className="directory-activity">{person.activity.map((activity,index)=><article key={index}><strong>{activity.browser} · {activity.os} · {activity.device}</strong><span>{activity.online?'Online':'Last seen '+time(activity.last_seen_ms)}</span><span>{activity.ip}{activity.country?' · '+activity.country:''}</span><span>Login {time(activity.last_login_ms)}</span></article>)}</div>:<p>No activity recorded.</p>)}
        </>}
      </section>
    </div>}
    {inbox.error&&<p role="alert">{inbox.error.message}</p>}
    </div></div>
  </main>;
}
