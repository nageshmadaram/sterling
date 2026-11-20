import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
export type Target = { id: string; label: string; chat_id: string; enabled: boolean; bot_token_set: boolean; bot_token_hint?: string; reachable?: boolean; system_bot?: boolean; credential_error?: string };
type SystemBotCheck = {ok:boolean;error_code:string;message:string};
type SystemBot = { configured: boolean; token_hint: string; chat_id: string; source: 'environment' | 'database' | 'none'; env_overrides: { bot_token: boolean; chat_id: boolean }; verified: boolean; bot_username?: string; bot_link?: string };
export type Recipient = { id: string; username: string; active: boolean; telegram: Target[] };

const CHAT_SHAPE = /^-?\d{4,20}$/;
const targetsPath = (userId: string) => `/api/v1/admin/users/${encodeURIComponent(userId)}/telegram`;

/** Every change refreshes both the per-user list and the directory the recipients table reads. */
function useRefresh(userId: string) {
  const qc = useQueryClient();
  return () => { void qc.invalidateQueries({ queryKey: ['admin-telegram', userId] }); void qc.invalidateQueries({ queryKey: ['admin-directory'] }); };
}

function status(target?: Target): string {
  if (!target) return 'Not linked';
  if (!target.enabled) return 'Paused';
  return target.reachable ? 'Reachable' : 'Not reachable yet';
}

/** The link users open to press Start once, so the SterlingHQ bot may message them. */
export function BotLink() {
  const query = useQuery({ queryKey: ['system-telegram'], queryFn: () => api.get<SystemBot>('/api/v1/kite/telegram/system'), retry: false });
  const [copied, setCopied] = useState(false);
  const link = query.data?.bot_link;
  if (!link) return null;
  return <p className="admin-bot-link"><strong>Administrator bot only.</strong> The link <a href={link} target="_blank" rel="noreferrer">{link}</a>{' '}
    <button className="bac-btn" type="button" onClick={() => { void navigator.clipboard?.writeText(link); setCopied(true); }}>{copied ? 'Copied' : 'Copy link'}</button>{' '}
    is for the administrator. Do not enroll customers through the administrator bot. Configure the shared SterlingHQ-user bot under Administration → Telegram → Bot connections instead.</p>;
}

/** Replace a saved destination's token or chat in place (after a BotFather /revoke), then test it. */
function TargetEdit({ path, userId, target }: { path: string; userId: string; target: Target }) {
  const refresh = useRefresh(userId);
  const [open, setOpen] = useState(false), [token, setToken] = useState(''), [chat, setChat] = useState('');
  const url = path + '/' + encodeURIComponent(target.id);
  const save = useMutation({ mutationFn: () => api.patch(url, { bot_token: token || undefined, chat_id: chat || undefined }),
    onSuccess: () => { setToken(''); setChat(''); setOpen(false); refresh(); }, onError: () => setToken('') });
  const toggle = useMutation({ mutationFn: () => api.patch(url, { enabled: !target.enabled }), onSuccess: refresh });
  const test = useMutation({ mutationFn: () => api.post<Target>(url + '/test'), onSuccess: refresh });
  return <>
    <button className="bac-btn" type="button" disabled={test.isPending} onClick={() => test.mutate()}>Send test</button>{' '}
    <button className="bac-btn" type="button" disabled={toggle.isPending} onClick={() => toggle.mutate()}>{target.enabled ? 'Pause alerts' : 'Resume alerts'}</button>{' '}
    <button className="bac-btn" type="button" aria-expanded={open} onClick={() => setOpen(v => !v)}>{target.system_bot ? 'Change chat' : 'Replace token or chat'}</button>
    {test.data && <p role="status">{test.data.reachable ? 'Telegram accepted the test. Check the chat.' : 'Telegram did not accept the test. The user must open the bot and tap Start; check the chat ID.'}</p>}
    {(test.error || toggle.error) && <p role="alert">{(test.error || toggle.error)?.message}</p>}
    {open && <form className="admin-secret-form" onSubmit={e => { e.preventDefault(); save.mutate(); }}>
      {!target.system_bot && <label>New bot token<input className="bac-input" type="password" autoComplete="new-password" maxLength={512} placeholder="Leave blank to keep the current token" value={token} onChange={e => setToken(e.target.value)} /></label>}
      <label>New chat ID<input className="bac-input" inputMode="numeric" maxLength={128} placeholder={`Leave blank to keep ${target.chat_id}`} value={chat} onChange={e => setChat(e.target.value)} /></label>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending || (!token && !chat)}>Save changes</button>
      {save.error && <p role="alert">{save.error.message}</p>}
    </form>}
  </>;
}

