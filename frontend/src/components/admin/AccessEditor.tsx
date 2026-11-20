import {useUnsavedDraftGuard} from '../kite/config/unsavedDraftGuard';
import { useEffect, useState, useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import type { ConfigurationCapabilities, ConfigurationSection, ConfigurationAction, ConfigurationGrant } from '../../hooks/useConfigurationCapabilities';

type Features = { kite: boolean; tv: boolean; radio: boolean };
type FeaturePolicy = { user_id: string; revision: number; features: Features; visibility: Features };
const BASE = '/api/v1/auth/users';
const SECTIONS: ConfigurationSection[] = ['integrations', 'brokers', 'telegram', 'releases'];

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
  return <section><h3>Workspaces</h3><p>Access and visibility are independent. Hide a workspace to remove it from this user's chooser and block new access requests for it.</p>
    {query.isLoading && <p role="status">Loading grants…</p>}
    {query.isError && <p role="alert">{query.error.message}</p>}
    {draft && <form onSubmit={e => { e.preventDefault(); save.mutate(); }}>
      <div className="admin-workspace-access-head"><strong>Workspace</strong><span>Allow access</span><span>Show in menu</span></div>
      <div className="admin-workspace-access-grid">{(['kite', 'radio', 'tv'] as const).map(feature => <div className="admin-workspace-access-row" key={feature}>
        <strong>{feature === 'kite' ? 'Kite' : feature === 'tv' ? 'Space (TV)' : 'Echo (Radio)'}</strong>
        <label><input type="checkbox" aria-label={`Allow ${feature} access`} checked={draft.features[feature]} disabled={save.isPending} onChange={e => setDraft({ ...draft, features: { ...draft.features, [feature]: e.target.checked } })} /></label>
        <label><input type="checkbox" aria-label={`Show ${feature} in workspace chooser`} checked={draft.visibility?.[feature] ?? true} disabled={save.isPending} onChange={e => setDraft({ ...draft, visibility: {kite: draft.visibility?.kite ?? true, radio: draft.visibility?.radio ?? true, tv: draft.visibility?.tv ?? true, [feature]: e.target.checked} })} /></label>
      </div>)}</div>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending||!dirty}>Save workspace settings</button>
    </form>}
    {save.isSuccess && <p role="status">Workspace access and menu visibility saved.</p>}
    {save.isError && <p role="alert">{save.error.message} <button className="bac-btn" onClick={() => { save.reset(); void query.refetch().then(result=>{if(result.data)setDraft(result.data);}); }}>Reload grants</button></p>}
  </section>;
}

type KiteLoginGrant = { user_id: string; revision: number; active: boolean; enabled: boolean; expires_at_ms: number | null };

