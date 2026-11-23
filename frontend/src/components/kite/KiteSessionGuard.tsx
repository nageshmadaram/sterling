import {useModalLayer} from '../../hooks/useModalLayer';
import {KiteSheetGrip,useKiteSheetHeight,useKiteSheetClearance} from './KiteExpandableSheet';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  useKiteAccounts, useActivateKiteAccount, useKiteStatus, useKiteAuthBroadcast, useGenerateKiteSession, useOpenKiteLogin,
  useRefreshKiteSession, useKiteLogout,
} from '../../hooks/useKite';
import { notifyOrder } from '../../store/useKiteNotifications';
import { authSuccess, authIdle } from '../../store/useAuthFeedback';
import { useKiteStatusCardStore } from '../../store/useKiteStatusCardStore';
import { ensureMacLoadingStyles } from './MacLoadingSurface';
import { KiteLoader, ButtonLoader } from './KiteLoader';
import { k } from '../../styles/kiteUI';
import { Glyph } from '../../art/glyphs/Glyph';
import { EgressAddressRow } from './EgressAddressRow';
import { KiteAssistedLogin } from './KiteAssistedLogin';
import { KiteLoginLinkFallback } from './KiteLoginLinkFallback';
import { KiteProtectedLogout, brokerLogoutBlocked } from './KiteProtectedLogout';
import { signOutThisBrowser } from '../../utils/signOut';
import { disconnectPushDevice } from './PushSettings';
import './KiteConnectedSheet.css';

const DISMISS_KEY = 'sterling_kite_session_guard_dismissed';

