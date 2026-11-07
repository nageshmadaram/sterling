import {useUnsavedDraftGuard} from '../kite/config/unsavedDraftGuard';
import {type AccountTier,TIER_LABELS} from '../kite/SterlingUsersPanel';
import {EntitlementTopology} from './EntitlementTopology';
import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import type { ConfigurationCapabilities, ConfigurationSection, ConfigurationAction, ConfigurationGrant } from '../../hooks/useConfigurationCapabilities';

type Features = { kite: boolean; tv: boolean; radio: boolean };
type FeaturePolicy = { user_id: string; revision: number; tier?:'admin'|AccountTier; features: Features; visibility: Features };
const BASE = '/api/v1/auth/users';
const SECTIONS: ConfigurationSection[] = ['brokers', 'telegram', 'integrations'];

function FeatureEditor({ userId }: { userId: string }) {
  const qc = useQueryClient();
  const key = ['admin-features', userId];
  const query = useQuery({ queryKey: key, queryFn: () => api.get<FeaturePolicy>(`${BASE}/${encodeURIComponent(userId)}/features`) });
  const [draft, setDraft] = useState<FeaturePolicy | null>(null);
  const dirty=!!draft&&!!query.data&&(JSON.stringify(draft.features)!==JSON.stringify(query.data.features)||JSON.stringify(draft.visibility)!==JSON.stringify(query.data.visibility));
  useUnsavedDraftGuard('admin-features:'+userId,dirty);
  useEffect(() => { if (query.data&&!dirty) setDraft(query.data); }, [query.data]);
  const save = useMutation({ mutationFn: () => api.put<FeaturePolicy>(`${BASE}/${encodeURIComponent(userId)}/features`,
    { features: draft?.features, visibility: draft?.visibility, expected_revision: draft?.revision }),
    onSuccess: data => { setDraft(data); qc.setQueryData(key, data); void qc.invalidateQueries({ queryKey: ['admin-configuration', userId] }); void qc.invalidateQueries({ queryKey: ['admin-directory'] }); void qc.invalidateQueries({ queryKey: ['sterling-session-policy'] }); } });
  return <section><h3>Workspaces</h3><p>Access and visibility are independent. Basic accounts are limited to Echo and Space. Hide a workspace to remove it from this user's chooser and block new access requests for it.</p>
    {query.isLoading && <p role="status">Loading grants…</p>}
    {query.isError && <p role="alert">{query.error.message}</p>}
    {draft && <form onSubmit={e => { e.preventDefault(); save.mutate(); }}>
      <div className="admin-workspace-access-head"><strong>Workspace</strong><span>Allow access</span><span>Show in menu</span></div>
      <div className="admin-workspace-access-grid">{(['kite', 'radio', 'tv'] as const).map(feature => <div className="admin-workspace-access-row" key={feature}>
        <strong>{feature === 'kite' ? 'Kite' : feature === 'tv' ? 'Space (TV)' : 'Echo (Radio)'}</strong>
        <label><input type="checkbox" aria-label={`Allow ${feature} access`} checked={draft.features[feature]} disabled={save.isPending||(feature==='kite'&&draft.tier==='basic')} onChange={e => setDraft({ ...draft, features: { ...draft.features, [feature]: e.target.checked } })} /></label>
        <label><input type="checkbox" aria-label={`Show ${feature} in workspace chooser`} checked={draft.visibility?.[feature] ?? true} disabled={save.isPending||(feature==='kite'&&draft.tier==='basic')} onChange={e => setDraft({ ...draft, visibility: {kite: draft.visibility?.kite ?? true, radio: draft.visibility?.radio ?? true, tv: draft.visibility?.tv ?? true, [feature]: e.target.checked} })} /></label>
      </div>)}</div>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending||!dirty}>Save workspace settings</button>
    </form>}
    {save.isSuccess && <p role="status">Workspace access and menu visibility saved.</p>}
    {save.isError && <p role="alert">{save.error.message} <button className="bac-btn" onClick={() => { save.reset(); void query.refetch().then(result=>{if(result.data)setDraft(result.data);}); }}>Reload grants</button></p>}
  </section>;
}