/** Independent from the Kite workspace: explicit, time-bounded broker-login management. */
function KiteLoginGrantEditor({ userId }: { userId: string }) {
  const qc = useQueryClient();
  const key = ['kite-login-access', userId];
  const path = `${BASE}/${encodeURIComponent(userId)}/kite-login-access`;
  const query = useQuery({queryKey: key, queryFn: () => api.get<KiteLoginGrant>(path), retry: false});
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [expiry, setExpiry] = useState('');
  const current = query.data;
  const selected = enabled ?? current?.enabled ?? false;
  const desiredExpiry = selected && expiry ? new Date(expiry).getTime() : null;
  const existingExpiry = current?.expires_at_ms ?? null;
  const dirty = !!current && (selected !== current.enabled || desiredExpiry !== existingExpiry);
  const save = useMutation({mutationFn: () => api.put<KiteLoginGrant>(path, {
    enabled: selected, expires_at_ms: desiredExpiry, expected_revision: current?.revision,
  }), onSuccess: data => {
    setEnabled(null);
    setExpiry(data.expires_at_ms ? new Date(data.expires_at_ms - new Date(data.expires_at_ms).getTimezoneOffset() * 60_000).toISOString().slice(0, 16) : '');
    qc.setQueryData(key, data);
    void qc.invalidateQueries({queryKey: ['admin-features', userId]});
    void qc.invalidateQueries({queryKey: ['sterling-session-policy']});
  }});
  useEffect(() => {
    if (current && enabled === null) {
      setExpiry(current.expires_at_ms ? new Date(current.expires_at_ms - new Date(current.expires_at_ms).getTimezoneOffset() * 60_000).toISOString().slice(0, 16) : '');
    }
  }, [current?.expires_at_ms, enabled]);
  useUnsavedDraftGuard('kite-login-access:'+userId, dirty);
  return <section className="admin-connection" aria-label="Kite login management permission">
    <h3>Kite login management</h3>
    <p>One switch for this user's Kite: when on, they can log in and add, edit or remove their own Kite credentials. When off, they can do none of these. It never gives access to another user's account.</p>
    {query.isLoading && <p role="status">Checking login permission…</p>}
    {query.isError && <p role="alert">Could not load the permission: {query.error.message}</p>}
    {current && <form onSubmit={event => {event.preventDefault();if (dirty) save.mutate();}}>
      <label><input type="checkbox" aria-label="Allow this user to manage Kite login" checked={selected} disabled={!current.active || save.isPending}
        onChange={event => {setEnabled(event.target.checked);if (!event.target.checked) setExpiry('');}} /> Allow this user to log in to Kite and manage their own Kite credentials</label>
      {selected && <label>Permission expires (optional)
        <input type="datetime-local" aria-label="Kite login grant expiration" value={expiry}
          disabled={save.isPending} onChange={event => setExpiry(event.target.value)} />
      </label>}
      <p>Default: denied. Changes are audited. Revocation blocks new logins without disconnecting existing protective broker monitoring.</p>
      <button className="bac-btn bac-btn-primary" type="submit" disabled={!dirty || save.isPending || (selected && desiredExpiry !== null && desiredExpiry <= Date.now())}>
        {save.isPending ? 'Saving…' : selected ? 'Save Kite login permission' : 'Revoke Kite login permission'}
      </button>
      {save.isSuccess && <p role="status">Kite login access updated.</p>}
      {save.isError && <p role="alert">{save.error.message} <button type="button" onClick={() => {save.reset();void query.refetch();}}>Reload and retry</button></p>}
    </form>}
  </section>;
}

type DailyLossView = {
  user_id: string;
  administrator_limit: { enabled: boolean; soft_warn_inr: number; hard_halt_inr: number; is_default: boolean;
    reason?: string | null; updated_at_ms?: number | null; disabled_until_ms: number | null; disabled_reason?: string | null };
  own_limit: { enabled: boolean; soft_warn_inr: number; hard_halt_inr: number } | null;
  in_force: { enabled: boolean; soft_warn_inr: number; hard_halt_inr: number };
  default: { soft_warn_inr: number; hard_halt_inr: number };
  today: { pnl_inr: number; level: 'clear' | 'warning' | 'halt'; halted_today: boolean };
};
const rupees = (n: number) => `₹${Math.abs(n).toLocaleString('en-IN')}`;

