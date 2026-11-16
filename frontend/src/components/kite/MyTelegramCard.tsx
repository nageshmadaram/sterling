import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import './myTelegramEnrollment.css';

type State = 'unlinked' | 'pending' | 'verified' | 'approved' | 'revoked';
type Profile = { binding: { status: State; telegram_id: string; features: string[]; verified: boolean };
  bot: { configured: boolean; username: string; bot_link: string };
  dashboard_request?: {status:'link_required'|'not_requested'|'pending'|'enabled';requested_ms:number|null};
  delivery?: { mode:'legacy'|'user_bot'; confirmed_ms:number|null; activated_ms:number|null } };
type Enrollment = { status: State; bot_link: string; expires_in_seconds: number; instructions: string };
const NAME: Record<string, string> = {
  alerts: 'Telegram alerts',
  account_health: 'Kite connection status',
  mfa_help: 'Authenticator recovery guidance',
  broker_read: 'Kite funds, positions and orders (read only)',
  signals_read: 'Sterling signal snapshots (read only)',
};

/** Verified, two-party user enrollment. Never uses the administrator controller bot. */
export function MyTelegramCard() {
  const qc = useQueryClient();
  const [telegramId, setTelegramId] = useState('');
  const [invite, setInvite] = useState('');
  const query = useQuery({queryKey: ['telegram-user-me'], queryFn: () => api.get<Profile>('/api/v1/telegram-user/me'),
    retry: false, refetchInterval: 10_000});
  const request = useMutation({mutationFn: () => api.post<Enrollment>('/api/v1/telegram-user/enrollment', {telegram_id:telegramId.trim()}),
    onSuccess: response => {setInvite(response.bot_link);setTelegramId('');void qc.invalidateQueries({queryKey: ['telegram-user-me']});}});
  const connect = useMutation({mutationFn: () => api.post<Enrollment>('/api/v1/telegram-user/enrollment/quick', {}),
    onSuccess: response => {setInvite(response.bot_link);void qc.invalidateQueries({queryKey:['telegram-user-me']});}});
  const requestDashboard = useMutation({mutationFn: () => api.post<{status:string;requested_ms:number|null}>('/api/v1/telegram-user/dashboard-request',{}),
    onSuccess: () => void qc.invalidateQueries({queryKey:['telegram-user-me']})});
  const state = query.data?.binding;
  const dashboardRequest = query.data?.dashboard_request;
  const hasDashboard = !!state && ['account_health','broker_read','signals_read'].every(feature => state.features.includes(feature));
  const dashboardActions = !hasDashboard && (state?.status === 'approved' || state?.status === 'verified') ?
    <div className="tg-enrollment-primary" aria-label="My read-only dashboard access">
      <strong>Kite &amp; signals dashboard</strong>
      {dashboardRequest?.status === 'pending' || requestDashboard.isSuccess
        ? <p role="status">Dashboard access requested. Your administrator can review and approve it; no financial information is shared until approval.</p>
        : <><p>Request read-only access to your own Kite connection, funds, positions, orders and Sterling signals. No trading or broker login permissions.</p>
          <button type="button" className="bac-btn bac-btn-primary" disabled={requestDashboard.isPending}
            onClick={()=>requestDashboard.mutate()}>{requestDashboard.isPending ? 'Sending request…' : 'Request my dashboard access'}</button></>}
      {requestDashboard.error && <p role="alert">{requestDashboard.error.message}</p>}
    </div> : null;
  const bot = query.data?.bot;
  const ready = /^[1-9][0-9]{4,19}$/.test(telegramId.trim());
  return <section className="tg-enrollment" aria-label="My Telegram access">
    <header className="tg-enrollment-head"><div><span className="tg-enrollment-eyebrow">MY INTEGRATIONS</span><h3>Telegram workspace</h3>
      <p>Private, account-specific updates controlled by your Sterling administrator.</p></div>
      <span className="tg-enrollment-state" data-state={state?.status || 'unlinked'}>{state?.status || 'Not linked'}</span></header>
    {query.isLoading && <p role="status">Checking Telegram account…</p>}
    {query.isError && <p role="alert">Cannot load your Telegram access: {query.error.message}</p>}
    {query.data && <>
      {state?.status === 'approved' ? <div className="tg-enrollment-approved">
        <strong>Your Telegram identity is approved</strong><p>Telegram ID: {state.telegram_id}. Open the user bot to see your available commands.</p>
        {state.features.includes('alerts') && <p role="status">{query.data?.delivery?.mode === 'user_bot'
          ? 'Private Sterling-user bot alert delivery is active.'
          : 'Your administrator can enable alert delivery after you select “Confirm private alert delivery” in the user bot.'}</p>}
        <div className="tg-enrollment-features"><strong>Enabled features</strong><ul>{state.features.length
          ? state.features.map(feature=><li key={feature}>{NAME[feature] || feature}</li>)
          : <li>No features granted yet. Contact your administrator.</li>}</ul></div>
        {bot?.bot_link && <a className="bac-btn bac-btn-primary" target="_blank" rel="noreferrer" href={bot.bot_link}>Open my Telegram dashboard</a>}
        {dashboardActions}
        <p>Use /menu in the private bot. Only features approved for your Sterling account are shown.</p>
      </div> : <>
        <div className="tg-enrollment-steps tg-enrollment-steps--simple"><div><strong>01</strong><span>Connect with Telegram and tap Start</span></div>
          <div><strong>02</strong><span>Administrator approves read-only access</span></div></div>
        {state?.status==='verified' && <p className="tg-enrollment-message" role="status">Identity verified. Waiting for your Sterling administrator to approve your permissions.</p>}
        {state?.status==='verified' && dashboardActions}
        {state?.status==='pending' && !invite && <p className="tg-enrollment-message">Your request is pending. If your private invitation expired, you can request another after the cooldown.</p>}
        {state?.status==='revoked' && <p className="tg-enrollment-message">Your previous Telegram access was revoked. Request a fresh, verified link to enroll again.</p>}
        {!bot?.configured ? <div className="tg-enrollment-message" role="status">
          <strong>Telegram enrollment is not available yet.</strong>
          <p>Your Sterling administrator must create and verify the separate user bot under Administration → Telegram → Bot connections. Only an administrator can supply the bot credential.</p>
          <p>You cannot complete this step from your account. This page automatically checks for setup changes every 10 seconds; once the bot is ready, connect without typing your Telegram ID.</p>
          <p>Do not use the administrator control bot or share any bot token or Sterling authentication secret.</p>
        </div> : <>
          <div className="tg-enrollment-primary">
            <strong>Connect your Telegram account</strong>
            <p>No Telegram ID, bot token or separate registration form. Sterling creates a secure, one-time link associated with your signed-in account.</p>
            {state?.status !== 'verified' && <button type="button" className="bac-btn bac-btn-primary"
              disabled={connect.isPending} onClick={()=>connect.mutate()}>
              {connect.isPending ? 'Preparing connection…' : state?.status === 'pending' ? 'Get a new Telegram link' : 'Connect with Telegram'}
            </button>}
            {connect.error && <p role="alert">{connect.error.message}</p>}
          </div>
          <details className="tg-enrollment-manual"><summary>Advanced: connect using a numeric Telegram ID</summary>
          <form className="tg-enrollment-form" onSubmit={e=>{e.preventDefault();if(ready)request.mutate();}}>
            <label htmlFor="sterling-own-telegram-id">Your numeric Telegram user ID</label>
            <input id="sterling-own-telegram-id" inputMode="numeric" type="text" pattern="[1-9][0-9]{4,19}" maxLength={20}
              placeholder="e.g. 123456789" autoComplete="off" value={telegramId} onChange={e=>setTelegramId(e.target.value)} />
            <small>Only your personal Telegram account ID, never a channel, group ID or username. Open the user bot and press Start to learn your ID.</small>
            <button className="bac-btn bac-btn-primary" disabled={!ready || request.isPending}>{request.isPending ? 'Creating secure invitation…' : 'Request Telegram access'}</button>
          </form>
          {request.error && <p role="alert">{request.error.message}</p>}
          </details>
          {invite && <div className="tg-enrollment-message" role="status"><strong>Your private invitation is ready</strong>
            <p>Open with your own Telegram account and tap Start. No numeric Telegram ID is needed for one-tap connections. This link expires in {Math.ceil(((connect.data || request.data)?.expires_in_seconds || 900) / 60)} minutes. If it expires, request a new one after the cooldown. Your administrator reviews the verified request.</p>
            <a href={invite} target="_blank" rel="noreferrer">Open secure Telegram invitation</a></div>}
          {!invite && <p className="tg-enrollment-message">If you already started @{bot.username} before, use Connect with Telegram above to bind that Telegram account to your Sterling login.</p>}
        </>}
      </>}
    </>}
    <footer>Telegram access never replaces Sterling sign-in or Kite's authenticator. Setup keys, QR codes, recovery codes and broker tokens are never sent through a bot.</footer>
  </section>;
}
