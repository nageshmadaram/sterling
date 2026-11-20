import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { SystemTelegramBot } from './CentralIntegrations';
import './telegramAccessHub.css';
import { TelegramJourney } from '../telegram/TelegramJourney';

type Feature = 'alerts' | 'account_health' | 'mfa_help' | 'broker_read' | 'signals_read';
type LinkStatus = 'unlinked' | 'pending' | 'verified' | 'approved' | 'revoked';
type Binding = { status: LinkStatus; telegram_id: string; features: Feature[]; verified: boolean; requested_ms?: number; approved_ms?: number; revision: number; expires_ms: number | null };
type Delivery = { mode:'legacy'|'user_bot'; confirmed_ms:number|null; activated_ms:number|null; revision:number; in_flight_legacy?:number };
type Member = { user_id: string; username: string; active: boolean; binding: Binding; delivery: Delivery; dashboard_requested_ms?: number | null };
type BotSettings = { configured: boolean; token_set: boolean; username: string; bot_link: string; source: string; worker_state: string };
type Directory = { users: Member[]; features: { id: Feature; label: string }[] };

const ROOT = '/api/v1/admin/telegram-user';
const FEATURES: { key: Feature; title: string; description: string }[] = [
  { key: 'alerts', title: 'Notifications', description: 'Allow account-specific Telegram alerts when delivery is enabled.' },
  { key: 'account_health', title: 'Kite connection', description: 'Read-only stored Kite account and session-validation status. No broker login or trading actions.' },
  { key: 'mfa_help', title: 'Security assistance', description: 'Send secure authenticator invitations. Never send MFA secrets.' },
  { key: 'broker_read', title: 'Kite funds, positions & orders (read only)', description: 'Allow this verified private Telegram user to view their own live broker data. Never place orders or reveal tokens.' },
  { key: 'signals_read', title: 'SterlingHQ signals (read only)', description: 'Allow this verified user to view their own timestamped strategy snapshots. No scans or execution.' },
];