/** The most this user may lose in a day. The user may only be stricter. */
function DailyLossEditor({ userId }: { userId: string }) {
  const qc = useQueryClient();
  const key = ['admin-daily-loss', userId];
  const path = `${BASE}/${encodeURIComponent(userId)}/daily-loss`;
  const query = useQuery({ queryKey: key, queryFn: () => api.get<DailyLossView>(path), retry: false });
  const [draft, setDraft] = useState<{ warn: string; halt: string } | null>(null);
  const [reason, setReason] = useState('');
  const view = query.data?.administrator_limit ? query.data : undefined;
  const warn = draft ? draft.warn : view ? String(Math.abs(view.administrator_limit.soft_warn_inr)) : '';
  const halt = draft ? draft.halt : view ? String(Math.abs(view.administrator_limit.hard_halt_inr)) : '';
  const warnNum = Number(warn), haltNum = Number(halt);
  const valid = Number.isFinite(warnNum) && Number.isFinite(haltNum) && warnNum > 0 && haltNum >= warnNum;
  const dirty = !!view && draft != null && (warnNum !== Math.abs(view.administrator_limit.soft_warn_inr) || haltNum !== Math.abs(view.administrator_limit.hard_halt_inr));
  const reasonOk = reason.trim().length >= 3;
  useUnsavedDraftGuard('admin-daily-loss:' + userId, dirty);
  const done = (data: DailyLossView) => { qc.setQueryData(key, data); setDraft(null); setReason(''); };
  const save = useMutation({ mutationFn: () => api.put<DailyLossView>(path, { soft_warn_inr: -warnNum, hard_halt_inr: -haltNum, reason: reason.trim() }), onSuccess: done });
  const offToday = useMutation({ mutationFn: () => api.post<DailyLossView>(`${path}/off-today`, { reason: reason.trim() }), onSuccess: done });
  const resume = useMutation({ mutationFn: () => api.post<DailyLossView>(`${path}/resume-today`, { reason: reason.trim() }), onSuccess: done });
  const reset = useMutation({ mutationFn: () => api.delete<DailyLossView>(path, { reason: reason.trim() }), onSuccess: done });
  const busy = save.isPending || offToday.isPending || resume.isPending || reset.isPending;
  const failed = [save, offToday, resume, reset].find(m => m.isError);
  return <section className="admin-connection" aria-label="Daily loss limit">
    <h3>Daily loss limit</h3>
    <p>The most this user may lose in a day (realised plus open positions). Reaching it stops new trades for the rest of the day; exits are never blocked. The user can set a stricter limit for themselves, never a looser one.</p>
    {query.isLoading && <p role="status">Loading daily loss limit…</p>}
    {query.isError && <p role="alert">Could not load the daily loss limit: {query.error.message}</p>}
    {view && <form onSubmit={event => { event.preventDefault(); if (dirty && valid && reasonOk) save.mutate(); }}>
      <p role="status" data-testid="admin-daily-loss-today">
        Today: {view.today.pnl_inr < 0 ? `−${rupees(view.today.pnl_inr)}` : rupees(view.today.pnl_inr)}
        {view.today.halted_today ? ' · Halted for the rest of today' : view.today.level === 'warning' ? ' · Warning' : ''}
        {' · In force: '}{view.in_force.enabled ? `halt at ${rupees(view.in_force.hard_halt_inr)}` : 'off'}
        {view.own_limit ? ' (the user set a stricter limit)' : ''}
      </p>
      {!view.administrator_limit.enabled && view.administrator_limit.disabled_until_ms &&
        <p role="note">Switched off until the end of today{view.administrator_limit.disabled_reason ? `: ${view.administrator_limit.disabled_reason}` : ''}.</p>}
      <label>Warn at (₹)
        <input type="number" min={1} step={100} aria-label="Warn at, rupees" value={warn} disabled={busy}
          onChange={e => setDraft({ warn: e.target.value, halt })} /></label>
      <label>Halt at (₹)
        <input type="number" min={1} step={100} aria-label="Halt at, rupees" value={halt} disabled={busy}
          onChange={e => setDraft({ warn, halt: e.target.value })} /></label>
      {!valid && <p role="alert">Both are a loss above zero, and the halt cannot be smaller than the warning.</p>}
      <label>Reason (recorded)
        <input type="text" aria-label="Reason for this change" value={reason} maxLength={200} disabled={busy}
          onChange={e => setReason(e.target.value)} /></label>
      <p>{view.administrator_limit.is_default ? `On the shared default, ${rupees(view.default.hard_halt_inr)}.` : 'This user has your limit.'} Raising the limit does not reopen a day that already halted; use Resume today for that.</p>
      <div className="admin-daily-loss-actions">
        <button className="bac-btn bac-btn-primary" type="submit" disabled={!dirty || !valid || !reasonOk || busy}>Save limit</button>
        {view.today.halted_today && <button className="bac-btn" type="button" disabled={!reasonOk || busy} onClick={() => resume.mutate()}>Resume today</button>}
        {view.administrator_limit.enabled && <button className="bac-btn" type="button" disabled={!reasonOk || busy} onClick={() => offToday.mutate()}>Switch off until end of day</button>}
        {!view.administrator_limit.is_default && <button className="bac-btn" type="button" disabled={!reasonOk || busy} onClick={() => reset.mutate()}>Use the shared default</button>}
      </div>
      {!reasonOk && <p className="bac-muted">Every change needs a short reason; it is kept in the audit log.</p>}
      {failed && <p role="alert">{failed.error?.message} <button type="button" className="bac-btn" onClick={() => { [save, offToday, resume, reset].forEach(m => m.reset()); void query.refetch(); }}>Reload</button></p>}
    </form>}
  </section>;
}

