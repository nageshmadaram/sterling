import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { useKiteAccounts } from '../../hooks/useKite';
import { KiteMobileAppCodeHandoff } from './KiteMobileAppCodeHandoff';
import { KiteRejectedCredentialsEditor } from './KiteRejectedCredentialsEditor';
import './KiteAssistedLoginJourney.css';

type Attempt = { id: string; account_id: string; username: string; phase: string; message: string; credential_status?: string; error_code?: string; stage?: string; test_only?: boolean; verification_method?: string };
const BASE = '/api/v1/kite/assisted-login';
const steps = [
  ['opening', 'Opening Kite'],
  ['submitting_password', 'Submitting saved credentials'],
  ['awaiting_totp', 'Waiting for your TOTP'],
  ['verifying_totp', 'Verifying TOTP'],
  ['saving_session', 'Saving broker session'],
  ['done', 'Connected'],
];
const terminal = (phase: string) => ['done', 'tested', 'failed', 'cancelled'].includes(phase);
const verificationTrouble = new Set([
  'totp_form_changed', 'verification_method_unknown', 'verification_input_failed',
  'verification_submit_failed', 'totp_timeout', 'totp_unconfirmed',
  'callback_not_received', 'verification_callback_failed',
]);
function journeyStep(phase: string): number {
  if (phase === 'done') return 3;
  if (['awaiting_totp', 'verifying_totp', 'saving_session'].includes(phase)) return 2;
  return 1;
}
export function KiteAssistedLogin({ accountId, autoStart = false, hideSelectorHeading = false, onSaved, onManualLogin, loginAllowed, loginAccessLoading, loginAccessError = false, onRetryLoginAccess }: { accountId?: string; autoStart?: boolean; hideSelectorHeading?: boolean; onSaved?: (accountId: string) => void; onManualLogin?: () => void; loginAllowed?:boolean; loginAccessLoading?:boolean; loginAccessError?:boolean; onRetryLoginAccess?:()=>void }) {
  const accounts = useKiteAccounts();
  const qc = useQueryClient();
  const [selected, setSelected] = useState(accountId ?? '');
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [preferenceBusy, setPreferenceBusy] = useState(false);
  const [preferenceError, setPreferenceError] = useState('');
  const [existingLogin, setExistingLogin] = useState<Attempt | null>(null);
  const [preview, setPreview] = useState<{ image: string; captured_at_ms: number } | null>(null);
  const [previewError, setPreviewError] = useState('');
  const [showPreview, setShowPreview] = useState(false);
  const verificationRef = useRef<HTMLFormElement | null>(null);
  const codeInputRef = useRef<HTMLInputElement | null>(null);
  const submittingCode = useRef(false);
  const autoStarted = useRef(false);
  const lastSavedAttempt = useRef<string | null>(null);
  const [previewClock, setPreviewClock] = useState(Date.now());
  const running = !!attempt && !terminal(attempt.phase);
  useEffect(()=>{if(accountId&&!attempt&&!busy)setSelected(accountId);},[accountId]);
  useEffect(() => {
    if (accountId || selected || attempt || busy) return;
    const preferred = accounts.data?.preferred_login_id;
    if (preferred && accounts.data?.accounts.some(a => a.id === preferred)) setSelected(preferred);
  }, [accountId, selected, attempt, busy, accounts.data]);
  useEffect(() => {
    if (!attempt || terminal(attempt.phase)) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await api.get<Attempt>(`${BASE}/${encodeURIComponent(attempt.id)}`);
        if (!active) return;
        setAttempt(next); setError('');
        if (!terminal(next.phase)) timer = setTimeout(poll, 1000);
      } catch (e) {
        if (active) { setError((e as Error).message); timer = setTimeout(poll, 3000); }
      }
    };
    timer = setTimeout(poll, 500);
    return () => { active = false; clearTimeout(timer); };
  }, [attempt?.id, attempt?.phase === 'done', attempt?.phase === 'failed', attempt?.phase === 'cancelled', attempt?.phase === 'tested']);
  // Completion may arrive in *any* response: the six-digit verify request,
  // the initial login request, or the background poll. An effect restricted to
  // nonterminal polling misses immediate 'done' replies and strands the
  // broker-status card in OFFLINE despite a durable session receipt.
  useEffect(() => {
    if (attempt?.phase !== 'done' || !attempt.account_id) return;
    if (lastSavedAttempt.current === attempt.id) return;
    lastSavedAttempt.current = attempt.id;
    void qc.invalidateQueries({ queryKey: ['kite-accounts'] });
    void qc.cancelQueries({ queryKey: ['kite-status'] }).then(() =>
      qc.invalidateQueries({ queryKey: ['kite-status'] }));
    void qc.invalidateQueries({ queryKey: ['kite-diagnostics-summary'] });
    onSaved?.(attempt.account_id);
  }, [attempt?.id, attempt?.phase, attempt?.account_id, qc, onSaved]);


  const previewActive = showPreview && !!attempt && ['submitting_password', 'awaiting_totp', 'verifying_totp'].includes(attempt.phase);
  useEffect(() => {
    setPreview(null); setPreviewError('');
    if (!attempt || !previewActive) return;
    let active = true;
    const clock = setInterval(() => setPreviewClock(Date.now()), 1000);
    let timer: ReturnType<typeof setTimeout>;
    const frame = async () => {
      try {
        const next = await api.get<{ image: string; captured_at_ms: number }>(`${BASE}/${encodeURIComponent(attempt.id)}/preview`);
        if (active) {
          if (!next?.image?.startsWith('data:image/png;base64,')) throw new Error('Invalid preview');
          setPreview(next); setPreviewError('');
        }
      } catch {
        if (active) { setPreview(null); setPreviewError('Preview temporarily unavailable. Login progress is still shown below.'); }
      } finally {
        if (active) timer = setTimeout(frame, 1000);
      }
    };
    void frame();
    return () => { active = false; clearTimeout(timer); clearInterval(clock); };
  }, [attempt?.id, previewActive]);
  // The Settings page can retain the prior scroll offset while the broker
  // transitions from password to app-code verification. Bring the actual
  // input into view once, without opening the phone keyboard automatically.
  useEffect(() => {
    if (attempt?.phase !== 'awaiting_totp') return;
    const timer = window.setTimeout(() => {
      verificationRef.current?.scrollIntoView?.({ block: 'center', behavior: 'auto' });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [attempt?.id, attempt?.phase]);

  const setPreferred = async () => {
    if (!selected || preferenceBusy || busy || running) return;
    setPreferenceBusy(true); setPreferenceError('');
    try {
      await api.put('/api/v1/kite/login-preference', {
        account_id: selected, expected_revision: accounts.data?.preferred_login_revision ?? 0,
      });
      await qc.invalidateQueries({ queryKey: ['kite-accounts'] });
      setNotice('Preferred sign-in updated. Your active trading account was not changed.');
    } catch (cause) {
      setPreferenceError((cause as Error).message || 'Unable to save the sign-in preference.');
    } finally { setPreferenceBusy(false); }
  };

  const start = async (testOnly = false) => {
    if (loginAllowed===false || loginAccessLoading) {
      setError('Your administrator must allow Kite login management before you can connect or update broker credentials.');
      return;
    }
    setBusy(true); setError(''); setNotice(''); setExistingLogin(null);
    setCode(''); setPreview(null); setPreviewError(''); setShowPreview(false);
    try {
      setAttempt(await api.post<Attempt>(BASE, { account_id: selected, ...(testOnly ? { test_only: true } : {}) }));
    } catch (cause) {
      const failure = cause as Error & { status?: number };
      if (failure.status === 409 && /broker login is already running/i.test(failure.message)) {
        try {
          const result = await api.get<{ attempt: Attempt | null }>(`${BASE}/active`);
          if (result.attempt && !terminal(result.attempt.phase)) {
            setExistingLogin(result.attempt);
            setError('A Kite login is already running. Resume it or cancel it below.');
          } else {
            setError('The earlier login has finished. Try again.');
          }
        } catch {
          // Older backends have no active-attempt endpoint. Do not guess an ID
          // or send an unscoped cancellation request.
          setError('A login is running in another tab. Return there to cancel it, or retry after it expires.');
        }
      } else {
        setError(failure.message);
      }
    } finally { setBusy(false); }
  };

  const resumeExistingLogin = () => {
    if (!existingLogin) return;
    setSelected(existingLogin.account_id);
    setAttempt(existingLogin);
    setExistingLogin(null);
    setError('');
    setNotice('Resumed your pending Kite login. Complete verification or cancel below.');
  };

  const cancelExistingLogin = async () => {
    if (!existingLogin || busy) return;
    const id = existingLogin.id;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api.delete(`${BASE}/${encodeURIComponent(id)}`);
      setExistingLogin(null);
      setCode('');
      // A successful DELETE can race with a login that already completed.
      // Verify the actual terminal phase before claiming cancellation.
      try {
        const result = await api.get<Attempt>(`${BASE}/${encodeURIComponent(id)}`);
        if (result.phase === 'cancelled') {
          setNotice('Previous login cancelled. You can start a fresh login.');
        } else if (result.phase === 'done') {
          setNotice('The login completed before cancellation. Check your Kite connection.');
          void qc.invalidateQueries({ queryKey: ['kite-status'] });
        } else {
          setError('Cancellation result is not confirmed. Check login status before trying again.');
        }
      } catch {
        setNotice('Cancellation requested, but its final status is unknown. Check the broker connection before retrying.');
      }
    } catch (cause) {
      const failure = cause as Error & { status?: number };
      if (failure.status === 404) {
        setExistingLogin(null);
        setError('That login has already finished or expired. Try again.');
      } else {
        setError('Could not cancel the existing login. Check the other tab and retry.');
      }
    } finally { setBusy(false); }
  };
  useEffect(() => {
    if (!autoStart || autoStarted.current || !selected || loginAllowed===false || loginAccessLoading ||
        !accounts.data?.accounts.some(a => a.id === selected)) return;
    autoStarted.current = true;
    void start();
  }, [autoStart, selected, accounts.data, loginAllowed, loginAccessLoading]);
  const submitCode = async (digits: string) => {
    if (digits.length !== 6 || !attempt || attempt.phase !== 'awaiting_totp' || submittingCode.current) return;
    submittingCode.current = true; setBusy(true); setError(''); setCode('');
    try { setAttempt(await api.post<Attempt>(`${BASE}/${encodeURIComponent(attempt.id)}/totp`, { code: digits })); }
    catch (failure) { setError((failure as Error).message); }
    finally { submittingCode.current = false; setBusy(false); }
  };
  const cancelCurrentLogin = async (continueOfficial: boolean) => {
    if (!attempt || terminal(attempt.phase) || busy) return;
    const attemptId=attempt.id;
    setBusy(true); setError(''); setNotice('');
    try {
      await api.delete(`${BASE}/${encodeURIComponent(attemptId)}`);
      // Telegram/device or manual sign-in must not be started while an
      // unknown assisted login could still complete in another browser.
      try {
        const final=await api.get<Attempt>(`${BASE}/${encodeURIComponent(attemptId)}`);
        setAttempt(previous=>previous?.id===attemptId?final:previous);
        if (final.phase==='cancelled') {
          setCode('');
          if (continueOfficial && onManualLogin) {
            setNotice('Assisted login cancelled. Continuing through the official Kite login.');
            onManualLogin();
          } else {
            setNotice('Broker login cancelled. No new login session was created by this attempt.');
          }
        } else if (final.phase==='done') {
          setCode('');
          setNotice('Kite login completed before cancellation. Broker connection status is being refreshed.');
          void qc.invalidateQueries({queryKey:['kite-accounts']});
          void qc.invalidateQueries({queryKey:['kite-status']});
        } else if (terminal(final.phase)) {
          setCode('');
          setNotice('The earlier login finished. Review its final status before another attempt.');
        } else {
          setError('The cancellation result is not confirmed. Review the broker connection before retrying.');
        }
      } catch {
        setError('Cancellation was requested, but its final status is unknown. Refresh broker status before retrying.');
      }
    } catch (e) {
      setError((e as Error).message || 'Cancellation request failed.');
    } finally { setBusy(false); }
  };
  const openOfficialLogin = () => {
    if (!onManualLogin || loginAllowed===false || loginAccessLoading || busy) return;
    if (running) {
      void cancelCurrentLogin(true);
    } else {
      onManualLogin();
    }
  };
  return <section aria-label="Assisted broker login" className={`assisted-login${hideSelectorHeading ? ' assisted-login--embedded' : ''}`}>
    {hideSelectorHeading && onManualLogin && <div className="kite-login-journey__official">
      <div><strong>Connect securely with Kite</strong><p>Broker-hosted sign-in is the recommended recovery path when the verification page changes.</p></div>
      <button type="button" className="account-primary" disabled={loginAllowed===false || loginAccessLoading} onClick={openOfficialLogin}>Open official Kite login</button>
    </div>}
    {!hideSelectorHeading && <>
      <div className="account-section-heading"><strong>Broker login</strong><span className="account-caption">Saved credentials</span></div>
      {onManualLogin && <div className="kite-login-journey__official">
        <div><strong>Connect securely with Kite</strong><p>Use Kite’s official sign-in if saved-login verification fails or the broker challenge changes.</p></div>
        <button type="button" className="account-primary" disabled={loginAllowed===false || loginAccessLoading} onClick={openOfficialLogin}>Open official Kite login</button>
      </div>}
      <label>Broker account<select aria-label="Broker account" disabled={running || busy} value={selected} onChange={e => { setSelected(e.target.value); setAttempt(null); setExistingLogin(null); setError(''); setNotice(''); }}>
        <option value="">Choose a saved broker account</option>
        {accounts.data?.accounts.map(a => <option key={a.id} value={a.id}>{a.label || 'Kite'}{a.kite_user_id ? ` · ${a.kite_user_id}` : ''}{accounts.data?.preferred_login_id===a.id?' · Preferred sign-in':''}</option>)}
      </select></label>
      {selected && accounts.data?.accounts.some(a => a.id === selected) && !accountId && <div className="kite-login-journey__preference">
        <div><strong>{accounts.data.preferred_login_id === selected ? 'Preferred sign-in' : 'Make this your preferred sign-in?'}</strong><span>Changes only the login picker, never the active trading account.</span></div>
        {accounts.data.preferred_login_id !== selected && <button type="button" disabled={preferenceBusy || busy || running} onClick={() => void setPreferred()}>{preferenceBusy ? 'Saving…' : 'Make preferred'}</button>}
      </div>}
      {preferenceError && <p role="alert">{preferenceError}</p>}
      {accounts.error && <p role="alert">{accounts.error.message}</p>}
    </>}

    {existingLogin && !running && <div className="kite-existing-login" role="group" aria-label="Existing Kite login">
      <strong>Existing Kite login</strong>
      <p>The previous verification is still pending. You can continue it or cancel this browser login without affecting orders.</p>
      <div className="kite-existing-login__actions">
        <button type="button" className="account-primary" disabled={busy} onClick={resumeExistingLogin}>Resume existing login</button>
        <button type="button" className="account-secondary" disabled={busy} onClick={() => void cancelExistingLogin()}>
          {busy ? 'Cancelling…' : 'Cancel existing login'}
        </button>
      </div>
    </div>}
    {(loginAllowed===false || loginAccessLoading) && <div className="kite-login-journey__access" role="status">
      <strong>{loginAccessLoading?'Checking Kite login permission…':loginAccessError?'Kite login permission could not be verified':'Kite login needs administrator approval'}</strong>
      <p>{loginAccessLoading?'Sterling is checking this user’s approved login permission.':loginAccessError?
        'Sterling could not read the current access grant. Sign-in is blocked until permissions are verified; no broker session or credentials were changed.':
        'You can view your saved broker information, but only an administrator can allow Kite login management. No broker credentials have been changed.'}</p>
      {loginAccessError && onRetryLoginAccess && <button type="button" className="account-secondary" onClick={onRetryLoginAccess}>Retry permission check</button>}
    </div>}
    {!running && !existingLogin && attempt?.phase !== 'done' && <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      <button type="button" className="account-primary" aria-label="Login with saved credentials" disabled={!selected || busy || loginAccessLoading || loginAllowed===false} onClick={() => start()}>{busy ? 'Starting…' : 'Log in'}</button>
      <button type="button" className="account-secondary" aria-label="Test saved credentials" disabled={!selected || busy || loginAccessLoading || loginAllowed===false} onClick={() => start(true)}>Test credentials</button>
    </div>}
    {attempt && <nav className="kite-login-journey" aria-label="Kite login journey">
      {['Open Kite', 'Verify identity', 'Connected'].map((label, index) => {
        const step = index + 1;
        const current = journeyStep(attempt.phase);
        const complete = attempt.phase === 'done' || current > step;
        return <span className={`kite-login-journey__step${complete ? ' is-complete' : ''}${current === step ? ' is-current' : ''}`} key={label} aria-current={current === step && !terminal(attempt.phase) ? 'step' : undefined}>
          <span className="kite-login-journey__index" aria-hidden="true">{complete ? '✓' : step}</span>{label}
        </span>;
      })}
    </nav>}
    {attempt && ['opening', 'submitting_password'].includes(attempt.phase) && <section className="kite-login-journey__waiting" role="status" aria-label="Kite verification progress">
      <strong>{attempt.credential_status === 'accepted' ? 'Kite accepted your saved login' : 'Opening the broker verification page'}</strong>
      <p>{attempt.credential_status === 'accepted'
        ? 'Waiting for Kite to display your verification method. Your code field will appear here when the broker is ready.'
        : 'Verification is controlled by Kite. You will be able to enter your code as soon as Kite presents its challenge.'}</p>
      {onManualLogin && <button type="button" className="kite-login-journey__alternate" onClick={openOfficialLogin}>Use Kite’s official login instead</button>}
    </section>}
    {attempt?.phase === 'failed' && verificationTrouble.has(attempt.error_code || '') && <section className="kite-login-journey__recovery" role="region" aria-label="Kite verification recovery">
      <strong>The verification step did not finish</strong>
      <p>The broker’s verification challenge may have changed or timed out. Your saved password is not proven incorrect. Use the broker-hosted login instead of repeating the same failed code.</p>
      {onManualLogin ? <button type="button" className="account-primary" onClick={openOfficialLogin}>Continue on Kite</button>
        : <p>Open this account’s Manual login option to continue directly with Kite.</p>}
    </section>}
    {attempt && <div className="assisted-progress" data-phase={attempt.phase} aria-label="Broker login progress">
      <div style={{ padding: '10px 12px', background: 'var(--k-surface-2)' }}>
        <strong>Kite login · {attempt.username}</strong>
        {!terminal(attempt.phase) && <button type="button" aria-expanded={showPreview} onClick={() => setShowPreview(previous => !previous)} style={{ marginTop: 6, cursor: 'pointer' }}>{showPreview ? 'Hide live browser view' : 'Show live browser view'}</button>}
        {showPreview && <div style={{ fontSize: 11, marginTop: 4 }}>Kite page · read only · sensitive fields hidden</div>}
      </div>
      {previewActive && <div style={{ padding: 8, background: 'var(--k-surface-2)', color: 'var(--k-text)' }}>
        {preview ? <>
          <img src={preview.image} alt="Live Kite login page with credential fields hidden" style={{ display: 'block', width: '100%', maxHeight: 380, objectFit: 'contain', background: '#fff', borderRadius: 6 }} />
          <p style={{ color: 'var(--k-dim)', fontSize: 10, margin: '6px 0 0' }}><span className={previewClock - preview.captured_at_ms > 5000 ? 'preview-paused' : 'preview-heartbeat'}>{previewClock - preview.captured_at_ms > 5000 ? 'Update delayed' : 'Refreshing every second'}</span> · {new Date(preview.captured_at_ms).toLocaleTimeString()} · Password and OTP fields hidden</p>
        </> : <p style={{ color: 'var(--k-dim)', fontSize: 11, margin: 8 }}>{previewError || 'Connecting to the Kite page preview…'}</p>}
      </div>}
      <details className="account-recovery"><summary>Activity</summary>
      <ol aria-label="Login steps" style={{ padding: '8px 12px', margin: 0, listStyle: 'none', display: 'grid', gap: 7 }}>
        {steps.map(([phase, label], index) => {
          const failedPhase = ({ browser_start: 'opening', opening_page: 'opening', filling_credentials: 'submitting_password', waiting_totp: 'awaiting_totp', verification_input: 'verifying_totp', verification_submit: 'verifying_totp', verification_callback: 'verifying_totp' } as Record<string, string>)[attempt.stage || ''] || attempt.stage;
          const current = attempt.phase === 'tested' ? 2 : steps.findIndex(([name]) => name === (attempt.phase === 'failed' ? failedPhase : attempt.phase));
          const complete = current > index || attempt.phase === 'done';
          const active = attempt.phase === phase && !terminal(attempt.phase);
          return <li key={phase} aria-current={active ? 'step' : undefined} style={{ fontSize: 11, opacity: complete || active ? 1 : .55, display: 'flex', gap: 8 }}>
            <span aria-hidden="true">{complete ? '✓' : attempt.phase === 'failed' && current === index ? '!' : active ? '●' : '○'}</span>
            <span>{attempt.verification_method === 'Kite Mobile App Code' ? label.replace('TOTP', 'Mobile App Code') : label}{active ? '…' : ''}</span>
          </li>;
        })}
      </ol>
      </details>

      <p role="status" className={running && attempt.phase !== 'awaiting_totp' ? 'assisted-status-busy' : ''} style={{ padding: '0 12px 10px', margin: 0 }}>{attempt.message}</p>
      {attempt.phase === 'awaiting_totp' && <button type="button" className="kite-login-journey__enter-code" onClick={() => {
        codeInputRef.current?.scrollIntoView?.({ block: 'center', behavior: 'auto' });
        codeInputRef.current?.focus();
      }}>Enter six-digit verification code</button>}
    </div>}

    {/* Keep the required code entry after progress, so mobile Settings scroll
        restoration cannot strand it above the status the user is reading. */}
    {attempt?.phase === 'awaiting_totp' && <form ref={verificationRef} className="kite-verification-form kite-login-journey__verification" aria-label="Enter Kite verification code" onSubmit={async e => {
      e.preventDefault(); void submitCode(code);
    }}>
      <strong>{attempt.verification_method === 'Kite Mobile App Code' ? 'Enter your Kite Mobile App Code' : 'Enter your TOTP'}</strong>
      <p style={{ margin: 0, fontSize: 12 }}>{attempt.verification_method === 'Kite Mobile App Code' ? 'Use the six-digit code shown in your Kite mobile app.' : 'Use the current six-digit code from your authenticator app.'}</p>
      <label>{attempt.verification_method || 'TOTP'}<input ref={codeInputRef} autoFocus={typeof navigator === 'undefined' || !/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)} aria-label={attempt.verification_method === 'Kite Mobile App Code' ? 'Kite Mobile App Code' : 'Kite TOTP'} type="password" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} disabled={busy} onChange={e => { const digits = e.target.value.replace(/\D/g, '').slice(0, 6); setCode(digits); if (digits.length === 6) void submitCode(digits); }} /></label>
      <span className="account-caption">Six digits are submitted once. Do not share the code through messages or support chats.</span>
      <KiteMobileAppCodeHandoff />
      <button type="submit" disabled={busy || code.length !== 6}>Verify {attempt.verification_method === 'Kite Mobile App Code' ? 'App Code' : 'TOTP'}</button>
      {onManualLogin && <button className="kite-login-journey__alternate" type="button" onClick={openOfficialLogin}>Trouble getting a code? Open Kite’s official login</button>}
    </form>}
    {attempt?.phase === 'failed'
      && attempt.error_code === 'credentials_rejected'
      && attempt.account_id === selected
      && !existingLogin
      && <KiteRejectedCredentialsEditor
        key={attempt.id}
        accountId={attempt.account_id}
        initialUserId={attempt.username}
        onSaved={() => {
          setAttempt(null);
          setCode('');
          setError('');
          setNotice('Kite login details saved. Select Log in to try again.');
          void qc.invalidateQueries({ queryKey: ['kite-login-credentials', selected] });
        }}
      />}
    {running && <button type="button" disabled={busy} onClick={() => void cancelCurrentLogin(false)}>Cancel broker login</button>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