function BotSetup() {
  const qc = useQueryClient();
  const key = ['admin-user-bot'];
  const query = useQuery({ queryKey: key, queryFn: () => api.get<BotSettings>(ROOT + '/settings'), retry: false, refetchInterval: 10_000 });
  const [token, setToken] = useState('');
  const save = useMutation({ mutationFn: () => api.put<BotSettings>(ROOT + '/settings', { bot_token: token.trim() }),
    onSuccess: value => { setToken(''); qc.setQueryData(key, value); void qc.invalidateQueries({ queryKey: ['admin-user-telegram'] }); },
    onError: () => setToken('') });
  const verifyEnvironment = useMutation({mutationFn: () => api.post<BotSettings>(ROOT + '/settings/verify',{}),
    onSuccess: value => qc.setQueryData(key,value)});
  const current = query.data;
  return <article className="tg-console-card tg-console-bot" aria-label="SterlingHQ user bot settings">
    <div className="tg-console-card-head"><div><span className="tg-console-eyebrow">02 / USER WORKSPACE</span><h3>SterlingHQ User Bot</h3></div>
      <span className="tg-console-status" data-status={current?.configured ? 'ready' : 'pending'}>{current?.configured ? 'Identity verified' : 'Setup required'}</span></div>
    <p>One shared Telegram bot for all SterlingHQ users. Every user has an individually verified identity and administrator-approved capabilities.</p>
    {query.isLoading && <p role="status">Checking user bot configuration…</p>}
    {query.isError && <p role="alert">Cannot verify the user bot: {query.error.message}</p>}
    {current && <div className="tg-console-metadata"><span>Bot</span><strong>{current.username ? '@' + current.username : 'Not connected'}</strong>
      <span>Worker</span><strong>{(current.worker_state || 'unknown').replaceAll('_', ' ')}</strong>
      <span>Credential source</span><strong>{current.source}</strong></div>}
    {current?.configured && current.worker_state !== 'polling' && <p className="tg-console-hint" role="status">
      The bot identity is verified, but this backend process does not report active polling ({(current.worker_state || 'unknown').replaceAll('_', ' ')}). Check the actual Telegram worker and any webhook conflict before expecting /start verification.
    </p>}
    <details className="tg-console-advanced" open={current ? !current.configured : false}><summary>Bot setup and connection settings</summary>
    <div className="tg-console-hint" aria-label="User bot setup instructions">
      <strong>Administrator setup</strong>
      <ol>
        <li>Open <a href="https://t.me/BotFather" target="_blank" rel="noreferrer">@BotFather</a> and create a new bot with /newbot. It must be different from the administrator control bot.</li>
        <li>Paste its token below in this administrator-only form, or set STERLING_USER_TELEGRAM_BOT_TOKEN on the backend and use Verify server-configured bot.</li>
        <li>Check the verified username and worker state. A verified token does not prove that private messages are being processed; confirm polling and a real /start response.</li>
        <li>Have each user open Notifications → Telegram workspace, select Connect with Telegram, and press Start on the private invitation. SterlingHQ learns their Telegram ID automatically. Approve only verified requests under User access.</li>
      </ol>
      <p>Do not paste bot tokens into user profiles, Telegram messages, support chats, or GitHub issues.</p>
    </div>
    <form className="tg-console-form" onSubmit={event => {event.preventDefault();if (token.trim()) save.mutate();}}>
      <label htmlFor="sterling-user-bot-token">BotFather API token</label>
      <input id="sterling-user-bot-token" type="password" value={token} maxLength={256} autoComplete="new-password"
        placeholder={current?.token_set ? 'Paste a new token to rotate' : 'Paste the token from BotFather'}
        disabled={save.isPending || current?.source === 'environment'} onChange={event => setToken(event.target.value)} />
      <small>The bot ID and username are detected automatically after Telegram verifies the token. The token is encrypted and never shown again.</small>
      {current?.source === 'environment' && <p className="tg-console-hint">This token is configured on the server. To replace it, update that environment setting.</p>}
      {current?.source === 'environment' && <button type="button" className="bac-btn" disabled={verifyEnvironment.isPending}
        onClick={()=>verifyEnvironment.mutate()}>{verifyEnvironment.isPending ? 'Verifying server bot…' : 'Verify server-configured bot'}</button>}
      {verifyEnvironment.error && <p role="alert">{verifyEnvironment.error.message}</p>}
      {verifyEnvironment.isSuccess && <p role="status">Server bot identity verified.</p>}
      <button className="bac-btn bac-btn-primary" type="submit" disabled={save.isPending || !token.trim() || current?.source === 'environment'}>
        {save.isPending ? 'Verifying with Telegram…' : current?.token_set ? 'Verify and rotate user bot' : 'Verify and connect user bot'}
      </button>
      {save.error && <p role="alert">{save.error.message}</p>}
      {save.isSuccess && <p role="status">User bot verified. Users can select Connect with Telegram; no Telegram ID entry is needed.</p>}
    </form>
    </details>
    {current?.bot_link && <a className="tg-console-link" target="_blank" rel="noreferrer" href={current.bot_link}>Open @{current.username} in Telegram</a>}
  </article>;
}

