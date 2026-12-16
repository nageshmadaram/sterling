import {BRAND_NAME} from '../../config/brand';
import {applyAppearance,useAppearance,useInterfaceGuidelines} from '../../appearance/store';
import {useTheme} from '../../store/useStore';
import {consumeEarlyStartup} from '../../utils/earlyStartup';
import {useStartupPending} from '../StartupCurtain';
import {preloadDestination,prepareVerifiedStartup,clearStartupPreparation} from '../../utils/startupPreparation';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import { SessionRestoreCard } from './SessionRestoreCard';
import { FormEvent, ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { clearAuthTokens, clearBrowserNavigationSession, ensureFreshNavigationSession, loginSterling, loginWithTelegram, telegramInitData, beginSterlingEnrollment, confirmSterlingEnrollment, verifySterlingTotp, type SterlingChallenge, type SterlingEnrollment } from '../../utils/auth';
import {enterFreshLoginWorkspaceChooser} from '../../utils/authNavigation';
import '../../styles/workspace.css';
import { syncBrowserChrome } from '../../utils/browserChrome';
import { AUTH_EXPIRED_EVENT } from '../../utils/liveSync';
import {readPendingMfa,savePendingMfa,clearPendingMfa,isInvalidMfaChallenge} from '../../utils/pendingMfa';
import { verificationAppLauncher } from '../../utils/authenticatorLaunch';
import {SterlingPublicFrame} from './SterlingPublicFrame';
import {LOGIN_PRESENTATION_KEY,readLoginPresentation,saveLoginPresentation,type LoginPresentation} from './loginPresentation';


function AuthIcon({name}: {name: 'app' | 'key' | 'help' | 'back' | 'copy' | 'eye'}) {
  const paths = {
    'app': <> <rect x="6" y="2" width="12" height="20" rx="3"/><path d="M10 6h4M10 18h4"/><circle cx="12" cy="12" r="2"/> </>,
    'key': <> <circle cx="8" cy="9" r="4"/><path d="m11 12 8 8 2-2-2-2 1-1-2-2-1 1"/> </>,
    'help': <> <circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 0 1 5 0c0 2-2.5 2-2.5 4M12 17h.01"/> </>,
    'back': <> <path d="m10 7-5 5 5 5M5 12h14"/> </>,
    'copy': <> <rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/> </>,
    'eye': <> <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/> </>,
  };
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>;
}

type Phase = 'checking' | 'login' | 'mfa' | 'backup' | 'finalizing' | 'ready';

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
  const [loginPresentation,setLoginPresentation]=useState<LoginPresentation>(readLoginPresentation);
  function chooseLoginPresentation(choice:LoginPresentation) {
    saveLoginPresentation(choice);
    setLoginPresentation(choice);
  }
  useEffect(()=>{
    const onStorage=(event:StorageEvent)=>{
      if(event.key===LOGIN_PRESENTATION_KEY)setLoginPresentation(readLoginPresentation());
    };
    window.addEventListener('storage',onStorage);
    return ()=>window.removeEventListener('storage',onStorage);
  },[]);
  const presentationProps={presentation:loginPresentation,onPresentationChange:chooseLoginPresentation};
  const [resumeChallenge] = useState(readPendingMfa);
  const explicitSignIn = useRef(!!resumeChallenge || new URLSearchParams(window.location.search).get('sterling_login') === '1');
  const [phase, setPhase] = useState<Phase>(() => resumeChallenge ? 'checking' : explicitSignIn.current ? 'login' : 'checking');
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
  const [rememberDevice,setRememberDevice] = useState(()=>{
    try{return localStorage.getItem('sterling.auth.remember')!=='0';}catch{return false;}
  });
  function chooseRememberDevice(checked:boolean) {
    try{
      localStorage.setItem('sterling.auth.remember',checked?'1':'0');
      setRememberDevice(checked);
      setError('');
    }catch{setRememberDevice(false);setError('Browser storage is blocked. This device cannot retain sign-in.');}
  }
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [error, setError] = useState('');
  const [challenge, setChallenge] = useState(resumeChallenge?.challenge_token || '');
  const [enrollment, setEnrollment] = useState<SterlingEnrollment | null>(null);
  const [enrollmentQr, setEnrollmentQr] = useState('');
  const [setupRequired, setSetupRequired] = useState(resumeChallenge?.setup_required || false);
  const [mfaCode, setMfaCode] = useState('');
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [copyStatus, setCopyStatus] = useState('');
  const [showHelp, setShowHelp] = useState(false);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [usernameInvalid, setUsernameInvalid] = useState(false);
  const usernameInput = useRef<HTMLInputElement>(null);
  const verificationInput = useRef<HTMLInputElement>(null);
  const [submitting, setSubmitting] = useState(false);
  const loginInFlight=useRef(false);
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

  useEffect(() => {
    const resume = (saved = readPendingMfa()) => {
      if (!saved) return;
      manualMode.current = true;
      explicitSignIn.current = true;
      telegramTried.current = true;
      void acceptChallenge(saved);
    };
    if (resumeChallenge) resume(resumeChallenge);
    const onPageShow = () => { if (phaseRef.current === 'login') resume(); };
    window.addEventListener('pageshow', onPageShow);
    return () => window.removeEventListener('pageshow', onPageShow);
  }, []);

  // The session ended mid-use (refresh token rejected or revoked). Every poll
  // would keep failing with 401 while the screen kept painting its last data as
  // if it were live, so leave the dashboard and drop what it was showing.
  useEffect(() => {
    const onExpired = () => {
      if (phaseRef.current !== 'ready') return;
      challengeEpoch.current += 1;
      verificationAbort.current?.abort();
      clearPendingMfa();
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

  // Keep both bearer and HttpOnly document-navigation cookie fresh so lazy CSS/JS chunk
  // preloads never fail silently with 404 after the 10-minute nav cookie boundary.
  useEffect(() => {
    if (phase !== 'ready') return;
    const tick = () => {
      if (typeof document !== 'undefined' && document.hidden) return;
      void ensureFreshNavigationSession();
    };
    const timer = window.setInterval(tick, 60_000);
    const onVisible = () => {
      if (!document.hidden) void ensureFreshNavigationSession();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [phase]);

  useEffect(() => {
    if (explicitSignIn.current) return;
    let alive = true;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let retryCount = 0;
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
        else {
          setError('SterlingHQ is reconnecting. Your saved settings and session are retained.');
          const delay = Math.min(3_000 * 2 ** retryCount, 30_000);
          retryCount = Math.min(retryCount + 1, 4);
          retry = setTimeout(check, delay);
        }
      });
    void check();
    return () => { alive = false; clearTimeout(retry); };
  }, [connectionAttempt]);

  async function acceptChallenge(value: SterlingChallenge) {
    savePendingMfa(value);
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
        const [setup, QRCode] = await Promise.all([
          beginSterlingEnrollment(value.challenge_token),
          import('qrcode'),
        ]);
        if (epoch !== challengeEpoch.current) return;
        const qr = await QRCode.toDataURL(setup.otpauth_uri, {width: 192, margin: 2, errorCorrectionLevel: 'M'});
        if (epoch !== challengeEpoch.current) return;
        setEnrollment(setup);
        setEnrollmentQr(qr);
      }
      catch (err) { if (epoch === challengeEpoch.current) { if (isInvalidMfaChallenge(err)) startOver(); setError(err instanceof Error ? err.message : 'Unable to start enrollment'); } }
    }
  }

  function startOver() {
    clearPendingMfa();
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
    clearPendingMfa();
    const epoch = challengeEpoch.current;
    const session = await api.get<SessionPolicy>('/api/v1/auth/me');
    if (epoch !== challengeEpoch.current) return;
    qc.clear();
    prepareVerifiedStartup(qc, session);
    explicitSignIn.current = false;
    // New verified identity must not inherit previous-account next/account routes.
    enterFreshLoginWorkspaceChooser();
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
        clearPendingMfa();
        setRecoveryCodes(result.recovery_codes);setCopyStatus('');
        setChallenge(''); setMfaCode(''); setEnrollment(null);
        setPhase('backup');
      } else {
        await verifySterlingTotp(challenge, code, controller.signal);
        if (controller.signal.aborted || epoch !== challengeEpoch.current) return;
        // The one-time challenge was consumed successfully. If /auth/me has a
        // transient failure, retry session finalization, never resubmit the OTP.
        clearPendingMfa();
        setPhase('finalizing');
        await finishSignIn();
      }
    } catch (err) {
      if (!controller.signal.aborted && epoch === challengeEpoch.current) {
        if (isInvalidMfaChallenge(err)) startOver();
        setError(err instanceof Error ? err.message : 'Authenticator verification failed');
      }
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
    if (submitting || loginInFlight.current) return;
    // Native required handles empty strings; whitespace-only usernames require
    // trimming and a field-focused recovery path before network submission.
    if (!username.trim()) {
      setError('Enter your username to sign in.');
      setUsernameInvalid(true);
      usernameInput.current?.focus();
      return;
    }
    setUsernameInvalid(false);
    loginInFlight.current=true;
    setSubmitting(true);
    setError('');
    try {
      try { localStorage.setItem('sterling.auth.remember', rememberDevice ? '1' : '0'); }
      catch { /* Same-tab sign-in remains available. */ }
      const result = await loginSterling(username.trim(), password);
      setPassword('');
      await acceptChallenge(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed. Please retry.');
      if(enhanced) usernameInput.current?.focus();
    } finally {
      loginInFlight.current=false;
      setSubmitting(false);
    }
  }

  useEffect(() => {
    if (phase !== 'login') return;
    document.title = enhanced ? `Sign in | ${BRAND_NAME}` : BRAND_NAME;
    if(!enhanced)return;
    const frame = requestAnimationFrame(syncBrowserChrome);
    return () => cancelAnimationFrame(frame);
  }, [phase, enhanced]);

  // Do not mount the workspace until the operator session is verified.
  // An inert wrapper disables interaction but does not stop subscriptions,
  // WebSockets, expensive charts or competing API calls during backend recovery.
  // After a successful sign-in ordinary temporary disconnections do not tear
  // down the authenticated workspace.
  if (phase === 'checking') return <SessionRestoreCard stage="session" message={error || 'Verifying SterlingHQ session…'}>
    {error && <button type="button" className="sterling-retry-button" onClick={() => setConnectionAttempt(a => a + 1)}>Retry connection</button>}
  </SessionRestoreCard>;
  if (phase === 'ready') return <>{children}</>;
  if (phase === 'finalizing') return <SterlingPublicFrame phase="mfa" {...presentationProps}>
    <section className="signin-card" aria-label="Completing sign in">
      <h1>Completing sign in</h1>
      <p className="signin-lede">Your code was accepted. SterlingHQ is confirming your session; do not enter the code again.</p>
      {error && <p role="alert" className="signin-error">{error}</p>}
      <button className="signin-submit" type="button" disabled={submitting} onClick={async()=>{
        setError('');setSubmitting(true);
        try{await finishSignIn();}catch(err){setError(err instanceof Error?err.message:'Unable to confirm session.');}
        finally{setSubmitting(false);}
      }}>{submitting?'Checking session…':'Retry session check'}</button>
      <button className="signin-icon-action" type="button" onClick={startOver}>Start over</button>
    </section>
  </SterlingPublicFrame>;

  const autoVerificationQueued = phase === 'mfa' && !recoveryMode && !!challenge &&
    (!setupRequired || !!enrollment) && /^[0-9]{6}$/.test(mfaCode.trim()) &&
    lastAutoAttempt.current !== `${challenge}:${setupRequired ? 'enroll' : 'verify'}:${mfaCode.trim()}`;
  const verificationPending = submitting || autoVerificationQueued;

  if (phase === 'mfa') return <SterlingPublicFrame phase="mfa" {...presentationProps}>
    <form className="signin-card signin-mfa" aria-busy={verificationPending} onSubmit={submitTotp} aria-label="SterlingHQ authenticator verification">
      <h1>{setupRequired ? 'Set up your authenticator' : 'Enter your code'}</h1>
      {setupRequired ? <>
        <p className="signin-lede">Scan this QR code or open your authenticator.</p>
        {enrollment ? <>
          {enrollmentQr && <div className="signin-qr-panel"><img src={enrollmentQr} width={192} height={192} alt="Private authenticator setup QR code" /></div>}
          <label htmlFor="sterling-mfa-secret">Setup key</label>
          <input id="sterling-mfa-secret" readOnly value={enrollment.secret} autoComplete="off" aria-label="Authenticator setup secret" onFocus={event => event.currentTarget.select()} />
          {copyStatus && <p className="signin-copy-status" role="status">{copyStatus}</p>}
        </> : <p className="signin-wait" role="status">Preparing your authenticator setup…</p>}
      </> : <p className="signin-lede">{recoveryMode ? 'Use a saved recovery code.' : '6 digits from your authenticator.'}</p>}
      <label className="signin-sr-only" htmlFor="sterling-mfa-code">{setupRequired || !recoveryMode ? '6-digit authenticator code' : '24-character recovery code'}</label>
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
      {!recoveryMode && <p className="signin-sr-only" aria-live="polite">{submitting ? 'Checking your code…' : 'Verification starts automatically after six digits.'}</p>}
      {error && <p role="alert" className="signin-error">{error}</p>}
      <button className="signin-submit" type="submit" aria-label={verificationPending ? 'Verifying…' : setupRequired ? 'Activate authenticator' : 'Verify and sign in'} disabled={verificationPending || (setupRequired && !enrollment)}>{verificationPending ? 'Verifying…' : setupRequired ? 'Activate authenticator' : 'Verify'}</button>
      <div className="signin-icon-toolbar" role="group" aria-label="Sign-in options">
        {setupRequired && enrollment && <>
          <a className="signin-icon-action signin-open-app" role="button" href={enrollment.otpauth_uri} aria-label="Open authenticator app" title="Open authenticator"><AuthIcon name="app"/><span>Open app</span></a>
          <button className="signin-icon-action" type="button" onClick={() => void copySetupKey()} aria-label="Copy setup key" title="Copy setup key"><AuthIcon name="copy"/><span>Copy key</span></button>
        </>}
        {!setupRequired && !recoveryMode && (() => {
          const launcher = verificationAppLauncher(navigator.userAgent, navigator.maxTouchPoints);
          return launcher && <a className="signin-icon-action signin-open-app" role="button" href={launcher.href} aria-label={launcher.title} title={launcher.title}><AuthIcon name="app"/><span>Open app</span></a>;
        })()}
        {!setupRequired && <button className="signin-icon-action" type="button" aria-label={recoveryMode ? 'Authenticator code' : 'Recovery code'} title={recoveryMode ? 'Use authenticator code' : 'Use recovery code'} onClick={() => {setRecoveryMode(value => !value);setMfaCode('');setError('');}}><AuthIcon name={recoveryMode ? 'app' : 'key'}/><span>{recoveryMode ? 'Use code' : 'Recovery'}</span></button>}
        <button className="signin-icon-action" type="button" aria-label="Help signing in" title="Help" aria-expanded={showHelp} aria-controls="signin-mfa-help" onClick={() => setShowHelp(value => !value)}><AuthIcon name="help"/><span>Help</span></button>
        <button type="button" className="signin-icon-action" onClick={startOver} aria-label="Start over with username and password" title="Change account"><AuthIcon name="back"/><span>Account</span></button>
      </div>
      {showHelp && <p className="signin-helper" id="signin-mfa-help" role="note">{setupRequired ? 'Scan the QR code or copy the setup key if your app does not open.' : 'Open your authenticator manually if it does not open. Use a recovery code or ask your administrator if you have lost access.'}</p>}
    </form></SterlingPublicFrame>;

  if (phase === 'backup') return <SterlingPublicFrame phase="backup" {...presentationProps}>
    <section className="signin-card" aria-label="Recovery codes"><h1>Save your recovery codes</h1>
      <p>Store these eight one-time codes offline in a secure location. They will not be shown again. An administrator can reset your authenticator if they are lost.</p>
      <pre tabIndex={0} aria-label="One-time recovery codes" style={{userSelect:'all',whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{recoveryCodes.join('\n')}</pre>
      <button className="bac-btn" type="button" onClick={() => void copyRecoveryCodes()}>Copy recovery codes</button>
      {copyStatus && <p role="status" aria-live="polite">{copyStatus}</p>}
      <button className="signin-submit" type="button" disabled={submitting} onClick={() => void continueAfterRecovery()}>{submitting?'Finishing sign-in…':'I saved my recovery codes — Continue'}</button>
      {error && <p role="alert" className="signin-error">{error}</p>}
    </section></SterlingPublicFrame>;

  return <SterlingPublicFrame phase="login" {...presentationProps}>
    <form onSubmit={submit} className="signin-card" aria-busy={enhanced ? submitting : undefined} aria-describedby={enhanced && error ? 'sterling-signin-error' : undefined} aria-label="SterlingHQ login">
      <h1>Sign in</h1>
      <label htmlFor="sterling-username">Username</label>
      <input ref={usernameInput} aria-invalid={enhanced && usernameInvalid || undefined} aria-describedby={enhanced && error ? 'sterling-signin-error' : undefined} id="sterling-username" name={enhanced ? "username" : undefined} required autoFocus={!enhanced} autoComplete="username" placeholder="Enter your username" spellCheck={enhanced ? false : undefined} maxLength={64} value={username} onChange={e => { setUsername(e.target.value); setUsernameInvalid(false); }} />
      <div className="sx-password-label-row"><label htmlFor="sterling-password">Password</label><a className="sx-password-help" href="/help" title="Account recovery assistance">Forgot password?</a></div>
      <div className="signin-password"><input id="sterling-password" name={enhanced ? "password" : undefined} required type={passwordVisible ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter your password" spellCheck={enhanced ? false : undefined} value={password} onChange={e => setPassword(e.target.value)} />
        <button type="button" aria-label={passwordVisible ? 'Hide password' : 'Show password'} onClick={() => setPasswordVisible(value => !value)}><AuthIcon name="eye"/></button></div>
      <label className="signin-remember"><input type="checkbox" checked={rememberDevice} onChange={event=>chooseRememberDevice(event.target.checked)}/><span className="sx-checkbox-ui" aria-hidden="true"><svg viewBox="0 0 16 16" fill="none"><path d="M3.5 8.5 6.5 11.5 12.5 4.5" stroke="#1a120d" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/></svg></span><span>Remember this device</span></label>
      {error && <p id="sterling-signin-error" role="alert" className="signin-error">{error}</p>}
      <button aria-label={submitting ? 'Signing in…' : 'Sign in'} disabled={submitting || (!enhanced && (!username.trim() || !password))} type="submit" className="signin-submit"><span>{submitting ? 'Signing in…' : 'Continue'}</span>{!submitting && <svg className="sx-submit-arrow" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6"/></svg>}</button>
    </form>
  </SterlingPublicFrame>;
}
