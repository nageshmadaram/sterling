import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import './myTelegramEnrollment.css';
import { TelegramJourney } from '../telegram/TelegramJourney';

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
  signals_read: 'SterlingHQ signal snapshots (read only)',
};

/** Verified, two-party user enrollment. Never uses the administrator controller bot. */
export function MyTelegramCard() {
  const qc = useQueryClient();
  const [telegramId, setTelegramId] = useState('');
  const [invitation, setInvitation] = useState<{url:string;expiresAt:number;replaceAt:number;bot:string} | null>(null);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {if (!invitation) return; const timer=setInterval(()=>setNow(Date.now()),1000);return ()=>clearInterval(timer);},[invitation]);
  const acceptInvitation = (response: Enrollment) => {
    const created=Date.now();setNow(created);
    setInvitation({url:response.bot_link,expiresAt:created+response.expires_in_seconds*1000,replaceAt:created+60_000,bot:query.data?.bot.username || ''});
  };
  const query = useQuery({queryKey: ['telegram-user-me'], queryFn: () => api.get<Profile>('/api/v1/telegram-user/me'),
    retry: false, refetchInterval: 10_000});
  const request = useMutation({mutationFn: () => api.post<Enrollment>('/api/v1/telegram-user/enrollment', {telegram_id:telegramId.trim()}),
    onSuccess: response => {acceptInvitation(response);setTelegramId('');void qc.invalidateQueries({queryKey: ['telegram-user-me']});}});
  const connect = useMutation({mutationFn: () => api.post<Enrollment>('/api/v1/telegram-user/enrollment/quick', {}),
    onSuccess: response => {acceptInvitation(response);void qc.invalidateQueries({queryKey:['telegram-user-me']});}});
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
        : <><p>Request read-only access to your own Kite connection, funds, positions, orders and SterlingHQ signals. No trading or broker login permissions.</p>
          <button type="button" className="bac-btn bac-btn-primary" disabled={requestDashboard.isPending}
            onClick={()=>requestDashboard.mutate()}>{requestDashboard.isPending ? 'Sending request…' : 'Request my dashboard access'}</button></>}
      {requestDashboard.error && <p role="alert">{requestDashboard.error.message}</p>}
    </div> : null;
  const bot = query.data?.bot;
  const verified = state?.status === 'verified' || state?.status === 'approved';
  const sameBot = !!bot?.configured && invitation?.bot === bot.username;
  const invite = !verified && sameBot && invitation && now < invitation.expiresAt ? invitation.url : '';
  const coolingDown = !!invitation && sameBot && now < invitation.replaceAt;
  const enrollmentBusy = connect.isPending || request.isPending;
  useEffect(() => {if(verified || (bot && invitation && !sameBot))setInvitation(null);},[verified,bot?.configured,bot?.username,invitation,sameBot]);
  useEffect(() => {if(state?.status === 'revoked')setInvitation(null);},[state?.status]);
  const ready = /^[1-9][0-9]{4,19}$/.test(telegramId.trim());
  return <section className="tg-enrollment" aria-label="My Telegram access">
    <header className="tg-enrollment-head"><div><span className="tg-enrollment-eyebrow">MY INTEGRATIONS</span><h3>Telegram workspace</h3>
      <p>Private, account-specific updates controlled by your SterlingHQ administrator.</p></div>
      <span className="tg-enrollment-state" data-state={state?.status || 'unlinked'}>{state?.status === 'approved' ? 'Connected' : state?.status === 'verified' ? 'Awaiting approval' : state?.status === 'pending' ? 'Tap Start in Telegram' : state?.status === 'revoked' ? 'Access revoked' : 'Not connected'}</span></header>
    {query.isLoading && <p role="status">Checking Telegram account…</p>}
    {query.isError && <p role="alert">Cannot load your Telegram access: {query.error.message}</p>}
    {query.data && <>
      <TelegramJourney stage={hasDashboard && state?.status === 'approved' ? 2 : verified ? 1 : 0} />
      {state?.status === 'approved' ? <div className="tg-enrollment-approved">
        <strong>Your Telegram identity is approved</strong><p>Telegram ID: {state.telegram_id}. Open the user bot to see your available commands.</p>
        {state.features.includes('alerts') && <p role="status">{query.data?.delivery?.mode === 'user_bot'
          ? 'Private SterlingHQ-user bot alert delivery is active.'
          : 'Your administrator can enable alert delivery after you select “Confirm private alert delivery” in the user bot.'}</p>}
        <div className="tg-enrollment-features"><strong>Enabled features</strong><ul>{state.features.length
          ? state.features.map(feature=><li key={feature}>{NAME[feature] || feature}</li>)
          : <li>No features granted yet. Contact your administrator.</li>}</ul></div>
        {bot?.bot_link && <a className="bac-btn bac-btn-primary" target="_blank" rel="noreferrer" href={bot.bot_link}>Open my Telegram dashboard</a>}
        {dashboardActions}
        <p>Use /menu in the private bot. Only features approved for your SterlingHQ account are shown.</p>
      </div> : <>
        {state?.status==='verified' && <p className="tg-enrollment-message" role="status">Identity verified. Waiting for your SterlingHQ administrator to approve your permissions.</p>}
        {state?.status==='verified' && dashboardActions}
        {state?.status==='pending' && !invite && <p className="tg-enrollment-message">Your request is pending. If your private invitation expired, you can request another after the cooldown.</p>}
        {state?.status==='revoked' && <p className="tg-enrollment-message">Your previous Telegram access was revoked. Request a fresh, verified link to enroll again.</p>}
        {!bot?.configured ? <div className="tg-enrollment-message" role="status">
          <strong>Telegram enrollment is not available yet.</strong>
          <p>Your SterlingHQ administrator must create and verify the separate user bot under Administration → Telegram → Bot connections. Only an administrator can supply the bot credential.</p>
          <p>You cannot complete this step from your account. This page automatically checks for setup changes every 10 seconds; once the bot is ready, connect without typing your Telegram ID.</p>
          <p>Do not use the administrator control bot or share any bot token or SterlingHQ authentication secret.</p>
        </div> : <>
          {!verified && !invite && <div className="tg-enrollment-primary">
            <strong>Connect your Telegram account</strong>
            <p>No Telegram ID, bot token or separate registration form. SterlingHQ creates a secure, one-time link associated with your signed-in account.</p>
            {!verified && !invite && <button type="button" className="bac-btn bac-btn-primary"
              disabled={enrollmentBusy || coolingDown} onClick={()=>connect.mutate()}>
              {connect.isPending ? 'Preparing connection…' : state?.status === 'pending' ? 'Get a new Telegram link' : 'Connect with Telegram'}
            </button>}
            {!invite && connect.error && <p role="alert">{connect.error.message}</p>}
          </div>}
          {invite && invitation && <div className="tg-enrollment-primary tg-enrollment-invitation" role="status"><strong>Your private invitation is ready</strong>
            <p>Open with your own Telegram account and tap Start. No numeric Telegram ID is needed for one-tap connections. Your administrator reviews the verified request.</p>
            <a className="bac-btn bac-btn-primary" href={invite} target="_blank" rel="noreferrer">Open secure Telegram invitation</a>
            <small>Link expires in {Math.ceil((invitation.expiresAt-now)/60_000)} minutes. Keep it private.</small>
            <button type="button" className="bac-btn" disabled={enrollmentBusy || coolingDown} onClick={()=>connect.mutate()}>
              {coolingDown ? `New link available in ${Math.ceil((invitation.replaceAt-now)/1000)}s` : 'Replace invitation link'}</button>
            {connect.error && <p role="alert">{connect.error.message}</p>}
          </div>}
          {!invite && invitation && sameBot && !verified && <p className="tg-enrollment-message" role="status">Your invitation expired. Create a new link to continue.</p>}
          {!verified && <details className="tg-enrollment-manual"><summary>Advanced: connect using a numeric Telegram ID</summary>
          <form className="tg-enrollment-form" onSubmit={e=>{e.preventDefault();if(ready && !enrollmentBusy && !coolingDown)request.mutate();}}>
            <label htmlFor="sterling-own-telegram-id">Your numeric Telegram user ID</label>
            <input id="sterling-own-telegram-id" inputMode="numeric" type="text" pattern="[1-9][0-9]{4,19}" maxLength={20}
              placeholder="e.g. 123456789" autoComplete="off" value={telegramId} onChange={e=>setTelegramId(e.target.value)} />
            <small>Only your personal Telegram account ID, never a channel, group ID or username. Open the user bot and press Start to learn your ID.</small>
            <button className="bac-btn bac-btn-primary" disabled={!ready || enrollmentBusy || coolingDown}>{request.isPending ? 'Creating secure invitation…' : 'Request Telegram access'}</button>
          </form>
          {request.error && <p role="alert">{request.error.message}</p>}
          {!invite && !verified && <p className="tg-enrollment-message">If you already started @{bot.username} before, use Connect with Telegram above to bind that Telegram account to your SterlingHQ login.</p>}
          </details>}

        </>}
      </>}
    </>}
    <footer>Telegram access never replaces SterlingHQ sign-in or Kite's authenticator. Setup keys, QR codes, recovery codes and broker tokens are never sent through a bot.</footer>
  </section>;
}