function SectionEditor({ userId, section, policy, focusGitHub=false }: { userId: string; section: ConfigurationSection; policy: ConfigurationCapabilities;focusGitHub?:boolean }) {
  const qc = useQueryClient();
  const inputRef=useRef<HTMLInputElement>(null);
  useEffect(()=>{if(focusGitHub&&section==='releases'){inputRef.current?.scrollIntoView?.({block:'center'});inputRef.current?.focus({preventScroll:true});}},[focusGitHub,section]);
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

  const adminReleases = section === 'releases' && policy.administrator === true;
  const eligibleActions: ConfigurationAction[] = section === 'telegram' ? ['recipients', 'test'] : section === 'brokers' ? ['create', 'update'] : section === 'releases' ? ['refresh'] : ['create', 'update', 'test'];
  const save = useMutation({ mutationFn: () => api.put<ConfigurationCapabilities>(`${BASE}/${encodeURIComponent(userId)}/configuration-access`,
    { section, visible, grants:visible?grants:[], expected_revision: expectedRevision }),
    onSuccess: data => { setOriginal(data.sections[section]);setVisible(data.sections[section].visible);setGrants(data.sections[section].grants.map(({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})));setExpectedRevision(data.revision);qc.setQueryData(['admin-configuration', userId], data); void qc.invalidateQueries({ queryKey: ['admin-features', userId] }); void qc.invalidateQueries({ queryKey: ['sterling-configuration-capabilities'] }); } });
  return <form className="admin-section" onSubmit={e => { e.preventDefault(); save.mutate(); }}>
    <h3>{section === 'brokers' ? 'Broker settings' : section === 'telegram' ? 'Telegram settings' : section === 'releases' ? 'Releases page' : 'Other integrations'}</h3>
    {section==='releases'&&<p>Control whether this Sterling user can open Releases. They connect their own GitHub account with one authorization button; you never configure their GitHub credentials. Viewing does not grant permission to merge, publish or trade. The separate safe-fetch action remains optional.</p>}
    {section==='integrations'&&<p>Manage unrelated integration settings. This does not enable Releases and never grants personal GitHub access. Users connect GitHub themselves after you enable Releases page visibility below.</p>}
    <label><input ref={inputRef} type="checkbox" aria-label={section==='releases'?'Show Releases page':section==='integrations'?'Allow other integrations':undefined} checked={adminReleases||visible} disabled={save.isPending||adminReleases} onChange={e => setVisible(e.target.checked)} /> {section==='releases'?'Show Releases page':section==='integrations'?'Allow other integrations':'Visible'}</label>

    {adminReleases&&<p role="status">Administrators always have access to Releases. Use another user's GitHub tab to grant or revoke their visibility.</p>}
    {visible && <fieldset disabled={save.isPending}><legend>{section==='releases'?'Optional release actions':section==='integrations'?'Other integration actions':'Allowed actions'}</legend>
      <div className="admin-action-options">{eligibleActions.map(value => <label key={value}><input type="checkbox" checked={grants.some(grant => grant.action === value && grant.resource_id === 'own')} onChange={event => setGrants(event.target.checked ? [...grants, { action: value, resource_id: 'own', expires_at_ms: null }] : grants.filter(grant => !(grant.action === value && grant.resource_id === 'own')))} />{value === 'refresh' ? 'Request safe release fetch' : value === 'merge' ? 'Merge GitHub PRs' : value === 'create' ? 'Add connections' : value === 'update' ? 'Edit assigned connections' : value === 'recipients' ? 'Manage alert recipients' : 'Test connections'}</label>)}</div>

      {section==='releases'&&grants.some(grant=>grant.action==='refresh'&&grant.resource_id==='own')&&<label>
        Safe fetch permission expires (optional)
        <input type="datetime-local" aria-label="Safe fetch permission expiration" value={(()=>{
          const expiry=grants.find(grant=>grant.action==='refresh'&&grant.resource_id==='own')?.expires_at_ms;
          if(!expiry)return '';
          const d=new Date(expiry);
          return new Date(expiry-d.getTimezoneOffset()*60000).toISOString().slice(0,16);
        })()} onChange={e=>{
          const next=e.target.value?new Date(e.target.value).getTime():null;
          setGrants(grants.map(grant=>grant.action==='refresh'&&grant.resource_id==='own'?{...grant,expires_at_ms:next}:grant));
        }}/>
        <small>Leave blank for no expiry. A past time is rejected by the server.</small>
      </label>}
      <ul>{grants.filter(grant => grant.resource_id !== 'own').map(grant => <li key={`${grant.action}:${grant.resource_id}`}>{grant.action} · {grant.resource_id}{' '}
        <button type="button" className="bac-btn" onClick={() => setGrants(grants.filter(item => item.action !== grant.action || item.resource_id !== grant.resource_id))}>Remove scope</button>
      </li>)}</ul>
    </fieldset>}
    <button className="bac-btn bac-btn-primary" disabled={save.isPending||!dirty}>{section==='releases'?'Save Releases page access':section==='integrations'?'Save other integrations':'Save permissions'}</button>
    {save.isSuccess&&!dirty&&<p role="status">{section==='releases'?'Releases page access saved.':'Settings permissions saved.'}</p>}
    {save.isError && <p role="alert">{save.error.message} <button type="button" className="bac-btn" onClick={() => {const incoming=policy.sections[section];setOriginal(incoming);setVisible(incoming.visible);setGrants(incoming.grants.map(({action,resource_id,expires_at_ms})=>({action,resource_id,expires_at_ms})));setExpectedRevision(policy.revision);void qc.invalidateQueries({queryKey:['admin-configuration',userId]});}}>Reload access</button></p>}
  </form>;
}

export function AccessEditor({ userId,focusGitHub=false }: { userId: string;focusGitHub?:boolean }) {
  const query = useQuery({ queryKey: ['admin-configuration', userId], queryFn: () => api.get<ConfigurationCapabilities>(`${BASE}/${encodeURIComponent(userId)}/configuration-access`) });
  return <div className="admin-access"><FeatureEditor userId={userId} />{!query.data?.administrator && <KiteLoginGrantEditor userId={userId} />}{query.data && !query.data.administrator && <DailyLossEditor userId={userId} />}<h2>Settings permissions</h2>
    {query.isLoading && <p role="status">Loading settings access…</p>}
    {query.isError && <p role="alert">{query.error.message}</p>}
    {query.data?.administrator ? <p>The designated administrator retains configuration authority.</p> : query.data && SECTIONS.map(section =>
      <SectionEditor key={`${userId}:${section}`} userId={userId} section={section} policy={query.data!} focusGitHub={focusGitHub} />)}
  </div>;
}