/** The primary bot: system alerts and the /menu control bot. Saved only after Telegram accepts a message. */
export function SystemTelegramBot() {
  const qc = useQueryClient();
  const path = '/api/v1/kite/telegram/system';
  const query = useQuery({ queryKey: ['system-telegram'], queryFn: () => api.get<SystemBot>(path) });
  const [token, setToken] = useState(''), [chat, setChat] = useState('');
  const check = useMutation({mutationFn:()=>api.post<SystemBotCheck>('/api/v1/kite/telegram/control/check',{})});
  const delivery = useMutation({mutationFn:()=>api.post<SystemBotCheck>('/api/v1/kite/telegram/system/test',{})});
  const save = useMutation({ mutationFn: () => api.put<SystemBot>(path, { bot_token: token || undefined, chat_id: chat || undefined }),
    onSuccess: data => { setToken(''); setChat(''); qc.setQueryData(['system-telegram'], data);check.reset();delivery.reset(); }, onError: () => setToken('') });
  const bot = query.data;
  const locked = bot?.env_overrides.bot_token;
  return <article className="admin-connection" aria-label="System Telegram bot"><h3>System bot</h3>
    <p>Administrator control and platform diagnostics only. Customer account details must never flow to this bot. Use one separate SterlingHQ-user bot for all users, with individually verified identities and administrator-approved features.</p>
    {query.isLoading && <p role="status">Loading…</p>}{query.isError && <p role="alert">{query.error.message}</p>}
    {bot && <p>{bot.configured ? `Token •••${bot.token_hint} · chat ${bot.chat_id}${bot.verified ? ' · last test accepted' : ''}` : 'Not configured'}{bot.bot_username ? ` · @${bot.bot_username}` : ''}{bot.source === 'environment' ? ' · set in backend/.env' : ''}</p>}
    <p>Previous delivery verification does not prove /menu polling works now. Check the live bot connection independently from sending a test message.</p>
    <button className="bac-btn" type="button" disabled={check.isPending||!bot?.configured} onClick={()=>check.mutate()}>
      {check.isPending?'Checking bot…':'Check bot connection'}
    </button>
    {check.isError&&<p role="alert">Telegram connection check failed: {check.error.message}</p>}
    {check.data&&<p role={check.data.ok?'status':'alert'}>
      {check.data.ok?'Bot connected and polling. ': `Telegram not responding (${check.data.error_code||'UNKNOWN'}). `}
      {check.data.message}
    </p>}
    <button className="bac-btn" type="button" disabled={delivery.isPending||!bot?.configured} onClick={()=>delivery.mutate()}>
      {delivery.isPending?'Sending test…':'Send test to system chat'}
    </button>
    {delivery.isError&&<p role="alert">Telegram delivery test failed: {delivery.error.message}</p>}
    {delivery.data&&<p role={delivery.data.ok?'status':'alert'}>
      {delivery.data.ok?'Test accepted. ': `Test failed (${delivery.data.error_code||'SEND_FAILED'}). `}
      {delivery.data.message}
    </p>}
    {locked ? <p>The token is set in the server environment (backend/.env), which overrides this page. Remove TELEGRAM_BOT_TOKEN/TELEGRAM_TOKEN there and restart to manage it here.</p> :
    <form className="admin-secret-form" onSubmit={e => { e.preventDefault(); save.mutate(); }}>
      <label>New bot token<input className="bac-input" type="password" autoComplete="new-password" maxLength={512} placeholder="From @BotFather · 123456789:ABC-DEF…" value={token} onChange={e => setToken(e.target.value)} /></label>
      <label>New chat ID<input className="bac-input" maxLength={128} disabled={bot?.env_overrides.chat_id} placeholder={bot?.chat_id ? `Leave blank to keep ${bot.chat_id}` : 'Your chat ID'} value={chat} onChange={e => setChat(e.target.value)} /></label>
      <p>SterlingHQ sends a confirmation message first and saves only if Telegram accepts it.</p>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending || (!token && !chat)}>{save.isPending ? 'Checking with Telegram…' : 'Test and save'}</button>
      {save.error && <p role="alert">{save.error.message}</p>}{save.isSuccess && <p role="status">Saved. Check Telegram for the confirmation message.</p>}
    </form>}
  </article>;
}