export function TelegramUserAccessCard({ userId, name, onOpenBotSetup }: { userId: string; name?: string; onOpenBotSetup?: () => void }) {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<Record<Feature, boolean> | null>(null);
  const [expiry, setExpiry] = useState<string | null>(null);
  // Polling must not refresh the revision attached to unsaved choices.
  const [draftRevision, setDraftRevision] = useState<number | null>(null);
  const query = useQuery({queryKey: ['admin-user-telegram'], queryFn: () => api.get<Directory>(ROOT + '/users'), refetchInterval: 10_000, retry: false});
  const botSettings = useQuery({ queryKey: ['admin-user-bot'], queryFn: () => api.get<BotSettings>(ROOT + '/settings'), retry: false, refetchInterval: 10_000 });
  const item = query.data?.users.find(u => u.user_id === userId);
  const active: Record<Feature, boolean> = {
    alerts: selected?.alerts ?? item?.binding.features.includes('alerts') ?? false,
    account_health: selected?.account_health ?? item?.binding.features.includes('account_health') ?? false,
    mfa_help: selected?.mfa_help ?? item?.binding.features.includes('mfa_help') ?? false,
    broker_read: selected?.broker_read ?? item?.binding.features.includes('broker_read') ?? false,
    signals_read: selected?.signals_read ?? item?.binding.features.includes('signals_read') ?? false,
  };
  const actionUrl = ROOT + '/users/' + encodeURIComponent(userId);
  const approve = useMutation({mutationFn: () => api.put(actionUrl + '/approval', {
    ...active, expires_ms: (expiry ?? originalExpiry) ? new Date(expiry ?? originalExpiry).getTime() : null,
    expected_revision: draftRevision ?? binding.revision,
  }), onSuccess: () => {setSelected(null);setExpiry(null);setDraftRevision(null);void qc.invalidateQueries({queryKey: ['admin-user-telegram']});}});
  const revoke = useMutation({mutationFn: () => api.post(actionUrl + '/revoke', {expected_revision: binding.revision}),
    onSuccess: () => {setSelected(null);setExpiry(null);setDraftRevision(null);void qc.invalidateQueries({queryKey: ['admin-user-telegram']});}});
  const cutover = useMutation({mutationFn: () => api.post(actionUrl + '/alerts/cutover', {
    expected_binding_revision: binding.revision,
    expected_route_revision: item?.delivery.revision,
  }), onSuccess: () => void qc.invalidateQueries({queryKey: ['admin-user-telegram']})});
  const sendMfa = useMutation({mutationFn: () => api.post('/api/v1/admin/users/' + encodeURIComponent(userId) + '/telegram/mfa/setup-invite', {})});
  if (query.isLoading) return <p role="status">Loading Telegram permissions…</p>;
  if (query.isError) return <p role="alert">Cannot load permissions: {query.error.message}</p>;
  if (!item) return <p>Member unavailable.</p>;
  const binding = item.binding;
  const eligible = item.active && (binding.status === 'verified' || binding.status === 'approved');
  const confirmed = !!item.delivery?.confirmed_ms && Date.now() - item.delivery.confirmed_ms < 86_400_000;
  const canCutover = item.active && binding.status === 'approved' && binding.features.includes('alerts') &&
    item.delivery.mode === 'legacy' && confirmed && (item.delivery.in_flight_legacy ?? 0) === 0;
  const explicit = draftRevision !== null;
  const staleDraft = draftRevision !== null && draftRevision !== binding.revision;
  const originalExpiry = binding.expires_ms ? new Date(binding.expires_ms - new Date(binding.expires_ms).getTimezoneOffset()*60_000).toISOString().slice(0,16) : '';
  return <article className="tg-console-card tg-console-member" aria-label={`Telegram permissions for ${name || item.username}`}>
    <div className="tg-console-card-head"><div><strong>{name || item.username}</strong><p className="tg-console-subtle">Telegram ID: {binding.telegram_id || 'Not submitted'}</p></div>
      <span className="tg-console-status" data-status={binding.status === 'approved' ? 'ready' : binding.status === 'verified' ? 'pending' : 'neutral'}>{binding.status.replace('_', ' ')}</span></div>
    {botSettings.isError && <p role="alert">Cannot check user bot setup: {botSettings.error.message}</p>}
    {botSettings.data && !botSettings.data.configured && <p className="tg-console-hint" role="status">
      Enrollment blocked: an administrator must connect and verify the shared SterlingHQ-user bot before this user can submit their Telegram ID.
    </p>}
    {botSettings.data?.configured && !eligible && <p className="tg-console-hint">
      User bot @{botSettings.data.username} is configured. The user must sign in to SterlingHQ → Notifications → Telegram workspace, choose Connect with Telegram, and press Start in the private verification link.
    </p>}
    {item.dashboard_requested_ms && eligible && !(['account_health','broker_read','signals_read'] as Feature[]).every(feature => binding.features.includes(feature)) &&
      <p className="tg-console-hint" role="status">This SterlingHQ user requested Kite and signals dashboard access. Review the read-only preset and approve explicitly.</p>}
    {onOpenBotSetup && !botSettings.data?.configured && <button type="button" className="bac-btn" onClick={onOpenBotSetup}>Open SterlingHQ-user bot setup</button>}
    {!eligible && <p className="tg-console-hint">{binding.status === 'pending'
      ? 'Waiting for the user to press Start from the private Telegram link.'
      : 'Have this user sign in to SterlingHQ → Notifications → Telegram workspace and choose Connect with Telegram. The bot learns their Telegram ID automatically after Start; no manual ID is required.'}</p>}
    {staleDraft && <p className="tg-console-hint" role="alert">Telegram access changed while you were editing. Discard your edits and review the current permissions before saving.</p>}
    {staleDraft && <button type="button" className="bac-btn" onClick={()=>{setSelected(null);setExpiry(null);setDraftRevision(null);}}>Discard stale permission edits</button>}
    <TelegramJourney stage={binding.status === 'approved' && (['account_health','broker_read','signals_read'] as Feature[]).every(feature=>binding.features.includes(feature)) ? 2 : eligible ? 1 : 0} />
    {eligible && <div className="tg-review-summary" aria-label="Permission review summary"><span>Identity verified</span><span>{Object.values(active).filter(Boolean).length} features selected</span><span>{explicit ? 'Unsaved changes' : 'Saved permissions'}</span></div>}
    <fieldset className="tg-console-grants" disabled={!eligible || approve.isPending}><legend>Approved bot features</legend>
      {FEATURES.map(feature => <label key={feature.key} className="tg-console-grant">
        <input type="checkbox" aria-label={`${feature.title} for ${item.username}`} checked={active[feature.key]}
          onChange={event => {setDraftRevision(draftRevision ?? binding.revision);setSelected({...active, [feature.key]:event.target.checked});}} />
        <span><strong>{feature.title}</strong><small>{feature.description}</small></span></label>)}
    </fieldset>
    {eligible && <button className="bac-btn" type="button" disabled={approve.isPending}
      onClick={() => {setDraftRevision(draftRevision ?? binding.revision);setSelected({...active, account_health:true, broker_read:true, signals_read:true});}}>
      Select standard read-only dashboard access
    </button>}
    {eligible && <p className="tg-console-hint">This preset selects Kite connection, funds, positions, orders and signals only. Review the choices and press Approve/Save to grant access; it never enables trading or changes bot alert routing.</p>}
    {eligible && <div className="tg-console-actions">
      <label className="tg-console-expiry">Permission expiration (optional)
        <input type="datetime-local" value={expiry ?? originalExpiry} onChange={e=>{setDraftRevision(draftRevision ?? binding.revision);setExpiry(e.target.value);}} />
      </label>
      <button className="bac-btn bac-btn-primary" type="button" disabled={approve.isPending || staleDraft || ((expiry ?? originalExpiry) !== '' && new Date(expiry ?? originalExpiry).getTime() <= Date.now())}
        onClick={()=>approve.mutate()}>{binding.status === 'approved' ? 'Save feature permissions' : 'Approve Telegram access'}</button>
      {binding.status === 'approved' && <button className="bac-btn" type="button" disabled={revoke.isPending}
        onClick={()=>{if(window.confirm('Revoke Telegram access for this user?')) revoke.mutate();}}>Revoke access</button>}
      {binding.status === 'approved' && active.mfa_help && <button className="bac-btn" type="button" disabled={sendMfa.isPending || explicit}
        onClick={()=>sendMfa.mutate()}>Send authenticator invitation</button>}
      {binding.status === 'approved' && binding.features.includes('alerts') && <div className="tg-console-delivery" aria-label="Telegram alert delivery migration">
        <strong>Alert delivery: {item.delivery.mode === 'user_bot' ? 'SterlingHQ-user bot active' : 'Legacy routing'}</strong>
        {item.delivery.mode === 'legacy' && <p>{(item.delivery.in_flight_legacy ?? 0) > 0
          ? `${item.delivery.in_flight_legacy} legacy send(s) still in flight or awaiting supervised recovery. Cutover is blocked; no record is automatically cleared.`
          : confirmed
          ? 'Private Telegram delivery confirmed. Activation requires an empty trade-lifecycle queue and zero in-flight legacy sends.'
          : 'The user must open the private user bot and choose “Confirm alert delivery” before migration. Information views work independently of alert routing.'}</p>}
        {item.delivery.mode === 'legacy' && <button type="button" className="bac-btn" disabled={!canCutover || cutover.isPending || explicit}
          onClick={()=>cutover.mutate()}>{cutover.isPending ? 'Checking alert queue…' : 'Activate user-bot alerts'}</button>}
        {item.delivery.mode === 'user_bot' && <p>Legacy recipients are preserved for audit, but not selected. Revocation queues undelivered lifecycle alerts without reverting to the old bot.</p>}
        {cutover.error && <p role="alert">{cutover.error.message}</p>}
        {cutover.isSuccess && <p role="status">The user-bot route is active. Legacy recipients were not modified.</p>}
      </div>}
    </div>}
    {[approve.error, revoke.error, sendMfa.error].filter(Boolean).map((err,i)=><p role="alert" key={i}>{err?.message}</p>)}
    {approve.isSuccess && <p role="status">Permissions saved and audited.</p>}
    {revoke.isSuccess && <p role="status">User bot access revoked.</p>}
    {sendMfa.isSuccess && <p role="status">Secret-free setup invitation delivered. The user signs in to SterlingHQ to see their own QR.</p>}
  </article>;
}