export function KiteSessionGuard({ onOpenAccountSettings }: { onOpenAccountSettings?: () => void } = {}) {
  useKiteAuthBroadcast();
  const { data: status, isFetching = false, error: statusError, refetch } = useKiteStatus();
  const gen = useGenerateKiteSession();
  const refresh = useRefreshKiteSession();
  const logout = useKiteLogout();

  const loginRequested = useKiteStatusCardStore(state => state.loginRequested);
  const loginAccountId = useKiteStatusCardStore(state => state.loginAccountId);
  const ownedAccounts = useKiteAccounts();
  const activateAccount = useActivateKiteAccount();
  const effectiveAccountId = loginAccountId || status?.account_id || ownedAccounts.data?.active_id || ownedAccounts.data?.accounts[0]?.id || undefined;
  const kiteLogin = useOpenKiteLogin(effectiveAccountId);
  const isOpen = useKiteStatusCardStore((state) => state.isOpen);
  const openCard = useKiteStatusCardStore((state) => state.openCard);
  const closeCard = useKiteStatusCardStore((state) => state.closeCard);

  const [reqToken, setReqToken] = useState('');
  const [savedAccountId, setSavedAccountId] = useState<string | null>(null);
  const [verificationTimedOut, setVerificationTimedOut] = useState(false);
  const onSessionSaved = useCallback((id: string) => {
    setSavedAccountId(id);
    setVerificationTimedOut(false);
    void refetch();
  }, [refetch]);
  // An assisted login can finish without a callback-window broadcast.
  // Recheck the authoritative active-account status for a bounded window.
  useEffect(() => {
    if (!savedAccountId || (status?.connected && status.account_id === savedAccountId)) return;
    let checks = 0;
    const timer = window.setInterval(() => {
      if (++checks >= 6) { window.clearInterval(timer); setVerificationTimedOut(true); }
      void refetch();
    }, 2_000);
    return () => window.clearInterval(timer);
  }, [savedAccountId, status?.connected, status?.account_id, refetch]);
  const [mounted, setMounted] = useState(isOpen);
  const [leaving, setLeaving] = useState(false);
  const prevConnected = useRef<boolean | null>(null);
  const notifiedRef = useRef(false);
  const graceTimer = useRef<number | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  // Sync broker-sheet clearance with the live header, including rotated and
  // keyboard-resized mobile layouts. Does not change broker session state.
  useKiteSheetClearance(panelRef,mounted);
  const {height,setHeight}=useKiteSheetHeight(100);
  const [userResized, setUserResized] = useState(false);

  const hasAccount = !!effectiveAccountId;
  const unknown = !!status?.transient || !!statusError;
  const connected = !!status?.connected && !unknown
    && (!savedAccountId || status.account_id === savedAccountId);
  const checking = !status && isFetching;
  const checkMessage = statusError?.message || status?.message || 'Session verification is unavailable. Retry the check or open Kite Login.';
  const permissionDenied = unknown && /permission|not permitted|allowlist/i.test(checkMessage);
  const canAutoRecover = !!status?.has_refresh_token;

  ensureMacLoadingStyles();

  const handleDismiss = () => {
    try {
      sessionStorage.setItem(DISMISS_KEY, 'true');
    } catch {}
    if (graceTimer.current) {
      window.clearTimeout(graceTimer.current);
      graceTimer.current = null;
    }
    closeCard();
  };

  useEffect(() => {
    if (isOpen) {
      setHeight(connected ? 56 : 100);
      setUserResized(false);
      setMounted(true);
      setLeaving(false);
      return;
    }
    if (!mounted) return;
    setLeaving(true);
    const timer = window.setTimeout(() => {
      setMounted(false);
      setLeaving(false);
    }, 160);
    return () => window.clearTimeout(timer);
  }, [isOpen, mounted]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) handleDismiss();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen]);

  useEffect(() => {
    if (!status) return;

    const was = prevConnected.current;
    if (!unknown) prevConnected.current = connected;

    if (connected) {
      try {
        sessionStorage.removeItem(DISMISS_KEY);
      } catch {}
      notifiedRef.current = false;
      if (graceTimer.current) {
        window.clearTimeout(graceTimer.current);
        graceTimer.current = null;
      }
      if (was === false) {
        authSuccess(status?.user_name ? `Connected · ${status.user_name}` : 'Kite connected');
        notifyOrder({
          kind: 'complete',
          title: 'Kite connected',
          message: status?.user_name
            ? `Signed in as ${status.user_name}${status.kite_user_id ? ` (${status.kite_user_id})` : ''}.`
            : 'Your Kite session is now active.',
        });
      }
      return;
    }

    let isDismissed = false;
    try {
      isDismissed = sessionStorage.getItem(DISMISS_KEY) === 'true';
    } catch {}

    if (unknown) return;

    if (!connected && !isDismissed) {
      if (was === true && hasAccount) {
        if (notifiedRef.current) return;
        notifiedRef.current = true;

        notifyOrder({
          kind: 'error',
          title: 'Kite session expired',
          message: canAutoRecover
            ? 'Renewing automatically… reconnect manually if this persists.'
            : 'Your Kite session has lapsed. Reconnect to resume live data and trading.',
        });

      }

    } else if (was === true) {
      authIdle();
    }
  }, [status, connected, hasAccount, canAutoRecover, unknown, openCard]);

  useEffect(() => () => {
    if (graceTimer.current) window.clearTimeout(graceTimer.current);
  }, []);

  useModalLayer(isOpen&&mounted,panelRef,handleDismiss);

  const [showRelogin, setShowRelogin] = useState(false);
  // The broker may reconnect while this sheet is already open. Keep its
  // slider value in sync with the content-first connected presentation,
  // but never override a height deliberately selected by the operator.
  useEffect(() => {
    if (isOpen && !userResized && !showRelogin) setHeight(connected ? 56 : 100);
  }, [isOpen, connected, userResized, showRelogin, setHeight]);
  useEffect(() => { logout.reset?.(); }, [connected, status?.account_id]);

  if (!mounted || typeof document === 'undefined') return null;

  // The account list persists the successful login receipt across reloads,
  // while /status verifies the one ACTIVE broker account. Display a stored
  // token honestly without claiming the broker accepted it.
  const selectedStoredAccount = ownedAccounts.data?.accounts.find(account =>
    account.id === (savedAccountId || status?.account_id || ownedAccounts.data?.active_id));
  const expiredStoredToken = !!selectedStoredAccount?.token_expires_at_ms
    && selectedStoredAccount.token_expires_at_ms <= Date.now();
  const rejectedToken = /\b(rejected|expired|not logged in|revoked|identity could not)\b/i
    .test(status?.message || '');
  const persistedButUnverified = !!selectedStoredAccount?.connected
    && !expiredStoredToken && !rejectedToken && !connected;
  const savedPending = (!!savedAccountId && !(connected && status?.account_id === savedAccountId))
    || persistedButUnverified;
  const selectedDifferentAccount = !!savedAccountId && savedPending
    && !!status?.account_id && status.account_id !== savedAccountId;
  const cardTitle = connected
    ? 'Zerodha Kite Active'
    : savedPending ? (verificationTimedOut || !savedAccountId
      ? 'Kite session saved · unverified' : 'Kite session saved · verifying')
    : unknown
      ? permissionDenied ? 'Kite access denied' : 'Kite session check unavailable'
      : checking ? 'Checking Kite session…'
      : 'Zerodha Kite Offline';

  const cardDetail = connected
    ? `Signed in as ${status?.user_name || 'Kite User'}${status?.kite_user_id ? ` (${status.kite_user_id})` : ''} · Broker session verified. Trading still requires independent safety checks.`
    : savedPending ? (selectedDifferentAccount
      ? 'The login was saved for a different broker account than the active one. Select the saved account in Broker accounts to make it active; this does not authorize new orders.'
      : verificationTimedOut
        ? 'The login was saved, but a usable session could not be verified. Check the active account and Kite connectivity; do not assume live access.'
        : 'Broker token saved. Checking the active Kite session and account permissions; connected status is not yet verified.')
    : unknown
      ? permissionDenied
        ? 'Kite refused the session check. Check the API app permissions and registered outbound IP, then retry or reconnect.'
        : checkMessage
      : checking ? 'Reaching Zerodha Kite endpoints to verify session status.'
      : status?.message || 'Session expired or disconnected. Reconnect below to resume live data and trading.';

  // After a saved login, lead with verification and explicit recovery, not
  // a second credential form that misleadingly says "Sign in" by default.
  const isLoginVisible = (!connected && !savedPending) || showRelogin
    || (loginRequested && !savedPending);
  const compactConnected = connected && !isLoginVisible && !userResized;
  const protectedLogout = connected && brokerLogoutBlocked(
    logout.error?.message || '',
    (logout.error as (Error & {status?:number}) | null)?.status,
  );

  return createPortal(
    <div className="kite-session-overlay kite-sheet-backdrop" data-leaving={leaving ? 'true' : 'false'}
      role="dialog" aria-modal="true" aria-label="Zerodha Kite Status" onClick={handleDismiss}>
      <div ref={panelRef} className="kite-session-panel kite-sheet-panel"
        data-compact-connected={compactConnected ? 'true' : 'false'}
        style={{'--kite-sheet-height':`${isLoginVisible && !userResized ? 100 : height}dvh`} as React.CSSProperties}
        onClick={e => e.stopPropagation()} onKeyDown={e => {
        if (e.key !== 'Tab') return;
        const items = Array.from(panelRef.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),select:not(:disabled),summary,a[href]') ?? []).filter(el => el.getClientRects().length > 0);
        const first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
      }}>
        <KiteSheetGrip height={isLoginVisible && !userResized ? 100 : height}
          onHeightChange={next => { setUserResized(true); setHeight(next); }}
          label="Kite status window height"/>
        <header className="kite-session-header">
          <div className="kite-session-mark" data-connected={connected}>{checking ? <KiteLoader size={22} /> : connected ? '✓' : 'K'}</div>
          <div><h2>{cardTitle}</h2><p>{status?.kite_user_id || status?.user_name || 'Broker connection'}</p></div>
          <div className="kite-session-header-actions">
            {onOpenAccountSettings && (
              <button type="button" className="kite-session-icon-btn" aria-label="Account & API Settings" title="Account & API Settings" onClick={() => { closeCard(); onOpenAccountSettings(); }}>
                <Glyph name="settings" size={15} weight={2} />
              </button>
            )}
            <button type="button" className="kite-session-close" aria-label="Close broker status" onClick={handleDismiss}>×</button>
          </div>
        </header>
        <div className="kite-session-body">
          <div className="kite-session-summary" data-connected={connected}>
            <span aria-label={connected ? 'Kite connected' : savedPending || unknown ? 'Kite session unverified' : checking ? 'Kite session checking' : 'Kite offline'}>
              {connected ? 'CONNECTED' : savedPending ? (verificationTimedOut || !savedAccountId ? 'UNVERIFIED' : 'VERIFYING') : unknown ? 'UNVERIFIED' : checking ? 'CHECKING' : 'OFFLINE'}
            </span>
            <p>{connected ? `Signed in as ${status?.user_name || status?.kite_user_id || 'Kite user'}.` : savedPending ? cardDetail : unknown ? cardDetail : checking ? 'Checking your broker session…' : 'Sign in to connect your broker account.'}</p>
          </div>
          {(unknown || savedPending) && <button type="button" disabled={isFetching} onClick={() => void refetch()}>{isFetching ? 'Checking session…' : savedPending ? 'Verify broker connection' : 'Retry session check'}</button>}
          {savedPending && !selectedDifferentAccount && !connected && !loginRequested &&
            <button type="button" onClick={() => setShowRelogin(v => !v)}>
              {showRelogin ? 'Hide broker re-login' : 'Re-login if verification fails'}
            </button>}
          {selectedDifferentAccount && savedAccountId && <div className="kite-session-account-actions">
            <button type="button" disabled={activateAccount.isPending}
              onClick={() => activateAccount.mutate(savedAccountId, {onSuccess: () => {
                setVerificationTimedOut(false);
                void refetch();
              }})}>
              {activateAccount.isPending ? 'Checking account-switch safety…' : 'Make saved broker account active'}
            </button>
            {activateAccount.error && <p role="alert">{activateAccount.error.message}</p>}
            <small>Changing the active broker account requires SterlingHQ's broker-exposure and pending-order safety checks. It does not enable live entries.</small>
          </div>}
          {isLoginVisible && <KiteAssistedLogin key={loginRequested ? `request-${loginAccountId || 'choose'}` : 'normal'} accountId={effectiveAccountId} autoStart={loginRequested} onSaved={onSessionSaved} />}
          {connected && <div className="kite-session-account-actions">
            {!loginRequested && <button type="button" onClick={() => {
              const next = !showRelogin;
              setShowRelogin(next);
              if (next) { setHeight(100); setUserResized(false); }
              logout.reset?.();
            }}>{showRelogin ? 'Hide broker login' : 'Use another account'}</button>}
            {!protectedLogout && <button type="button" disabled={logout.isPending} onClick={() => logout.mutate(undefined, { onSuccess: () => {
              setShowRelogin(false);
              notifyOrder({ kind: 'complete', title: 'Kite logged out', message: 'Your SterlingHQ login is still active.' });
            } })}>{logout.isPending ? <><ButtonLoader /> Logging out…</> : 'Logout of Kite'}</button>}
          </div>}
          {protectedLogout && <KiteProtectedLogout
            message={logout.error?.message || ''}
            isPending={logout.isPending}
            onRetry={() => logout.mutate(undefined, {onSuccess:()=>notifyOrder({kind:'complete',title:'Kite logged out',message:'Your SterlingHQ login is still active.'})})}
            onDisconnect={() => {
              // Explicit opt-out must target the account verified by the
              // connected status, never another account chosen for login.
              if (!status?.account_id) return;
              logout.mutate({
                account_id: status.account_id,
                confirmation: 'DISCONNECT KITE',
                acknowledge_unmonitored_risk: true,
              }, { onSuccess: (result) => {
                setShowRelogin(false);
                notifyOrder({
                  kind: 'info',
                  title: 'Kite disconnected from SterlingHQ',
                  message: result.message || 'Broker positions and orders remain at Kite. Manage broker exposure directly.',
                });
              } });
            }}
            onSignOutSterling={() => {
              void signOutThisBrowser(disconnectPushDevice).then(() => window.location.reload());
            }}
            onDismiss={handleDismiss}
          />}
          {connected && logout.error && !protectedLogout && <div className="kite-session-error" role="alert">
             <p>{logout.error.message}</p>
             <button type="button" disabled={logout.isPending} onClick={()=>logout.mutate()}>
               Retry Kite logout
             </button>
             <button type="button" disabled={logout.isPending} onClick={()=>{
               void signOutThisBrowser(disconnectPushDevice).then(()=>window.location.reload());
             }}>Sign out of SterlingHQ instead · keep Kite connected</button>
           </div>}
          <details className="kite-session-tools">
            <summary>Connection diagnostics</summary>
            <EgressAddressRow />
          </details>
          {isLoginVisible && <details className="kite-session-disclosure">
            <summary>Manual login & recovery</summary>
            <div className="kite-session-disclosure-body">
              <button type="button" disabled={kiteLogin.opening} onClick={kiteLogin.open}>
                {kiteLogin.phase === 'waiting' ? 'Finish login in the Kite window' : kiteLogin.opening ? 'Opening Login…' : 'Manual Kite login ↗'}
              </button>
              {canAutoRecover && <button type="button" disabled={refresh.isPending} onClick={() => refresh.mutate({})}>{refresh.isPending ? 'Renewing…' : 'Try session renewal'}</button>}
              {kiteLogin.phase === 'waiting' && <p>Finish signing in in the Kite window.<button type="button" onClick={kiteLogin.dismiss}>Start login again</button></p>}
              {kiteLogin.error && <p role="alert">{kiteLogin.error}</p>}
              {kiteLogin.loginUrl && (kiteLogin.phase === 'failed' || kiteLogin.phase === 'waiting') && <KiteLoginLinkFallback url={kiteLogin.loginUrl} onContinue={kiteLogin.waitForLogin} />}
              <details className="kite-session-disclosure"><summary>Recover a callback link</summary>
                <p>Paste the full callback address if the browser could not return to SterlingHQ.</p>
                <form onSubmit={e => { e.preventDefault(); if (reqToken.trim() && !gen.isPending) gen.mutate({ request_token: reqToken.trim(), account_id: effectiveAccountId }, { onSuccess: () => { setReqToken(''); closeCard(); } }); }}>
                  <input aria-label="Full callback URL or request_token" placeholder="Full callback URL or request_token" value={reqToken} onChange={e => setReqToken(e.target.value)} autoCapitalize="none" autoCorrect="off" spellCheck={false} />
                  <button type="submit" disabled={!reqToken.trim() || gen.isPending}>{gen.isPending ? 'Connecting…' : 'Connect'}</button>
                </form>
                {gen.error && <p role="alert">{gen.error.message}</p>}
              </details>
            </div>
          </details>}
        </div>

      </div>
    </div>, document.body,
  );
}

export default KiteSessionGuard;