/** Link (or re-point) a user's chat on the SterlingHQ bot. No bot token is needed. */
function LinkChat({ userId, current, onDone }: { userId: string; current?: Target; onDone?: () => void }) {
  const refresh = useRefresh(userId);
  const [chat, setChat] = useState('');
  const link = useMutation({ mutationFn: () => api.post<Target>(targetsPath(userId), { label: current?.label || 'Telegram', chat_id: chat.trim() }),
    onSuccess: () => { setChat(''); refresh(); onDone?.(); } });
  const valid = CHAT_SHAPE.test(chat.trim());
  return <form className="admin-link-chat" onSubmit={e => { e.preventDefault(); if (valid) link.mutate(); }}>
    <label>Telegram chat ID<input className="bac-input" inputMode="numeric" maxLength={21} placeholder="e.g. 123456789" value={chat} onChange={e => setChat(e.target.value)} /></label>
    <button className="bac-btn bac-btn-primary" disabled={link.isPending || !valid}>{link.isPending ? 'Linking…' : current ? 'Change chat' : 'Link chat'}</button>
    {link.error && <p role="alert">{link.error.message}</p>}
    {link.data && <p role="status">{link.data.reachable ? 'Linked. SterlingHQ sent a confirmation to that chat.' : 'Linked, but Telegram did not deliver yet: the user must open the bot and tap Start, then press Send test.'}</p>}
  </form>;
}

export function UserTelegram({ userId }: { userId: string }) {
  const refresh = useRefresh(userId);
  const path = targetsPath(userId);
  const query = useQuery({ queryKey: ['admin-telegram', userId], queryFn: () => api.get<{ targets: Target[] }>(path) });
  const [label, setLabel] = useState(''), [token, setToken] = useState(''), [chat, setChat] = useState('');
  const save = useMutation({ mutationFn: () => api.post(path, { label, bot_token: token, chat_id: chat }),
    onSuccess: () => { setLabel(''); setToken(''); setChat(''); refresh(); }, onError: () => setToken('') });
  const remove = useMutation({ mutationFn: (id: string) => api.delete(path + '/' + encodeURIComponent(id)), onSuccess: refresh });
  const sterlingBot = query.data?.targets.find(t => t.system_bot);
  return <div className="admin-connections-layout"><div>{query.isLoading && <p role="status">Loading destinations…</p>}{query.isError && <p role="alert">{query.error.message}</p>}
    {query.data?.targets.map(target => <article className="admin-connection" key={target.id}><h3>{target.label}</h3><p>Recipient: {target.chat_id}</p>
      <p>{status(target)} · {target.system_bot ? 'SterlingHQ bot' : `Own bot ${target.bot_token_set ? `•••${target.bot_token_hint || ''}` : 'token not configured'}`}</p>
      {target.credential_error && <p role="alert">{target.credential_error}</p>}
      <TargetEdit path={path} userId={userId} target={target} />{' '}
      <button className="bac-btn" disabled={remove.isPending} onClick={() => { if (window.confirm(`Stop Telegram alerts to ${target.label} (${target.chat_id})?`)) remove.mutate(target.id); }}>Remove</button></article>)}
    {query.data?.targets.length === 0 && <p>This user receives no Telegram alerts.</p>}{remove.error && <p role="alert">{remove.error.message}</p>}</div>
    <div>
      {!sterlingBot && <article className="admin-connection"><h3>Link Telegram chat</h3><BotLink />
        <LinkChat userId={userId} /></article>}
      <details className="admin-connection"><summary>Advanced: use a separate bot token</summary>
        <form className="admin-secret-form" onSubmit={event => { event.preventDefault(); save.mutate(); }}>
          <label>Destination label<input className="bac-input" required maxLength={100} value={label} onChange={e => setLabel(e.target.value)} /></label>
          <label>Bot token<input className="bac-input" type="password" required autoComplete="new-password" maxLength={512} value={token} onChange={e => setToken(e.target.value)} /></label>
          <label>Recipient chat ID<input className="bac-input" required maxLength={128} value={chat} onChange={e => setChat(e.target.value)} /></label>
          <p>Only for a bot other than the SterlingHQ bot. Saving does not send a message.</p>
          <button className="bac-btn bac-btn-primary" disabled={save.isPending}>Save destination</button>
          {save.error && <p role="alert">{save.error.message}</p>}{save.isSuccess && <p role="status">Destination saved. No test message was sent.</p>}
        </form></details>
      <UserMfaSetupInvite userId={userId} />
    </div></div>;
}