function SectionEditor({ userId, section, policy }: { userId: string; section: ConfigurationSection; policy: ConfigurationCapabilities }) {
  const qc = useQueryClient();
  const [original,setOriginal]=useState(policy.sections[section]);
  const [expectedRevision,setExpectedRevision]=useState(policy.revision);
  const [visible, setVisible] = useState(policy.sections[section].visible);
  const [grants, setGrants] = useState<ConfigurationGrant[]>(policy.sections[section].grants.map(({ action, resource_id, expires_at_ms }) => ({ action, resource_id, expires_at_ms })));
  const dirty=visible!==original.visible||JSON.stringify(grants)!==JSON.stringify(original.grants.map(({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})));
  useUnsavedDraftGuard('admin-configuration:'+userId+':'+section,dirty);
  useEffect(()=>{
    const incoming=policy.sections[section];
    if(!dirty){setOriginal(incoming);setVisible(incoming.visible);setGrants(incoming.grants.map(({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})));setExpectedRevision(policy.revision);}
    else if(JSON.stringify(incoming)===JSON.stringify(original))setExpectedRevision(policy.revision);
  },[policy]);

  const eligibleActions: ConfigurationAction[] = section === 'telegram' ? ['recipients', 'test'] : section === 'brokers' ? ['create', 'update'] : ['create', 'update', 'test'];
  const save = useMutation({ mutationFn: () => api.put<ConfigurationCapabilities>(`${BASE}/${encodeURIComponent(userId)}/configuration-access`,
    { section, visible, grants:visible?grants:[], expected_revision: expectedRevision }),
    onSuccess: data => { setOriginal(data.sections[section]);setVisible(data.sections[section].visible);setGrants(data.sections[section].grants.map(({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})));setExpectedRevision(data.revision);qc.setQueryData(['admin-configuration', userId], data); void qc.invalidateQueries({ queryKey: ['admin-features', userId] }); void qc.invalidateQueries({ queryKey: ['sterling-configuration-capabilities'] }); } });
  return <form className="admin-section" onSubmit={e => { e.preventDefault(); save.mutate(); }}>
    <h3>{section === 'brokers' ? 'Broker settings' : section === 'telegram' ? 'Telegram settings' : 'Integration settings'}</h3>
    {section==='integrations'&&<p>For GitHub, Visible permits shared PR and CI viewing with a Sterling login. GitHub setup and merging stay admin-only; Add/Edit applies to other integrations.</p>}
    <label><input type="checkbox" checked={visible} onChange={e => setVisible(e.target.checked)} /> Visible</label>

    {visible && policy.tier==='pro_plus' && <fieldset disabled={save.isPending}><legend>Allowed actions</legend>
      <div className="admin-action-options">{eligibleActions.map(value => <label key={value}><input type="checkbox" checked={grants.some(grant => grant.action === value && grant.resource_id === 'own')} onChange={event => setGrants(event.target.checked ? [...grants, { action: value, resource_id: 'own', expires_at_ms: null }] : grants.filter(grant => !(grant.action === value && grant.resource_id === 'own')))} />{value === 'merge' ? 'Merge GitHub PRs' : value === 'create' ? 'Add connections' : value === 'update' ? 'Edit assigned connections' : value === 'recipients' ? 'Manage alert recipients' : 'Test connections'}</label>)}</div>

      <ul>{grants.filter(grant => grant.resource_id !== 'own').map(grant => <li key={`${grant.action}:${grant.resource_id}`}>{grant.action} · {grant.resource_id}{' '}
        <button type="button" className="bac-btn" onClick={() => setGrants(grants.filter(item => item.action !== grant.action || item.resource_id !== grant.resource_id))}>Remove scope</button>
      </li>)}</ul>
    </fieldset>}
    <button className="bac-btn bac-btn-primary" disabled={save.isPending}>Save permissions</button>
    {save.isError && <p role="alert">{save.error.message} <button type="button" className="bac-btn" onClick={() => {const incoming=policy.sections[section];setOriginal(incoming);setVisible(incoming.visible);setGrants(incoming.grants.map(({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})));setExpectedRevision(policy.revision);void qc.invalidateQueries({queryKey:['admin-configuration',userId]});}}>Reload access</button></p>}
  </form>;
}

