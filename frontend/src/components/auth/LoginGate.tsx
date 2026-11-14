import {applyAppearance,useAppearance,useInterfaceGuidelines} from '../../appearance/store';
import {useTheme} from '../../store/useStore';
import * as QRCode from 'qrcode';
import {consumeEarlyStartup} from '../../utils/earlyStartup';
import {useStartupPending} from '../StartupCurtain';
import {preloadDestination,prepareVerifiedStartup,clearStartupPreparation} from '../../utils/startupPreparation';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import { SessionRestoreCard } from './SessionRestoreCard';
import { FormEvent, ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { clearAuthTokens, clearBrowserNavigationSession, loginSterling, loginWithTelegram, telegramInitData, beginSterlingEnrollment, confirmSterlingEnrollment, verifySterlingTotp, type SterlingChallenge, type SterlingEnrollment } from '../../utils/auth';
import '../../styles/workspace.css';
import { syncBrowserChrome } from '../../utils/browserChrome';
import { AUTH_EXPIRED_EVENT } from '../../utils/liveSync';
import { verificationAppLauncher } from '../../utils/authenticatorLaunch';

type Phase = 'checking' | 'login' | 'mfa' | 'backup' | 'ready';

/** Once authentication ends, the visible browser path must also be /login. */
function moveToLoginRoute() {
  if (window.location.pathname === '/login') return;
  const current = window.location.pathname + window.location.search;
  const url = new URL('/login', window.location.origin);
  url.searchParams.set('next', current);
  if (new URLSearchParams(window.location.search).get('sterling_login') === '1') {
    url.searchParams.set('sterling_login', '1');
  }
  window.history.replaceState(window.history.state, '', url.href);
}

/** Never use an arbitrary next URL as a redirect or bypass workspace grants. */
function restoreLoginDestination() {
  const url = new URL(window.location.href);
  const requested = url.searchParams.get('next');
  const known = new Set(['/', '/kite', '/radio', '/tv', '/administration', '/github', '/hub']);
  let destination = '/';
  if (requested?.startsWith('/') && !requested.startsWith('//')) {
    const parsed = new URL(requested, url.origin);
    if (parsed.origin === url.origin && known.has(parsed.pathname)) {
      destination = parsed.pathname + parsed.search;
    }
  }
  url.searchParams.delete('sterling_login');
  url.searchParams.delete('next');
  if (url.pathname === '/login') {
    window.history.replaceState(window.history.state, '', destination);
  } else {
    window.history.replaceState(window.history.state, '', url.href);
  }
}

export function LoginGate({ children }: { children: ReactNode }) {
  const enhanced=useInterfaceGuidelines();
  const explicitSignIn = useRef(new URLSearchParams(window.location.search).get('sterling_login') === '1');
  const [phase, setPhase] = useState<Phase>(() => explicitSignIn.current ? 'login' : 'checking');
  // The saved theme used to be applied only by WorkspaceRouter, which mounts after this gate lets the
  // user in, so the sign-in, authenticator and backup-code screens always showed the default Light or
  // Dark whatever theme was chosen. The choice is stored locally and needs no session, so apply it here
  // for every phase except 'ready', where WorkspaceRouter takes over with the real workspace.
  const appearance=useAppearance(state=>state.settings);
  const baseTheme=useTheme();
  useLayoutEffect(()=>{
    if(phase==='ready')return;
    applyAppearance(appearance,baseTheme,'login');
  },[phase,appearance,baseTheme]);
  const [connectionAttempt,setConnectionAttempt]=useState(0);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [error, setError] = useState('');
  const [challenge, setChallenge] = useState('');
  const [enrollment, setEnrollment] = useState<SterlingEnrollment | null>(null);
  const [enrollmentQr, setEnrollmentQr] = useState('');
  const [setupRequired, setSetupRequired] = useState(false);
  const [mfaCode, setMfaCode] = useState('');
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [copyStatus, setCopyStatus] = useState('');
  const [showHelp, setShowHelp] = useState(false);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [usernameInvalid, setUsernameInvalid] = useState(false);
  const usernameInput = useRef<HTMLInputElement>(null);
  const verificationInput = useRef<HTMLInputElement>(null);
  const [submitting, setSubmitting] = useState(false);
  const qc = useQueryClient();
  useStartupPending(phase==='checking'&&!error);
  const telegramTried = useRef(false);
  const manualMode = useRef(false);
  const challengeEpoch = useRef(0);
  const verificationAbort = useRef<AbortController | null>(null);
  const verificationInFlight = useRef(false);
  const lastAutoAttempt = useRef('');
  const phaseRef = useRef<Phase>(phase);
  phaseRef.current = phase;

  // The session ended mid-use (refresh token rejected or revoked). Every poll
  // would keep failing with 401 while the screen kept painting its last data as
  // if it were live, so leave the dashboard and drop what it was showing.
  useEffect(() => {
    const onExpired = () => {
      if (phaseRef.current !== 'ready') return;
      challengeEpoch.current += 1;
      verificationAbort.current?.abort();
      clearAuthTokens();
      void clearBrowserNavigationSession();
      clearStartupPreparation();
      moveToLoginRoute();
      qc.clear();
      setPassword('');
      setError('Your session expired. Sign in again to resume live data.');
      setChallenge(''); setMfaCode(''); setEnrollment(null); setRecoveryCodes([]);
      setPhase('login');
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
  }, [qc]);

  useEffect(() => {
    if (explicitSignIn.current) return;
    let alive = true;
    let retry: ReturnType<typeof setTimeout> | undefined;
    preloadDestination();
    const check = () => consumeEarlyStartup<SessionPolicy>('session').then(early=>early||api.get<SessionPolicy>('/api/v1/auth/me'))
      .then(session => { if (alive && !manualMode.current) { prepareVerifiedStartup(qc,session); restoreLoginDestination(); setError(''); setPhase('ready'); } })
      .catch((err: Error & { status?: number }) => {
        if (!alive || manualMode.current) return;
        if (err.status === 401) {
          clearAuthTokens();
          // The backend has already rejected this bearer; a stale navigation
          // cookie cannot admit private content. An asynchronous cookie-clear
          // here could race a new MFA completion and erase its fresh cookie.
          moveToLoginRoute();
          // Opened from the Telegram bot: sign in with Telegram once before asking for a password.
          const initData = telegramInitData();
          if (initData && !telegramTried.current) {
            telegramTried.current = true;
            void loginWithTelegram(initData).then(result => {
              if (!alive || manualMode.current) return;
              if (result.ok) void acceptChallenge(result.challenge);
              else { setError(result.message); setPhase('login'); }
            });
            return;
          }
          setError(''); setPhase('login');
        }
        else { setError('Sterling is reconnecting. Your saved settings and session are retained.'); retry=setTimeout(check,3000); }
      });
    void check();
    return () => { alive = false; clearTimeout(retry); };
  }, [connectionAttempt]);

  async function acceptChallenge(value: SterlingChallenge) {
    const epoch = ++challengeEpoch.current;
    lastAutoAttempt.current = '';
    setChallenge(value.challenge_token);
    setSetupRequired(value.setup_required);
    setMfaCode(''); setRecoveryMode(false); setShowHelp(false); setCopyStatus('');
    setEnrollment(null);setEnrollmentQr('');
    setError('');
    setPhase('mfa');
    if (value.setup_required) {
      try {
        const setup = await beginSterlingEnrollment(value.challenge_token);
        if (epoch !== challengeEpoch.current) return;
        const qr = await QRCode.toDataURL(setup.otpauth_uri, {width: 192, margin: 2, errorCorrectionLevel: 'M'});
        if (epoch !== challengeEpoch.current) return;
        setEnrollment(setup);
        setEnrollmentQr(qr);
      }
      catch (err) { if (epoch === challengeEpoch.current) setError(err instanceof Error ? err.message : 'Unable to start enrollment'); }
    }
  }

  function startOver() {
    // A late session check, Telegram callback or QR creation must not reopen MFA.
    manualMode.current = true;
    explicitSignIn.current = true;
    telegramTried.current = true;
    challengeEpoch.current += 1;
    verificationInFlight.current = false;
    lastAutoAttempt.current = '';
    verificationAbort.current?.abort();
    verificationAbort.current = null;
    clearAuthTokens();
    void clearBrowserNavigationSession();
    clearStartupPreparation();
    const url = new URL(window.location.href);
    url.pathname = '/login';
    url.searchParams.delete('next');
    url.searchParams.set('sterling_login', '1');
    window.history.replaceState(window.history.state, '', url.href);
    setUsername(''); setPassword(''); setPasswordVisible(false);
    setChallenge(''); setEnrollment(null); setEnrollmentQr('');
    setMfaCode(''); setRecoveryMode(false); setCopyStatus(''); setShowHelp(false);
    setRecoveryCodes([]); setSetupRequired(false);
    setUsernameInvalid(false); setError(''); setSubmitting(false);
    setPhase('login');
  }

  async function copySetupKey() {
    if (!enrollment) return;
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(enrollment.secret);
      setCopyStatus('Setup key copied. Keep it private.');
    } catch {
      setCopyStatus('Copy unavailable. Select the setup key above to copy it manually.');
    }
  }

  async function finishSignIn() {
    const epoch = challengeEpoch.current;
    const session = await api.get<SessionPolicy>('/api/v1/auth/me');
    if (epoch !== challengeEpoch.current) return;
    qc.clear();
    prepareVerifiedStartup(qc, session);
    explicitSignIn.current = false;
    restoreLoginDestination();
    setPassword(''); setMfaCode(''); setChallenge(''); setEnrollment(null);setEnrollmentQr('');
    setPhase('ready');
  }

  async function pasteVerificationCode() {
    // Read the clipboard only in response to an explicit paste-button tap.
    // A valid six-digit input is verified by the same debounced auto-submit
    // handler as typed input; never log or persist clipboard credentials.
    setError('');
    if (!navigator.clipboard?.readText) {
      setError('Clipboard access is unavailable. Long-press the code field and choose Paste.');
      verificationInput.current?.focus();
      return;
    }
    try {
      const code = (await navigator.clipboard.readText()).replace(/\s/g, '');
      const expectedRecovery = !setupRequired && recoveryMode;
      if (expectedRecovery ? !/^[0-9a-f]{24}$/i.test(code) : !/^[0-9]{6}$/.test(code)) {
        setError(expectedRecovery ? 'Clipboard must contain a 24-character recovery code.' : 'Clipboard must contain a six-digit authenticator code.');
        verificationInput.current?.focus();
        return;
      }
      setMfaCode(code);
      verificationInput.current?.focus();
    } catch {
      setError('Clipboard permission was denied. Long-press the code field and choose Paste.');
      verificationInput.current?.focus();
    }
  }

  async function copyRecoveryCodes() {
    try {
      if(!navigator.clipboard?.writeText)throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(recoveryCodes.join('\n'));
      setCopyStatus('Recovery codes copied. Store them somewhere private.');
    } catch {
      setCopyStatus('Copy unavailable. Select the recovery codes below and copy them manually.');
    }
  }
  async function continueAfterRecovery() {
    if(submitting)return;
    setSubmitting(true);setError('');
    try {await finishSignIn();setRecoveryCodes([]);setCopyStatus('');}
    catch(err){setError(err instanceof Error?err.message:'Unable to finish sign-in. Your recovery codes are retained.');}
    finally {setSubmitting(false);}
  }

  async function verifyEnteredCode(code: string) {
    // The synchronous ref protects against a tap arriving in the same frame
    // as an automatic submit, before React updates `submitting`.
    if (verificationInFlight.current || !challenge ||
        (recoveryMode && !setupRequired ? !/^[a-f0-9]{24}$/i.test(code) : !/^[0-9]{6}$/.test(code)) ||
        (setupRequired && !enrollment)) return;
    verificationInFlight.current = true;
    if (/^[0-9]{6}$/.test(code))
      lastAutoAttempt.current = `${challenge}:${setupRequired ? 'enroll' : 'verify'}:${code}`;
    const epoch = challengeEpoch.current;
    const controller = new AbortController();
    verificationAbort.current = controller;
    setSubmitting(true); setError('');
    try {
      if (setupRequired) {
        const result = await confirmSterlingEnrollment(challenge, code, controller.signal);
        if (controller.signal.aborted || epoch !== challengeEpoch.current) return;
        setRecoveryCodes(result.recovery_codes);setCopyStatus('');
        setChallenge(''); setMfaCode(''); setEnrollment(null);
        setPhase('backup');
      } else {
        await verifySterlingTotp(challenge, code, controller.signal);
        if (controller.signal.aborted || epoch !== challengeEpoch.current) return;
        await finishSignIn();
      }
    } catch (err) {
      if (!controller.signal.aborted && epoch === challengeEpoch.current)
        setError(err instanceof Error ? err.message : 'Authenticator verification failed');
    } finally {
      if (verificationAbort.current === controller) {
        verificationInFlight.current = false;
        verificationAbort.current = null;
      }
      if (epoch === challengeEpoch.current) setSubmitting(false);
    }
  }

  function submitTotp(event: FormEvent) {
    event.preventDefault();
    void verifyEnteredCode(mfaCode.trim());
  }

  useEffect(() => {
    // The user need not tap Verify after six digits are typed, auto-filled,
    // or pasted. Never auto-submit recovery codes (24 digits) and never
    // retry the same rejected six-digit code in an effect loop.
    if (phase !== 'mfa' || recoveryMode || !challenge ||
        (setupRequired && !enrollment)) return;
    const code = mfaCode.trim();
    if (!/^[0-9]{6}$/.test(code)) {
      lastAutoAttempt.current = '';
      return;
    }
    const attempt = `${challenge}:${setupRequired ? 'enroll' : 'verify'}:${code}`;
    if (submitting || verificationInFlight.current || lastAutoAttempt.current === attempt) return;
    const handle = window.setTimeout(() => {
      if (verificationInFlight.current || lastAutoAttempt.current === attempt) return;
      lastAutoAttempt.current = attempt;
      void verifyEnteredCode(code);
    }, 280);
    return () => window.clearTimeout(handle);
  }, [phase, challenge, mfaCode, setupRequired, recoveryMode, enrollment, submitting]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    // Native required handles empty strings; whitespace-only usernames require
    // trimming and a field-focused recovery path before network submission.
    if (!username.trim()) {
      setError('Enter your username to sign in.');
      setUsernameInvalid(true);
      usernameInput.current?.focus();
      return;
    }
    setUsernameInvalid(false);
    setSubmitting(true);
    setError('');
    try {
      const result = await loginSterling(username.trim(), password);
      await acceptChallenge(result);
    } catch (err) {
      setError(err instanceof Error ? (enhanced ? `${err.message}. Check your credentials and try again.` : err.message) : 'Login failed');
      if(enhanced) usernameInput.current?.focus();
    } finally {
      setSubmitting(false);
    }
  }

  useEffect(() => {
    if (phase !== 'login') return;
    document.title = enhanced ? 'Sign in | Sterling' : 'Sterling';
    if(!enhanced)return;
    const frame = requestAnimationFrame(syncBrowserChrome);
    return () => cancelAnimationFrame(frame);
  }, [phase, enhanced]);

  // Do not mount the workspace until the operator session is verified.
  // An inert wrapper disables interaction but does not stop subscriptions,
  // WebSockets, expensive charts or competing API calls during backend recovery.
  // After a successful sign-in ordinary temporary disconnections do not tear
  // down the authenticated workspace.
  if (phase === 'checking') return <SessionRestoreCard stage="session" message={error || 'Verifying Sterling session…'}>
    {error && <button type="button" className="sterling-retry-button" onClick={() => setConnectionAttempt(a => a + 1)}>Retry connection</button>}
  </SessionRestoreCard>;
  if (phase === 'ready') return <>{children}</>;

  if (phase === 'mfa') return <main id="sterling-main" className="sterling-signin"><section className="signin-intro"><div className="signin-brand">STERLING</div></section>
    <form className="signin-card" onSubmit={submitTotp} aria-label="Sterling authenticator verification">
      <h1>{setupRequired ? 'Set up your authenticator' : 'Verify your authenticator'}</h1>
      <div className="signin-progress" aria-label="Sign-in progress"><span className="is-complete">1. Password</span><span className="is-current">2. {setupRequired ? 'Setup' : 'Verification'}</span></div>
      {setupRequired ? <>
        <p>Use an authenticator app to add Sterling as a time-based account. Scan the QR code, or enter the private key manually.</p>
        {enrollment ? <>
          {enrollmentQr && <div className="signin-qr-panel"><img src={enrollmentQr} width={192} height={192} alt="Private authenticator setup QR code" /><span>Scan with your authenticator app</span></div>}
          <label htmlFor="sterling-mfa-secret">Your private setup key</label>
          <input id="sterling-mfa-secret" readOnly value={enrollment.secret} autoComplete="off" aria-label="Authenticator setup secret" onFocus={event => event.currentTarget.select()} />
          <div className="signin-actions">
            <button className="signin-key-copy" type="button" onClick={() => void copySetupKey()} aria-label="Copy setup key">Copy setup key</button>
            <a className="signin-open-app" role="button" href={enrollment.otpauth_uri} aria-label="Open authenticator app">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M14 3h7v7M21 3l-10 10"/><path d="M19 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h6"/></svg>
              Open authenticator app
            </a>
          </div>
          {copyStatus && <p className="signin-copy-status" role="status">{copyStatus}</p>}
          <p className="signin-helper">If your phone does not support opening the app directly, scan the QR code or copy the setup key.</p>
        </> : <p className="signin-wait" role="status">Preparing your authenticator setup…</p>}
      </> : <>
        <p>{recoveryMode ? 'Enter one unused recovery code saved when you enrolled.' : 'Enter the six-digit code from your previously enrolled authenticator app.'}</p>
        <div className="signin-method-toggle" role="group" aria-label="Verification method">
          <button type="button" aria-pressed={!recoveryMode} className={!recoveryMode ? 'is-selected' : ''} onClick={() => {setRecoveryMode(false);setMfaCode('');setError('');}}>Authenticator code</button>
          <button type="button" aria-pressed={recoveryMode} className={recoveryMode ? 'is-selected' : ''} onClick={() => {setRecoveryMode(true);setMfaCode('');setError('');}}>Recovery code</button>
        </div>
      </>}
      {!setupRequired && !recoveryMode && (() => {
        const launcher = verificationAppLauncher(navigator.userAgent, navigator.maxTouchPoints);
        return launcher && <div className="signin-mobile-app-launch">
          <a className="signin-open-app" role="button" href={launcher.href} aria-label={launcher.title}>
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M14 3h7v7M21 3l-10 10"/><path d="M19 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h6"/></svg>
            {launcher.title}
          </a>
          <p className="signin-helper">Return here to paste your code, or use your phone's code autofill. App opening depends on your device and installed authenticator.</p>
        </div>;
      })()}
      <label htmlFor="sterling-mfa-code">{setupRequired || !recoveryMode ? '6-digit authenticator code' : '24-character recovery code'}</label>
      <div className="signin-code-entry">
        <input ref={verificationInput} id="sterling-mfa-code" type="text" inputMode={setupRequired || !recoveryMode ? 'numeric' : 'text'} autoComplete={setupRequired || !recoveryMode ? 'one-time-code' : 'off'} autoCapitalize="off" spellCheck={false} autoFocus={!setupRequired} required minLength={setupRequired || !recoveryMode ? 6 : 24} maxLength={setupRequired || !recoveryMode ? 6 : 24} pattern={setupRequired || !recoveryMode ? '[0-9]{6}' : '[0-9a-fA-F]{24}'} placeholder={setupRequired || !recoveryMode ? '000000' : 'Enter recovery code'} value={mfaCode} onChange={e => setMfaCode(e.target.value.replace(/\s/g, ''))} />
        <button className="signin-code-paste" type="button" aria-label="Paste verification code" title="Paste from clipboard" onClick={() => void pasteVerificationCode()}>
          <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" focusable="false" aria-hidden="true">
            <rect x="5" y="5" width="14" height="17" rx="2" />
            <rect x="9" y="2" width="6" height="5" rx="1" />
            <path d="M9 12h6M9 16h6" />
          </svg>
        </button>
      </div>
      {!recoveryMode && <p className="signin-auto-verify-hint" aria-live="polite">{submitting ? 'Checking your code…' : 'Verification starts automatically after six digits.'}</p>}
      {!setupRequired && <div className="signin-help"><button type="button" onClick={() => setShowHelp(value => !value)} aria-expanded={showHelp}>{showHelp ? 'Hide recovery help' : 'Lost your authenticator?'}</button>{showHelp && <p role="note">Use a saved recovery code or ask a verified Sterling administrator to reset enrollment. A Kite or Telegram code is not a Sterling authenticator code.</p>}</div>}
      {error && <p role="alert" className="signin-error">{error}</p>}
      <button className="signin-submit" type="submit" disabled={submitting || (setupRequired && !enrollment)}>{submitting ? 'Verifying…' : setupRequired ? 'Activate authenticator' : 'Verify and sign in'}</button>
      <button type="button" className="signin-start-over" onClick={startOver} aria-label="Start over with username and password">Start over · change account</button>
    </form></main>;

  if (phase === 'backup') return <main id="sterling-main" className="sterling-signin"><section className="signin-intro"><div className="signin-brand">STERLING</div></section>
    <section className="signin-card" aria-label="Recovery codes"><h1>Save your recovery codes</h1>
      <p>Store these eight one-time codes offline in a secure location. They will not be shown again. An administrator can reset your authenticator if they are lost.</p>
      <pre tabIndex={0} aria-label="One-time recovery codes" style={{userSelect:'all',whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{recoveryCodes.join('\n')}</pre>
      <button className="bac-btn" type="button" onClick={() => void copyRecoveryCodes()}>Copy recovery codes</button>
      {copyStatus && <p role="status" aria-live="polite">{copyStatus}</p>}
      <button className="signin-submit" type="button" disabled={submitting} onClick={() => void continueAfterRecovery()}>{submitting?'Finishing sign-in…':'I saved my recovery codes — Continue'}</button>
      {error && <p role="alert" className="signin-error">{error}</p>}
    </section></main>;

  return <main id="sterling-main" className="sterling-signin">
    <section className="signin-intro"><div className="signin-brand">STERLING</div></section>
    <form onSubmit={submit} className="signin-card" aria-busy={enhanced ? submitting : undefined} aria-describedby={enhanced && error ? 'sterling-signin-error' : undefined} aria-label="Sterling login">
      <h1>Sign in</h1>
      <label htmlFor="sterling-username">Username</label>
      <input ref={usernameInput} aria-invalid={enhanced && usernameInvalid || undefined} aria-describedby={enhanced && error ? 'sterling-signin-error' : undefined} id="sterling-username" name={enhanced ? "username" : undefined} required autoFocus={!enhanced} autoComplete="username" spellCheck={enhanced ? false : undefined} maxLength={64} value={username} onChange={e => { setUsername(e.target.value); setUsernameInvalid(false); }} />
      <label htmlFor="sterling-password">Password</label>
      <div className="signin-password"><input id="sterling-password" name={enhanced ? "password" : undefined} required type={passwordVisible ? 'text' : 'password'} autoComplete="current-password" spellCheck={enhanced ? false : undefined} value={password} onChange={e => setPassword(e.target.value)} />
        <button type="button" aria-label={passwordVisible ? 'Hide password' : 'Show password'} onClick={() => setPasswordVisible(value => !value)}>{passwordVisible ? 'Hide' : 'Show'}</button></div>
      {error && <p id="sterling-signin-error" role="alert" className="signin-error">{error}</p>}
      <button disabled={submitting || (!enhanced && (!username.trim() || !password))} type="submit" className="signin-submit">{submitting ? 'Signing in…' : 'Sign in'}</button>
    </form>
  </main>;
}