export function TelegramAccessHub() {
  const [tab, setTab] = useState<'bots' | 'users'>('users');
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all'|'verified'|'approved'|'requests'|'review'>('review');
  const query = useQuery({queryKey:['admin-user-telegram'],queryFn:()=>api.get<Directory>(ROOT+'/users'),refetchInterval:10_000,retry:false});
  const dashboardNeedsGrant = (u: Member) => !!u.dashboard_requested_ms &&
    !(['account_health','broker_read','signals_read'] as Feature[]).every(feature => u.binding.features.includes(feature));
  const list = useMemo(()=>(query.data?.users||[]).filter(u=>u.active &&
    (filter==='all' || (filter==='review' ? u.binding.status==='verified' || dashboardNeedsGrant(u) : filter==='requests' ? dashboardNeedsGrant(u) : u.binding.status===filter)) &&
    (u.username+' '+u.binding.telegram_id).toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a,b)=>Number(dashboardNeedsGrant(b))-Number(dashboardNeedsGrant(a))),[query.data,filter,search]);
  const pending = (query.data?.users || []).filter(u => u.active &&
    (u.binding.status==='verified' || dashboardNeedsGrant(u))).length;
  const requested = (query.data?.users || []).filter(u => u.active && dashboardNeedsGrant(u)).length;
  const approved = (query.data?.users || []).filter(u=>u.binding.status==='approved').length;
  return <section className="tg-console" aria-label="Telegram administration">
    <header className="tg-console-hero"><div><span className="tg-console-eyebrow" style={{textTransform:"none"}}>SterlingHQ / Integrations</span><h2>Telegram workspace</h2>
      <p>Review verified requests, choose permissions and help users get connected.</p></div>
      <div className="tg-console-metrics"><div><strong>{approved}</strong><span>Approved users</span></div><div><strong>{pending}</strong><span>Awaiting review</span></div><div><strong>{requested}</strong><span>Dashboard requests</span></div></div></header>
    <nav className="tg-console-tabs" aria-label="Telegram settings sections">
      <button type="button" aria-current={tab==='bots'?'page':undefined} onClick={()=>setTab('bots')}>Bot connections</button>
      <button type="button" aria-current={tab==='users'?'page':undefined} onClick={()=>setTab('users')}>User access {pending>0?'('+pending+')':''}</button>
    </nav>
    {tab==='bots' ? <div className="tg-console-bot-grid"><article className="tg-console-card tg-console-bot">
        <span className="tg-console-eyebrow">01 / PLATFORM CONTROL</span><h3>Administrator Bot</h3>
        <p>Private administrator operations and platform diagnostics only. No customer's Kite identity or trading permission is inherited.</p>
        <SystemTelegramBot />
      </article><BotSetup /></div> : <>
      <div className="tg-review-intro"><h3>{pending ? `${pending} ${pending === 1 ? 'user needs' : 'users need'} your review` : 'Your review queue is clear'}</h3><p>Verify the identity, select the requested read-only features, then save. Alert delivery is managed separately.</p></div>
      <div className="tg-console-toolbar"><label>Search users<input type="search" placeholder="Name or Telegram ID" value={search} onChange={e=>setSearch(e.target.value)} /></label>
        <label>Access state<select value={filter} onChange={e=>setFilter(e.target.value as typeof filter)}><option value="review">Needs review</option><option value="all">All users</option><option value="requests">Dashboard requests</option><option value="verified">Awaiting approval</option><option value="approved">Approved</option></select></label></div>
      {query.isLoading && <p role="status">Loading enrollment approvals…</p>}
      {query.isError && <p role="alert">{query.error.message}</p>}
      {!query.isLoading && !list.length && <p className="tg-console-empty">No users match this view. Choose All users to find someone or review an existing connection.</p>}
      <div className="tg-console-users">{list.map(u=><TelegramUserAccessCard key={u.user_id} userId={u.user_id} name={u.username} onOpenBotSetup={() => setTab('bots')}/>)}</div>
    </>}
    <footer className="tg-console-note">A verified Telegram ID does not authorize SterlingHQ sign-in, Kite login, MFA reset, or live trading. Only independently granted, implemented bot features are available.</footer>
  </section>;
}
