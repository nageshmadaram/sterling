import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import type { User } from '../kite/SterlingUsersPanel';
type Target = { id: string; label: string; chat_id: string; enabled: boolean; bot_token_set: boolean; bot_token_hint?: string; reachable?: boolean };
type SystemBot = { configured: boolean; token_hint: string; chat_id: string; source: 'environment' | 'database' | 'none'; env_overrides: { bot_token: boolean; chat_id: boolean }; verified: boolean };
type SystemBotCheck = { ok: boolean; error_code: string; message: string; polling?: { state?: string; error_code?: string; last_poll_at_ms?: number | null } };

/** Replace a saved destination's token or chat in place (after a BotFather /revoke), then test it. */
function TargetEdit({ path, userId, target }: { path: string; userId: string; target: Target }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false), [token, setToken] = useState(''), [chat, setChat] = useState('');
  const refresh = () => void qc.invalidateQueries({ queryKey: ['admin-telegram', userId] });
  const url = path + '/' + encodeURIComponent(target.id);
  const save = useMutation({ mutationFn: () => api.patch(url, { bot_token: token || undefined, chat_id: chat || undefined }),
    onSuccess: () => { setToken(''); setChat(''); setOpen(false); refresh(); }, onError: () => setToken('') });
  const test = useMutation({ mutationFn: () => api.post<Target>(url + '/test'), onSuccess: refresh });
  return <>
    <button className="bac-btn" type="button" disabled={test.isPending} onClick={() => test.mutate()}>Send test</button>{' '}
    <button className="bac-btn" type="button" aria-expanded={open} onClick={() => setOpen(v => !v)}>Replace token or chat</button>
    {test.data && <p role="status">{test.data.reachable ? 'Telegram accepted the test. Check the chat.' : 'Telegram did not accept the test. Check the token and chat ID, and press Start in the chat.'}</p>}
    {test.error && <p role="alert">{test.error.message}</p>}
    {open && <form className="admin-secret-form" onSubmit={e => { e.preventDefault(); save.mutate(); }}>
      <label>New bot token<input className="bac-input" type="password" autoComplete="new-password" maxLength={512} placeholder="Leave blank to keep the current token" value={token} onChange={e => setToken(e.target.value)} /></label>
      <label>New chat ID<input className="bac-input" maxLength={128} placeholder={`Leave blank to keep ${target.chat_id}`} value={chat} onChange={e => setChat(e.target.value)} /></label>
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
  const check = useMutation({ mutationFn: () => api.post<SystemBotCheck>('/api/v1/kite/telegram/control/check', {}) });
  const delivery = useMutation({ mutationFn: () => api.post<SystemBotCheck>('/api/v1/kite/telegram/system/test', {}) });
  const save = useMutation({ mutationFn: () => api.put<SystemBot>(path, { bot_token: token || undefined, chat_id: chat || undefined }),
    onSuccess: data => { setToken(''); setChat(''); qc.setQueryData(['system-telegram'], data); check.reset(); delivery.reset(); }, onError: () => setToken('') });
  const bot = query.data;
  const locked = bot?.env_overrides.bot_token;
  return <article className="admin-connection" aria-label="System Telegram bot"><h3>System bot</h3>
    <p>Sends system alerts and answers /menu. Replace its token here after revoking it in @BotFather.</p>
    {query.isLoading && <p role="status">Loading…</p>}{query.isError && <p role="alert">{query.error.message}</p>}
    {bot && <p>{bot.configured ? `Token •••${bot.token_hint} · chat ${bot.chat_id}${bot.verified ? ' · last test accepted' : ''}` : 'Not configured'}{bot.source === 'environment' ? ' · set in backend/.env' : ''}</p>}
    <p>Last test accepted does not prove the bot is responding now. A read-only connection check verifies credentials, webhook ownership and the polling worker without consuming messages.</p>
    <button className="bac-btn" type="button" disabled={check.isPending || !bot?.configured} onClick={() => check.mutate()}>
      {check.isPending ? 'Checking bot…' : 'Check bot connection'}
    </button>
    {check.isError && <p role="alert">Telegram check could not complete: {check.error.message}</p>}
    {check.data && <p role={check.data.ok ? 'status' : 'alert'}>
      {check.data.ok ? 'Bot connected and polling. ' : `Telegram not responding (${check.data.error_code || 'UNKNOWN'}). `}
      {check.data.message}
    </p>}
    <button className="bac-btn" type="button" disabled={delivery.isPending || !bot?.configured} onClick={() => delivery.mutate()}>
      {delivery.isPending ? 'Sending test…' : 'Send test to system chat'}
    </button>
    {delivery.isError && <p role="alert">Telegram delivery test failed: {delivery.error.message}</p>}
    {delivery.data && <p role={delivery.data.ok ? 'status' : 'alert'}>
      {delivery.data.ok ? 'Test accepted. ' : `Test failed (${delivery.data.error_code || 'SEND_FAILED'}). `}
      {delivery.data.message}
    </p>}
    {locked ? <p>The token is set in the server environment (backend/.env), which overrides this page. Remove TELEGRAM_BOT_TOKEN/TELEGRAM_TOKEN there and restart to manage it here.</p> :
    <form className="admin-secret-form" onSubmit={e => { e.preventDefault(); save.mutate(); }}>
      <label>New bot token<input className="bac-input" type="password" autoComplete="new-password" maxLength={512} placeholder="From @BotFather · 123456789:ABC-DEF…" value={token} onChange={e => setToken(e.target.value)} /></label>
      <label>New chat ID<input className="bac-input" maxLength={128} disabled={bot?.env_overrides.chat_id} placeholder={bot?.chat_id ? `Leave blank to keep ${bot.chat_id}` : 'Your chat ID'} value={chat} onChange={e => setChat(e.target.value)} /></label>
      <p>Sterling sends a confirmation message first and saves only if Telegram accepts it.</p>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending || (!token && !chat)}>{save.isPending ? 'Checking with Telegram…' : 'Test and save'}</button>
      {save.error && <p role="alert">{save.error.message}</p>}{save.isSuccess && <p role="status">Saved. Check Telegram for the confirmation message.</p>}
    </form>}
  </article>;
}
export function UserTelegram({ userId }: { userId: string }) {
  const qc = useQueryClient();
  const path = `/api/v1/admin/users/${encodeURIComponent(userId)}/telegram`;
  const query = useQuery({ queryKey: ['admin-telegram', userId], queryFn: () => api.get<{ targets: Target[] }>(path) });
  const [label, setLabel] = useState(''), [token, setToken] = useState(''), [chat, setChat] = useState('');
  const save = useMutation({ mutationFn: () => api.post(path, { label, bot_token: token, chat_id: chat }),
    onSuccess: () => { setLabel(''); setToken(''); setChat(''); void qc.invalidateQueries({ queryKey: ['admin-telegram', userId] }); }, onError: () => setToken('') });
  const remove = useMutation({ mutationFn: (id: string) => api.delete(path + '/' + encodeURIComponent(id)), onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin-telegram', userId] }) });
  return <div className="admin-connections-layout"><div>{query.isLoading && <p role="status">Loading destinations…</p>}{query.isError && <p role="alert">{query.error.message}</p>}
    {query.data?.targets.map(target => <article className="admin-connection" key={target.id}><h3>{target.label}</h3><p>Recipient: {target.chat_id}</p><p>{target.enabled ? 'Enabled' : 'Disabled'} · Bot token {target.bot_token_set ? `saved and masked${target.bot_token_hint ? ` (•••${target.bot_token_hint})` : ''}` : 'not configured'}</p>
      <TargetEdit path={path} userId={userId} target={target} />{' '}
      <button className="bac-btn" disabled={remove.isPending} onClick={() => { if (window.confirm(`Remove destination ${target.label}?`)) remove.mutate(target.id); }}>Remove destination</button></article>)}
    {query.data?.targets.length === 0 && <p>No Telegram destinations are configured for this user.</p>}{remove.error && <p role="alert">{remove.error.message}</p>}</div>
    <form className="admin-connection admin-secret-form" onSubmit={event => { event.preventDefault(); save.mutate(); }}><h3>Add Telegram destination</h3>
      <label>Destination label<input className="bac-input" required maxLength={100} value={label} onChange={e => setLabel(e.target.value)} /></label>
      <label>Bot token<input className="bac-input" type="password" required autoComplete="new-password" maxLength={512} value={token} onChange={e => setToken(e.target.value)} /></label>
      <label>Recipient chat ID<input className="bac-input" required maxLength={128} value={chat} onChange={e => setChat(e.target.value)} /></label>
      <p>Saving does not send a message. This configures an alert destination; the platform control bot remains separate.</p>
      <button className="bac-btn bac-btn-primary" disabled={save.isPending}>Save destination</button>
      {save.error && <p role="alert">{save.error.message}</p>}{save.isSuccess && <p role="status">Destination saved. No test message was sent.</p>}
    </form></div>;
}
export function CentralIntegrations({ users }: { users: User[] }) {
  const [selected, setSelected] = useState('');
  return <section className="admin-wide"><h2>Telegram integrations</h2><p>Manage alert credentials and recipients for Sterling users.</p>
    <SystemTelegramBot />
    <div className="admin-assignees">{users.filter(user=>user.active).map(user=><button key={user.id} type="button" aria-pressed={selected===user.id} onClick={()=>setSelected(user.id)}>{user.username}</button>)}</div>
    {selected ? <UserTelegram key={selected} userId={selected} /> : <p>Select a user to manage their Telegram destinations.</p>}
  </section>;
}