/** Invitation contains NO MFA QR or secret; those exist only in SterlingHQ after sign-in. */
export function UserMfaSetupInvite({ userId }: { userId: string }) {
  const invite = useMutation({mutationFn: () => api.post<{sent:boolean;message:string}>(
    `/api/v1/admin/users/${encodeURIComponent(userId)}/telegram/mfa/setup-invite`, {}),
  });
  return <section className="admin-connection" aria-label="Authenticator setup invitation">
    <h3>Authenticator setup</h3>
    <p>Invite this user to configure SterlingHQ MFA through their verified user-bot chat. The setup QR and manual key are displayed only after they sign in to SterlingHQ.</p>
    <p>Only a separate, reachable SterlingHQ-user bot is allowed. The administrator bot cannot deliver account-setup secrets or links for another user.</p>
    <button type="button" className="bac-btn bac-btn-primary" disabled={invite.isPending}
      onClick={() => invite.mutate()}>
      {invite.isPending ? 'Sending invitation…' : 'Send secure MFA setup invitation'}
    </button>
    {invite.data?.sent && <p role="status">Invitation delivered. The recipient must sign in and complete setup independently.</p>}
    {invite.isError && <p role="alert">{invite.error.message}</p>}
    <small>If MFA is already active, use the separate administrator-verified MFA reset process first. Reset immediately invalidates the user's existing sessions.</small>
  </section>;
}

/** Who receives Telegram alerts: one row per active user, managed only by the administrator. */
export function TelegramRecipients({ users }: { users: Recipient[] }) {
  const [editing, setEditing] = useState('');
  const active = users.filter(user => user.active);
  return <section className="admin-wide" aria-label="Telegram recipients"><h2>Telegram recipients</h2>
    <p>Only the chats linked here receive alerts, each with that user's own alerts. Users cannot change this.</p>
    <BotLink />
    <table className="admin-recipients"><thead><tr><th>User</th><th>Chat</th><th>Status</th><th>Actions</th></tr></thead><tbody>
      {active.map(user => {
        const target = user.telegram.find(t => t.system_bot) ?? user.telegram[0];
        return <RecipientRow key={user.id} user={user} target={target} editing={editing === user.id} onEdit={open => setEditing(open ? user.id : '')} />;
      })}
    </tbody></table>
    {!active.length && <p>No active users.</p>}
    <SystemTelegramBot />
  </section>;
}

function RecipientRow({ user, target, editing, onEdit }: { user: Recipient; target?: Target; editing: boolean; onEdit: (open: boolean) => void }) {
  const refresh = useRefresh(user.id);
  const url = target ? targetsPath(user.id) + '/' + encodeURIComponent(target.id) : '';
  const toggle = useMutation({ mutationFn: () => api.patch(url, { enabled: !target?.enabled }), onSuccess: refresh });
  const test = useMutation({ mutationFn: () => api.post<Target>(url + '/test'), onSuccess: refresh });
  const remove = useMutation({ mutationFn: () => api.delete(url), onSuccess: refresh });
  const error = toggle.error || test.error || remove.error;
  const more = user.telegram.length > 1 ? ` +${user.telegram.length - 1}` : '';
  return <>
    <tr data-status={status(target)}>
      <td>{user.username}</td><td>{target ? target.chat_id + more : '—'}</td><td>{status(target)}</td>
      <td className="admin-recipient-actions">
        <button className="bac-btn" type="button" aria-expanded={editing} onClick={() => onEdit(!editing)}>{target?.system_bot ? 'Change' : 'Link'}</button>
        {target && <>
          <button className="bac-btn" type="button" disabled={test.isPending} onClick={() => test.mutate()}>Test</button>
          <button className="bac-btn" type="button" disabled={toggle.isPending} onClick={() => toggle.mutate()}>{target.enabled ? 'Pause' : 'Resume'}</button>
          <button className="bac-btn" type="button" disabled={remove.isPending} onClick={() => { if (window.confirm(`Stop Telegram alerts to ${user.username}?`)) remove.mutate(); }}>Remove</button>
        </>}
      </td>
    </tr>
    {(editing || error || test.data) && <tr><td colSpan={4}>
      {editing && <LinkChat userId={user.id} current={target?.system_bot ? target : undefined} onDone={() => onEdit(false)} />}
      {test.data && <p role="status">{test.data.reachable ? 'Test delivered.' : 'Not delivered: the user must open the bot and tap Start.'}</p>}
      {error && <p role="alert">{error.message}</p>}
    </td></tr>}
  </>;
}