function TierEditor({userId,username,active,tier}:{userId:string;username:string;active:boolean;tier:AccountTier}){
  const qc=useQueryClient();
  const [draft,setDraft]=useState<AccountTier>(tier);
  const mutation=useMutation({mutationFn:()=>api.put(`/api/v1/auth/users/${encodeURIComponent(userId)}`,
    {username,password:'',role:'user',tier:draft,active}),
    onSuccess:()=>{void qc.invalidateQueries({queryKey:['admin-directory']});
      void qc.invalidateQueries({queryKey:['sterling-users']});
      void qc.invalidateQueries({queryKey:['admin-features',userId]});
      void qc.invalidateQueries({queryKey:['admin-configuration',userId]});}});
  useEffect(()=>{if(!mutation.isPending)setDraft(tier);},[tier]);
  useUnsavedDraftGuard('account-tier:'+userId,draft!==tier&&!mutation.isSuccess);
  return <section className="admin-account-tier" aria-label="Account tier editor">
    <h3>Account type</h3>
    <p>Editing authority is separate from workspace access. An account type never enables live trading.</p>
    <div className="sterling-tier-grid">{(['basic','pro','pro_plus'] as const).map((option,index)=>
      <button type="button" key={option} className="sterling-tier-card" aria-pressed={draft===option}
        data-selected={draft===option} disabled={mutation.isPending} onClick={()=>{mutation.reset();setDraft(option);}}>
        <span className="sterling-tier-depth" aria-hidden="true"><span>{index+1}</span><i/><i/></span>
        <strong>{TIER_LABELS[option]}</strong>
        <small>{option==='basic'?'Echo and Space only':option==='pro'?'Admin-enabled workspace access':'Explicitly delegated editing rights'}</small>
      </button>)}</div>
    <p className="sterling-tier-scope" role="status">{TIER_LABELS[draft]} · {
      draft==='basic'?'No Kite access, broker configuration or administrative controls.':
      draft==='pro'?'Workspaces require grants. Delegated configuration edits are disabled.':
      'Access still requires individual feature and configuration grants. No trading authorization.'}</p>
    <button type="button" className="bac-btn bac-btn-primary" disabled={draft===tier||mutation.isPending}
      onClick={()=>{if(window.confirm(`Change ${username} to ${TIER_LABELS[draft]}? Existing sessions will be revoked and incompatible grants removed.`))mutation.mutate();}}>
       {mutation.isPending?'Applying…':'Apply account type'}</button>
    {mutation.isSuccess&&<p role="status">Account type updated. Recheck workspace grants and sign-in sessions.</p>}
    {mutation.isError&&<p role="alert">Account change failed: {mutation.error.message}</p>}
  </section>;
}

export function AccessEditor({ userId,username='',active=true,tier='pro',administrator=false }: {
 userId:string;username?:string;active?:boolean;tier?:AccountTier|'admin';administrator?:boolean;
}) {
  const query = useQuery({ queryKey: ['admin-configuration', userId], queryFn: () => api.get<ConfigurationCapabilities>(`${BASE}/${encodeURIComponent(userId)}/configuration-access`) });
  return <div className="admin-access">
    <EntitlementTopology userId={userId} tier={tier}/>
    {!administrator&&tier!=='admin'&&<TierEditor key={userId} userId={userId} username={username} active={active} tier={tier}/>}
    <FeatureEditor userId={userId} /><h2>Settings permissions</h2>
    {query.isLoading && <p role="status">Loading settings access…</p>}
    {query.isError && <p role="alert">{query.error.message}</p>}
    {query.data?.administrator ? <p>The designated administrator retains configuration authority.</p> :
      query.data?.tier==='basic'?<p>Basic accounts cannot access configuration sections. Upgrade to Pro for read-only visibility or Pro+ for delegated changes.</p>
      : query.data && SECTIONS.map(section =>
      <SectionEditor key={`${userId}:${section}`} userId={userId} section={section} policy={query.data!} />)}
  </div>;
}
