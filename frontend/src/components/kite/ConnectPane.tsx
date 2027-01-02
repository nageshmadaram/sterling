import {useArcPageTitle} from '../../studio/arc/pageTitles';
import {StudioSettingsSection,ARC_PREFERENCE_VIEWS,type ArcPreferenceView} from '../../studio/arc/StudioSettingsSection';
import {useEditionStore} from '../../studio/editionStore';
import {EditionPicker} from '../../studio/EditionPicker';
import {useStellarTheme} from '../stellar/useStellarTheme';
import { useConfigurationCapabilities, configurationAllowed } from '../../hooks/useConfigurationCapabilities';
import { FeedTestSettings } from './FeedTestSettings';
import { PushSettings } from './PushSettings';
import { NotificationChannelsSettings } from './NotificationChannelsSettings';
import { NavigationSettings } from './NavigationSettings';
import { FeatureVersionSettings } from './FeatureVersionSettings';
import { SpectrumSettings } from './SpectrumSettings';
import { usePreferenceSync, flushPreferences } from '../../appearance/preferences';
import { AppearanceSettings } from './AppearanceSettings';
import { PriceRulesPanel } from './PriceRulesPanel';
import { KiteAssistedLogin } from './KiteAssistedLogin';
import { fmtTimeIST } from '../../lib/format';
import React, { useState, useRef, useEffect } from 'react';
import { Glyph } from '../../art/glyphs/Glyph';
import {
  useActivateKiteAccount, useAddKiteAccount, useDeleteKiteAccount, useGenerateKiteSession,
  useKiteAccounts, useKiteBasketMargins, useKiteLogout, useKiteOrderCharges,
  useKiteOrderMargins, useKiteMargins, useKiteStatus, useKiteTickerStatus,
  useKiteTickerSubscribe, useKiteTickerUnsubscribe, useOpenKiteLogin, useRefreshKiteSession,
  useTestKiteAccount, useUpdateKiteAccount,
} from '../../hooks/useKite';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { hasUnsavedDraft, resetDraftGuard } from './config/unsavedDraftGuard';
import { EngineConfigDraftBar } from './config/engineConfigDraft';
import type { KiteAccount } from '../../types/kite';
import { DelegatedTelegramPanel } from './DelegatedTelegramPanel';
import { MyTelegramCard } from './MyTelegramCard';
import { KiteTelegramPanel, BrandIconPicker } from './KiteTelegramPanel';
import { ButtonLoader } from './KiteLoader';
import { useConfirm } from './ConfirmDialog';
import { MotionStyleSettings } from './MotionStyleSettings';
import { TickerStripSettings } from './ticker/TickerStripSettings';
import { DisplayScaleSettings } from './DisplayScaleSettings';
import { DefaultSectionSettings } from './DefaultSectionSettings';
import { DailyLossLimitPanel } from './DailyLossLimitPanel';
import { SharedRiskSettings } from './SharedRiskSettings';
import { ProductionSettingsPanel } from './ProductionSettingsPanel';
import { KiteExchangeSettingsCard } from './KiteExchangeSettingsCard';
import { DataLakeSettingsPanel } from '../datalake/DataLakeSettingsPanel';
import { GammaMoveSettingsPanel } from './GammaMoveSettingsPanel';
import { ApexSettingsPanel } from './board/ApexBoard';
import { StepUpSettingsPanel } from './board/StepUpNextPane';
import { VectorSettingsPanel } from './board/VectorBoard';
import { SectorRsSettingsPanel } from './board/SectorRsBoard';
import { NiftyRegimeSettingsPanel } from './board/NiftyRegimeBoard';
import { ArchivedStrategiesPanel } from './ArchivedStrategiesPanel';
import { SnapbackSettings } from '../SnapbackSettings';
import { EmaTrendSettings } from '../EmaTrendSettings';
import { SignalEngineOrderSettings } from './SignalEngineOrderSettings';
import { AutomaticRulesPanel, ManualRulesPanel } from './TradeRulesPanels';
import { SuperTrendEnginePanel } from './SuperTrendEnginePanel';
import { TradingModePanel } from './TradingModePanel';
import { type SectionId, resolveSectionId, openSettingsSection } from './config/registry';
import {GitHubConnection} from './DeliveryFlowView';
import { TrueDataCredentialsPanel } from '../truedata/TrueDataCredentialsPanel';
import { SystemDiagnosticsChecklistPanel } from '../diagnostics/SystemDiagnosticsChecklistPanel';
import { Icons } from '../../styles/kiteUI';
import { KiteLoginModal } from './KiteLoginModal';
import { KiteLoginLinkFallback } from './KiteLoginLinkFallback';
import { useIsSimulation } from '../../store/useViewStore';
import { SimDeniedNote } from '../sim/SimDeniedNote';
import './BrokerAccountCompact.css';

const S: Record<string, React.CSSProperties> = {
  card: { background: 'var(--k-bg)', border: `1px solid var(--k-border)`, borderRadius: 9, padding: 18, marginBottom: 16, boxShadow: 'var(--kite-europe-shadow-xs, 0 1px 2px rgba(0,0,0,.025))' },
  title: { color: 'var(--k-ink-5)', fontSize: 10.5, letterSpacing: .75, marginBottom: 12, fontWeight: 750 },
  row: { background: 'var(--k-surface-sunken-2)', border: `1px solid var(--k-border)`, borderRadius: 7, padding: '11px 14px', marginBottom: 8 },
  name: { fontWeight: 700, color: 'var(--k-text)', fontSize: 13 },
  actions: { display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 },
  btn: { minHeight: 34, background: 'var(--k-bg)', color: 'var(--k-text)', border: `1px solid var(--k-border-strong-2)`, padding: '0 12px', borderRadius: 7, cursor: 'pointer', fontFamily: 'inherit', fontSize: 11, fontWeight: 600 },
  btnGreen: { minHeight: 34, background: 'var(--k-action-bg)', color: 'var(--k-action-ink)', border: `1px solid var(--k-action-border)`, padding: '0 13px', borderRadius: 7, cursor: 'pointer', fontFamily: 'inherit', fontSize: 11, fontWeight: 700 },
  btnRed: { minHeight: 34, background: 'var(--k-bg)', color: 'var(--k-red-brick)', border: `1px solid var(--k-border-strong-2)`, padding: '0 12px', borderRadius: 7, cursor: 'pointer', fontFamily: 'inherit', fontSize: 11, fontWeight: 600 },
  input: { minHeight: 36, background: 'var(--k-bg)', color: 'var(--k-text)', border: `1px solid var(--k-border-strong-2)`, borderRadius: 7, padding: '0 10px', fontFamily: 'inherit', fontSize: 12, width: '100%', boxSizing: 'border-box' as const },
  label: { color: 'var(--k-ink-5)', fontSize: 10, letterSpacing: .7, marginBottom: 4, display: 'block', fontWeight: 650 },
  hint: { color: 'var(--k-ink-6)', fontSize: 11.5 },
  err: { color: 'var(--k-red-strong)', fontSize: 11, marginTop: 6 },
  ok: { color: 'var(--k-green)', fontSize: 11, marginTop: 6 },
};

/** Map a known Kite/login error message to actionable guidance (null = unknown). */
function kiteErrorHelp(msg: string): string | null {
  const m = (msg || '').toLowerCase();
  if (m.includes('generating `request_token`') || m.includes('generating request_token') || m.includes('re-initiating login') || m.includes('generalexception')) {
    return 'Zerodha rejected the login. Check that the Kite Connect app subscription is active at developers.kite.trade, verify the API key, and try an incognito window.';
  }
  if (m.includes('not enabled for the app') || m.includes('user is not enabled')) {
    return 'This comes from Zerodha, not Kite Engine. Sign in with the exact User ID that owns the Kite Connect app (+ TOTP). A subscription activated today can take ~15–30 min to enable login — wait, then retry. If it persists, raise a Kite Connect support ticket.';
  }
  if (m.includes('token') && (m.includes('invalid') || m.includes('expired') || m.includes('used'))) {
    return 'The request token is single-use and expires within minutes. Open Kite Login again and paste a fresh one.';
  }
  if (m.includes('checksum')) {
    return 'Checksum mismatch — the API secret on this account does not match the app. Re-enter the secret via EDIT KEYS and retry.';
  }
  if (m.includes('api_key') || (m.includes('invalid') && m.includes('key'))) {
    return 'The API key was rejected. Confirm it matches your active Kite Connect app’s key (EDIT KEYS).';
  }
  return null;
}

function KiteTroubleshooter() {
  const [open, setOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<'gen_err' | 'not_enabled' | 'token_expired'>('gen_err');

  return (
    <div style={{ marginTop: 12, marginBottom: 12, border: '1px solid var(--k-border)', borderRadius: 6, background: 'var(--k-surface-2)', overflow: 'hidden' }}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        style={{
          width: '100%',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '8px 12px',
          background: 'transparent',
          border: 0,
          cursor: 'pointer',
          fontFamily: 'inherit',
          fontSize: 11.5,
          fontWeight: 650,
          color: 'var(--k-text)',
          textAlign: 'left',
        }}
      >
        <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ color: 'var(--k-brand)', fontWeight: 800 }}>⚡</span>
          <span>Kite Login Troubleshooter & Step-by-Step Fixes</span>
        </span>
        <span style={{ fontSize: 10, color: 'var(--k-ink-6)', fontWeight: 600 }}>{open ? 'Hide ▲' : 'Show Guide ▼'}</span>
      </button>

      {open && (
        <div style={{ padding: '10px 12px 14px', borderTop: '1px solid var(--k-border-2)', background: 'var(--k-bg)' }}>
          <div style={{ display: 'flex', gap: 6, marginBottom: 12, flexWrap: 'wrap' }}>
            {[
              { id: 'gen_err' as const, label: '“Error generating request_token”' },
              { id: 'not_enabled' as const, label: '“User is not enabled”' },
              { id: 'token_expired' as const, label: '“Token expired / Checksum error”' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                style={{
                  border: `1px solid ${activeTab === tab.id ? 'var(--k-brand)' : 'var(--k-border)'}`,
                  background: activeTab === tab.id ? 'color-mix(in srgb, var(--k-brand) 8%, transparent)' : 'var(--k-surface-2)',
                  color: activeTab === tab.id ? 'var(--k-brand)' : 'var(--k-ink-4)',
                  borderRadius: 4,
                  padding: '3px 8px',
                  fontSize: 10.5,
                  fontWeight: activeTab === tab.id ? 700 : 500,
                  cursor: 'pointer',
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {activeTab === 'gen_err' && (
            <div style={{ fontSize: 11.5, color: 'var(--k-text)', lineHeight: 1.6 }}>
              <div style={{ fontWeight: 700, color: 'var(--k-red-brick)', marginBottom: 6, fontSize: 11 }}>
                Directly from Zerodha’s Auth Gateway (kite.zerodha.com)
              </div>
              <ol style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 6 }}>
                <li>
                  <strong>Check Subscription Status:</strong> Log into{' '}
                  <a href="https://developers.kite.trade" target="_blank" rel="noopener noreferrer" style={{ color: 'var(--k-blue-kite-fill)', textDecoration: 'underline' }}>
                    developers.kite.trade
                  </a>
                  . Ensure your Kite Connect app status is <strong>Active</strong> (monthly credits active). If expired, renew subscription.
                </li>
                <li>
                  <strong>Verify API Key & Secret:</strong> Re-copy the exact API Key into Sterling’s <em>Edit Keys</em> and confirm there are no leading or trailing spaces.
                </li>
                <li>
                  <strong>Use Incognito / Private Window:</strong> Bypasses stale cookies and active session collisions on kite.zerodha.com.
                </li>
                <li>
                  <strong>Client ID Match:</strong> Sign in with the exact Zerodha User ID associated with the developer app.
                </li>
              </ol>
            </div>
          )}

          {activeTab === 'not_enabled' && (
            <div style={{ fontSize: 11.5, color: 'var(--k-text)', lineHeight: 1.6 }}>
              <div style={{ fontWeight: 700, color: 'var(--k-brand)', marginBottom: 6, fontSize: 11 }}>
                Account Authentication & Ownership
              </div>
              <ol style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 6 }}>
                <li>
                  <strong>Check Developer Account ID:</strong> The Zerodha user ID you log in with must be the exact account that created the app on developers.kite.trade.
                </li>
                <li>
                  <strong>Wait for Propagation:</strong> A newly created app or newly paid subscription can take 15–30 minutes to propagate to Zerodha’s login servers.
                </li>
                <li>
                  <strong>Raise Zerodha Ticket:</strong> If it persists after 30 minutes, raise a ticket at support.zerodha.com under Kite Connect.
                </li>
              </ol>
            </div>
          )}

          {activeTab === 'token_expired' && (
            <div style={{ fontSize: 11.5, color: 'var(--k-text)', lineHeight: 1.6 }}>
              <div style={{ fontWeight: 700, color: 'var(--k-blue-kite-fill)', marginBottom: 6, fontSize: 11 }}>
                Token Handshake & Checksum
              </div>
              <ol style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 6 }}>
                <li>
                  <strong>Single-Use Tokens:</strong> A <code>request_token</code> expires in ~2 minutes and cannot be reused. Click <em>Open Kite Login</em> again to get a fresh token.
                </li>
                <li>
                  <strong>Verify API Secret:</strong> A checksum error indicates that the API Secret in Sterling does not match the app on developers.kite.trade.
                </li>
                <li>
                  <strong>Enable 1-Click Auto-Connect:</strong> Set the Redirect URL in developers.kite.trade to <CopyableUrl url={callbackUrl()} /> for automatic connection without copy-pasting.
                </li>
              </ol>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// Legacy LoginFlow removed — merged into AccountCard below.

function Funds() {
  const { data: m } = useKiteMargins(true);
  if (!m || typeof m !== 'object') return null;
  const segs = Object.entries(m).filter(([, v]) => v && typeof v === 'object');
  if (!segs.length) return null;
  return (
    <div style={S.card}>
      <div style={S.title}>FUNDS</div>
      {segs.map(([seg, info]: [string, any]) => (
        <div key={seg} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, padding: '3px 0' }}>
          <span style={{ color: 'var(--k-dim)' }}>{seg}</span>
          <span style={{ color: 'var(--k-text)', fontWeight: 700 }}>
            ₹{Number(info?.net ?? info?.available?.live_balance ?? 0).toLocaleString('en-IN')}
          </span>
        </div>
      ))}
    </div>
  );
}

// The Redirect URL to register in the Kite developer console.
//
// Fallback until the backend returns its configured public callback. In dev the
// Vite server proxies /api to the backend, so this resolves to the same page origin
// the app runs on — which is what lets the callback tab broadcast its success back
// here (BroadcastChannel and postMessage are both origin-scoped). Hard-coding the
// backend's :8000 origin would serve the callback cross-origin and silently break
// that hand-off, leaving the login looking like it failed.
function callbackUrl(): string {
  return `${window.location.origin}/api/v1/kite/callback`;
}

function CopyableUrl({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
      <code>{url}</code>
      <button
        style={{ ...S.btn, padding: '1px 6px', fontSize: 10 }}
        onClick={() => {
          navigator.clipboard?.writeText(url).then(
            () => { setCopied(true); setTimeout(() => setCopied(false), 1500); },
            () => { /* clipboard blocked — the URL is on screen to copy by hand */ },
          );
        }}
      >
        {copied ? '✓ copied' : 'copy'}
      </button>
    </span>
  );
}

// "Auto-connect" explainer. Shown above the manual paste box because the redirect
// is the path that removes the copy-paste entirely — the paste is the fallback.
function AutoConnectHint({ redirectUri }: { redirectUri?: string | null }) {
  return (
    <div style={{ ...S.hint, marginBottom: 8, lineHeight: 1.6 }}>
      ↪ <strong>Log in once, stay logged in:</strong> set your Kite app’s{' '}
      <strong>Redirect URL</strong> to <CopyableUrl url={redirectUri || callbackUrl()} /> — the login then
      completes itself and the session is stored, encrypted, across restarts.
      {' '}If the phone ends on an unreachable localhost page, copy its full address and paste it below to finish login.
    </div>
  );
}

// How much of the session is left. Kite invalidates every access_token at 06:00
// IST, so "connected" alone is not the useful fact — when it lapses is.
function sessionValidity(expiresAtMs?: number | null): string {
  if (!expiresAtMs) return '';
  const left = expiresAtMs - Date.now();
  if (left <= 0) return 'expired';
  const until = `${fmtTimeIST(expiresAtMs)} IST`;
  const hours = Math.floor(left / 3_600_000);
  const mins = Math.round((left % 3_600_000) / 60_000);
  const span = hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  return `valid ${span} more (until ${until})`;
}

function LoginFlow({ account }: { account: KiteAccount }) {
  // Fetch the login URL whenever credentials exist — NOT only when disconnected.
  // `account.connected` just means a token is *stored*, not that it's *valid*: after
  // Kite's daily ~6 AM expiry the token is stale-but-saved (connected=true), which
  // would otherwise leave the "Open Kite Login" button permanently disabled during
  // re-login. The /login-url endpoint only needs the api_key, so this is safe.
  const kiteLogin = useOpenKiteLogin(account.id);
  const gen = useGenerateKiteSession();
  const logout = useKiteLogout();
  const refresh = useRefreshKiteSession();
  const [reqToken, setReqToken] = useState('');
  const [showRelogin, setShowRelogin] = useState(false);
  const { data: status } = useKiteStatus();
  // `account.connected` only means a token is STORED, not that it's valid. The live
  // /status validates it (and auto-clears it on expiry). Treat a stale token (status
  // says disconnected for this account) as NOT connected, so we show the login flow
  // instead of "Log out / Re-login" before a real session exists.
  const connected = account.connected
    && !(status?.account_id === account.id && status?.connected === false);

  // Prefer the live status (it reflects a silent renewal that has not yet been
  // re-read into the account list) and fall back to the stored account row.
  const validity = sessionValidity(
    status?.account_id === account.id
      ? status?.token_expires_at_ms ?? account.token_expires_at_ms
      : account.token_expires_at_ms,
  );

  // The manual login steps (Open Kite Login + paste request_token). Shown when
  // NOT connected, or behind the "Re-login manually" toggle when a live session
  // has lapsed and the user wants to re-authenticate without logging out.
  const loginSteps = (
    <>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10, flexWrap: 'wrap' }}>
        <button style={S.btnGreen} disabled={kiteLogin.opening} onClick={kiteLogin.open}>
          {kiteLogin.opening ? 'Opening…' : 'Manual Kite login ↗'}
        </button>
        <span style={S.hint}>
          With the Redirect URL set (below), this is the only step — you land back connected.
        </span>
      </div>
      <KiteTroubleshooter />
      <AutoConnectHint redirectUri={kiteLogin.redirectUri} />
      <label style={S.label}>2 · Paste the full callback URL or request_token if login did not finish</label>
      <div style={{ display: 'flex', gap: 8 }}>
        <input style={S.input} value={reqToken} onChange={(e) => setReqToken(e.target.value)} placeholder="Full callback URL or request_token" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
        <button
          style={S.btnGreen}
          disabled={!reqToken.trim() || gen.isPending}
          onClick={() => gen.mutate({ request_token: reqToken.trim(), account_id: account.id }, { onSuccess: () => { setReqToken(''); setShowRelogin(false); } })}
        >
          {gen.isPending ? '…' : 'Connect'}
        </button>
      </div>
      {gen.isSuccess && <div style={S.ok}>✓ Session active{gen.data?.user_name ? ` — ${gen.data.user_name}` : ''}</div>}
      {gen.error && (
        <div style={{ marginTop: 6 }}>
          <div style={S.err}>✗ {gen.error.message}</div>
          {kiteErrorHelp(gen.error.message) && (
            <div style={{ ...S.hint, marginTop: 4, lineHeight: 1.6 }}>💡 {kiteErrorHelp(gen.error.message)}</div>
          )}
        </div>
      )}
    </>
  );

  return (
    <div style={S.card}>
      {/* Waiting can be dismissed to reach the callback recovery field when a
          phone cannot load the broker's registered redirect address. */}
      <KiteLoginModal
        phase={kiteLogin.phase}
        error={kiteLogin.error}
        onRetry={kiteLogin.open}
        onDismiss={kiteLogin.dismiss}
        loginUrl={kiteLogin.loginUrl}
        onContinue={kiteLogin.waitForLogin}
      />
      <div style={S.title}>KITE LOGIN — {account.label}</div>
      {!account.has_credentials && <div style={S.hint}>Add API key & secret first (below).</div>}

      {/* Connected → compact session controls; the paste-token flow is hidden
          behind "Re-login manually" so it doesn't clutter an active session. */}
      {account.has_credentials && connected && (
        <>
          <div style={{ ...S.hint, marginBottom: 10, lineHeight: 1.6 }}>
            Session active{account.kite_user_id ? ` · ${account.kite_user_id}` : ''}
            {validity ? ` · ${validity}` : ''}.{' '}
            {account.has_refresh_token
              ? <>Kite Engine <strong>auto-recovers</strong> this session from the stored refresh token whenever it lapses — no
                clicking needed. A fresh 2FA login may still be required at Zerodha’s daily ~6 AM IST reset.</>
              : <>Kite didn’t issue a refresh token for this app, so the session can’t be auto-renewed — Zerodha requires a
                fresh 2FA login each day (~6 AM IST). Re-login below when it lapses.</>}
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {account.has_refresh_token && (
              <button
                style={S.btn}
                onClick={() => refresh.mutate({ account_id: account.id })}
                disabled={refresh.isPending}
                title="Renew the access token from the stored refresh token — no re-login needed"
              >
                {refresh.isPending ? 'Refreshing…' : '↻ Refresh session'}
              </button>
            )}
            <button style={account.has_refresh_token ? S.btn : S.btnGreen} onClick={() => setShowRelogin((v) => !v)}>
              {showRelogin ? 'Cancel re-login' : 'Re-login'}
            </button>
            <button style={S.btnRed} onClick={() => logout.mutate()}>Log out</button>
            {refresh.isSuccess && <span style={S.ok}>✓ Renewed</span>}
            {refresh.error && <span style={S.err}>✗ {refresh.error.message}</span>}
          </div>
          {showRelogin && (
            <div style={{ marginTop: 12, paddingTop: 12, borderTop: `1px solid var(--k-border)` }}>
              {loginSteps}
            </div>
          )}
        </>
      )}

      {/* Not connected (or stored token expired) → the full login flow. */}
      {account.has_credentials && !connected && loginSteps}
    </div>
  );
}

function EyeIcon() {
  return <Glyph name="eye" size={14} weight={1.8} />;
}
function EyeOffIcon() {
  return <Glyph name="eye-off" size={14} weight={1.8} />;
}

/** Returns two initials from a label/name string. */
function initials(s: string): string {
  const parts = s.trim().split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  return s.slice(0, 2).toUpperCase();
}

/** The administrator's per-user switch for Kite login and own-credential management. */
function useKiteLoginManagementAccess(enabled = true) {
  return useQuery({queryKey:['kite-login-management-access'],
    queryFn:()=>api.get<{allowed:boolean;reason:string}>('/api/v1/kite/login-management/access'),
    retry:false,enabled});
}

/** Unified broker account card — all controls integrated in one expandable card. */
export function AccountCard({ acc, loginPreference }: { acc: KiteAccount; loginPreference?: { account_id:string|null; revision:number } }) {
  const capabilities = useConfigurationCapabilities();
  const configuration = capabilities.isError ? undefined : capabilities.data;
  const [expanded, setExpanded] = useState(false);
  const loginPermission = useKiteLoginManagementAccess(expanded);
  // One administrator switch per Sterling user: Kite login management lets the
  // owner add, edit and remove their own credentials. The administrator keeps
  // its existing configuration-policy path and never holds Kite logins.
  const isAdministrator = !!configuration?.administrator;
  const canManageOwn = loginPermission.data?.allowed === true;
  const canConfigure = isAdministrator ? configurationAllowed(configuration, 'brokers') : canManageOwn;
  const canUpdate = isAdministrator ? configurationAllowed(configuration, 'brokers', 'update', acc.id) : canManageOwn;
  const canReveal = configurationAllowed(configuration, 'brokers', 'reveal', acc.id);
  const canRemove = canUpdate;
  const qc = useQueryClient();
  const { data: status } = useKiteStatus();
  const kiteLogin = useOpenKiteLogin(acc.id);
  const activate = useActivateKiteAccount();
  const del = useDeleteKiteAccount();
  const test = useTestKiteAccount();
  const update = useUpdateKiteAccount();
  const gen = useGenerateKiteSession();
  const logout = useKiteLogout();
  const refresh = useRefreshKiteSession();
  const confirm = useConfirm();

  const isPreferredLogin=loginPreference?.account_id===acc.id;
  const preferredLogin=useMutation({mutationFn:()=>api.put('/api/v1/kite/login-preference',{
    account_id:acc.id,expected_revision:loginPreference?.revision??0,
  }),onSuccess:()=>void qc.invalidateQueries({queryKey:['kite-accounts']})});
  const [reqToken, setReqToken] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [accountLabel, setAccountLabel] = useState('');
  const [editingKeys, setEditingKeys] = useState(false);
  const [editingLogin, setEditingLogin] = useState(false);
  const [loginUser, setLoginUser] = useState('');
  const [loginPass, setLoginPass] = useState('');
  const [loginPassRepeat, setLoginPassRepeat] = useState('');
  const [loginPassVisible, setLoginPassVisible] = useState(false);
  const [loginError, setLoginError] = useState('');

  // ── Inline API-key reveal (replaces SavedKiteCredentials) ──────────────────
  const [revealed, setRevealed] = useState<Partial<Record<'api_key' | 'api_secret', string>>>({});
  const [revealBusy, setRevealBusy] = useState<string | null>(null);
  const revealGen = useRef(0);

  useEffect(() => {
    if (!expanded) { revealGen.current++; setRevealed({}); return; }
    const hide = () => { revealGen.current++; setRevealed({}); };
    const t = window.setInterval(hide, 30_000);
    window.addEventListener('blur', hide);
    return () => { window.clearInterval(t); window.removeEventListener('blur', hide); };
  }, [expanded, acc.id]);

  // ── Inline saved login credentials (replaces KiteLoginCredentials) ─────────
  const credUrl = `/api/v1/kite/accounts/${encodeURIComponent(acc.id)}/login-credentials`;
  const credKey = ['kite-login-credentials', acc.id];
  const savedCred = useQuery({
    queryKey: credKey,
    queryFn: () => api.get<{ username: string; password_saved: boolean; automatic_login_available: boolean }>(credUrl),
    retry: false,
    enabled: expanded && canConfigure,
  });
  const saveCred = useMutation({
    mutationFn: () => api.put<{ username: string; password_saved: boolean; automatic_login_available: boolean }>(
      credUrl, { username: loginUser, password: loginPass },
    ),
    onSuccess: (data) => {
      qc.setQueryData(credKey, data);
      setEditingLogin(false); setLoginPass(''); setLoginPassRepeat(''); setLoginPassVisible(false);
    },
    onError: () => { setLoginPass(''); setLoginPassRepeat(''); setLoginPassVisible(false); },
  });
  const removeCred = useMutation({
    mutationFn: () => api.delete(credUrl),
    onSuccess: () => {
      qc.setQueryData(credKey, { username: '', password_saved: false, automatic_login_available: false });
      setEditingLogin(false);
    },
  });

  useEffect(() => {
    if (!canReveal) { revealGen.current++; setRevealed({}); }
    if (!canUpdate) {
      setEditingKeys(false); setEditingLogin(false); setApiKey(''); setApiSecret('');
      setLoginUser(''); setLoginPass(''); setLoginPassRepeat('');
    }
  }, [canReveal, canUpdate]);

  const connected = acc.connected && !(status?.account_id === acc.id && status?.connected === false);
  const validity = sessionValidity(
    status?.account_id === acc.id
      ? status?.token_expires_at_ms ?? acc.token_expires_at_ms
      : acc.token_expires_at_ms,
  );
  const cleanLabel = acc.label.replace(/\s*\([^)]*Paper[^)]*\)/i, '').trim() || 'My Kite';
  const statusName = status?.account_id === acc.id ? status?.user_name : null;
  const kiteId = statusName ? status?.kite_user_id ?? acc.kite_user_id : acc.kite_user_id;
  const displayName = statusName || cleanLabel;
  const hasCred = acc.has_credentials;
  const hasAutoLogin = savedCred.data?.automatic_login_available ?? false;

  function closeLoginEditor() {
    setEditingLogin(false);
    setLoginPass('');
    setLoginPassRepeat('');
    setLoginPassVisible(false);
    setLoginError('');
    saveCred.reset();
  }

  function toggleAccountCard() {
    if (expanded) {
      closeLoginEditor();
      setReqToken('');
      setApiKey('');
      setApiSecret('');
      setEditingKeys(false);
      revealGen.current += 1;
      setRevealed({});
    }
    setExpanded(!expanded);
  }

  async function revealKey(field: 'api_key' | 'api_secret') {
    if (revealed[field] !== undefined) {
      setRevealed((prev) => { const n = { ...prev }; delete n[field]; return n; });
      return;
    }
    if (!canReveal) return;
    setRevealBusy(field);
    const g = ++revealGen.current;
    try {
      const saved = await api.post<{ api_key: string; api_secret: string }>(
        `/api/v1/kite/accounts/${encodeURIComponent(acc.id)}/credentials/reveal`, {},
      );
      if (g === revealGen.current) setRevealed((prev) => ({ ...prev, [field]: saved[field] }));
    } catch { /* ignore */ } finally { setRevealBusy(null); }
  }

  return (
    <div className="bac-card bac-compact">

      {/* ── Header (always visible, click to expand) ── */}
      <div
        className="bac-header"
        role="button" tabIndex={0} aria-expanded={expanded}
        aria-label={`Manage ${displayName}`}
        onClick={toggleAccountCard}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleAccountCard(); } }}
      >
        <div className="bac-avatar">{initials(displayName)}</div>
        <div className="bac-header-text">
          <div className="bac-header-name">
            {displayName}
            {acc.is_active && <span className="bac-badge-active">Active</span>}
          </div>
          <div className="bac-header-meta">
            {kiteId && <span>{kiteId}</span>}
            <span className={`bac-status-pill${connected ? ' is-on' : hasCred ? ' is-off' : ' no-keys'}`}>
              {connected ? 'Connected' : hasCred ? 'Offline' : 'No API keys'}
            </span>

          </div>
        </div>
        <Glyph name="chevron-down" className="bac-chevron" size={12} weight={2.5} style={{ transform: expanded ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }} />
      </div>

      {/* ── Expanded body ── */}
      {expanded && (
        <div className="bac-body">

          {/* §1+2 Session + Saved login — unified when connected, separate when offline */}
          <div className="bac-primary">
            {/* Session row — only when connected */}
            {connected && (
              <>
                <div className="bac-sl-row">
                  <span className="bac-sl">Session</span>
                  <div className="bac-row-gap">
                    {acc.has_refresh_token && (
                      <button className="bac-btn" disabled={refresh.isPending} onClick={() => refresh.mutate({ account_id: acc.id })}>
                        {refresh.isPending ? <ButtonLoader color="currentColor" /> : '↻ Refresh'}
                      </button>
                    )}
                    <button className="bac-btn bac-btn-danger" disabled={!acc.is_active || logout.isPending} onClick={() => logout.mutate()}>
                      {logout.isPending ? <ButtonLoader color="currentColor" /> : 'Log out'}
                    </button>
                  </div>
                </div>
                <span className="bac-session-info">
                  <span className="bac-dot-on" aria-hidden="true" />
                  {validity ? `Valid ${validity}` : 'Active'}
                  {acc.has_refresh_token ? ' · auto-renews' : ' · re-login required after 6 AM IST'}
                </span>
                {refresh.isSuccess && <p className="bac-ok">✓ Session renewed</p>}
                {(refresh.error || logout.error) && <p className="bac-err">✗ {(refresh.error || logout.error)?.message}</p>}
                <hr className="bac-divider" />
              </>
            )}

            {/* Always show the section title. Previously a failed/denied
                capabilities query silently removed the entire Saved login
                section and left a blank gap above Manual login. This notice
                never exposes credentials or grants permission. */}
            <div className="bac-sl-row">
              <span className="bac-sl">Saved login</span>
              {canConfigure && canUpdate && !editingLogin && savedCred.data && !savedCred.data.username && (
                <button className="bac-btn bac-btn-ghost" onClick={() => { setLoginUser(''); setLoginPass(''); setLoginPassRepeat(''); setLoginError(''); saveCred.reset(); setEditingLogin(true); }}>+ Add</button>
              )}
            </div>
            {!canConfigure && (
              <div className="bac-muted" role={capabilities.isError ? 'alert' : 'status'} aria-label="Saved login access status">
                {capabilities.isPending
                  ? 'Checking your access to saved Kite login…'
                  : capabilities.isError
                    ? 'Could not check saved login permissions. Your saved login has not been removed.'
                    : !configuration?.active
                      ? 'Saved login is unavailable because this Sterling user is not active.'
                      : 'Saved login is unavailable. Ask your administrator to turn on Kite login for your Sterling account.'}
                {capabilities.isError && <button type="button" className="bac-btn bac-btn-ghost"
                  onClick={() => void capabilities.refetch()}>Retry access check</button>}
              </div>
            )}
            {canConfigure && <>
            {savedCred.isLoading && <p className="bac-muted">Loading…</p>}
            {savedCred.error && <p className="bac-err">✗ {savedCred.error.message}</p>}
            {savedCred.data?.username && !editingLogin && (
              <div className="bac-cred-row">
                <div>
                  <strong>{savedCred.data.username}</strong>
                  <span className="bac-caption">{savedCred.data.password_saved ? 'Password saved' : 'No password set'}</span>
                </div>
                {canUpdate && <div className="bac-row-gap">
                  <button className="bac-btn" onClick={() => { setLoginUser(savedCred.data!.username); setLoginPass(''); setLoginPassRepeat(''); setLoginError(''); saveCred.reset(); setEditingLogin(true); }}>Edit login</button>
                  <details className="bac-more">
                    <summary aria-label="More saved login actions">···</summary>
                    <button type="button" onClick={async () => {
                      const ok = await confirm({
                        title: 'Remove saved login?',
                        body: 'Your stored Kite username and password will be deleted. Your current broker session stays connected.',
                        confirmLabel: 'Remove',
                        danger: true,
                      });
                      if (ok) removeCred.mutate();
                    }}>Remove saved login</button>
                  </details>
                </div>}
              </div>
            )}
            {!canUpdate && savedCred.data && (
              <p className="bac-muted">Saved login is read-only. Ask your administrator to turn on Kite login for your Sterling account.</p>
            )}
            {canUpdate && editingLogin && (
              <form className="bac-form" onSubmit={(e) => { e.preventDefault(); if (loginPass !== loginPassRepeat) { setLoginError('Passwords do not match.'); return; } setLoginError(''); saveCred.mutate(); }}>
                <label className="bac-label">Kite user ID
                  <input className="bac-input" required disabled={saveCred.isPending} maxLength={64} autoComplete="off" value={loginUser} onChange={(e) => setLoginUser(e.target.value)} />
                </label>
                <label className="bac-label">
                  {savedCred.data?.password_saved ? 'New password (blank = keep)' : 'Password'}
                  <div className="bac-input-row">
                    <input className="bac-input" type={loginPassVisible ? 'text' : 'password'} disabled={saveCred.isPending} maxLength={512} required={!savedCred.data?.password_saved} autoComplete="new-password" value={loginPass} onChange={(e) => setLoginPass(e.target.value)} />
                    <button type="button" className="bac-btn bac-btn-icon" aria-label={loginPassVisible ? 'Hide password' : 'Show password'} onClick={() => setLoginPassVisible((v) => !v)}>
                      {loginPassVisible ? <EyeOffIcon /> : <EyeIcon />}
                    </button>
                  </div>
                </label>
                <label className="bac-label">Repeat password
                  <input className="bac-input" type="password" disabled={saveCred.isPending} maxLength={512} autoComplete="new-password" value={loginPassRepeat} onChange={(e) => setLoginPassRepeat(e.target.value)} />
                </label>
                {(loginError || saveCred.error) && <p className="bac-err">✗ {loginError || saveCred.error?.message}</p>}
                <div className="bac-row-gap">
                  <button type="submit" className="bac-btn bac-btn-primary" disabled={saveCred.isPending}>{saveCred.isPending ? 'Saving…' : 'Save login'}</button>
                  <button type="button" className="bac-btn" onClick={closeLoginEditor}>Cancel</button>
                </div>
              </form>
            )}
            </>}
            {!editingLogin && hasAutoLogin && hasCred && (
              <KiteAssistedLogin accountId={acc.id} hideSelectorHeading onManualLogin={kiteLogin.open}
                loginAllowed={loginPermission.data?.allowed === true}
                loginAccessLoading={loginPermission.isLoading}
                loginAccessError={loginPermission.isError}
                onRetryLoginAccess={()=>void loginPermission.refetch()} />
            )}
          </div>

          {/* Manual sign-in is an alternative, not a competing primary section. */}
          {hasCred && (
            <details className="bac-manual-alternative">
              <summary>Use manual login instead</summary>
              <div className="bac-manual-content">
                <button type="button" className="bac-btn bac-btn-secondary" disabled={kiteLogin.opening} onClick={kiteLogin.open}>
                  {kiteLogin.opening ? 'Opening…' : 'Open Kite ↗'}
                </button>
                {kiteLogin.error && <p role="alert" className="bac-err">{kiteLogin.error}</p>}
                {kiteLogin.loginUrl && (kiteLogin.phase === 'failed' || kiteLogin.phase === 'waiting') && (
                  <KiteLoginLinkFallback url={kiteLogin.loginUrl} onContinue={kiteLogin.waitForLogin} />
                )}
              </div>
            </details>
          )}

          {/* Advanced controls stay available without filling the primary view. */}
          <details className="bac-advanced" data-testid="broker-advanced" onToggle={(event) => {
            if (event.target !== event.currentTarget || event.currentTarget.open) return;
            setReqToken('');
            setApiKey(''); setApiSecret('');
            setEditingKeys(false);
            revealGen.current += 1;
            setRevealed({});
          }}>
            <summary>Advanced options</summary>
            <div className="bac-advanced-content">
              {hasCred && <details className="bac-disclosure bac-recovery-options">
                <summary>Recovery &amp; redirect URL</summary>
                <div className="bac-disclosure-body">
                  <AutoConnectHint redirectUri={kiteLogin.redirectUri} />
                  <label className="bac-label">Callback URL or request_token
                    <div className="bac-input-row">
                      <input className="bac-input" value={reqToken}
                        placeholder="Full callback URL or request_token"
                        autoCapitalize="none" autoCorrect="off" spellCheck={false}
                        onChange={(e) => setReqToken(e.target.value)}
                        onKeyDown={(e) => { if (e.key === 'Enter' && reqToken.trim() && !gen.isPending) gen.mutate({ request_token: reqToken.trim(), account_id: acc.id }, { onSuccess: () => setReqToken('') }); }}
                      />
                      <button className="bac-btn bac-btn-secondary" type="button" disabled={!reqToken.trim() || gen.isPending}
                        onClick={() => gen.mutate({ request_token: reqToken.trim(), account_id: acc.id }, { onSuccess: () => setReqToken('') })}>
                        {gen.isPending ? <ButtonLoader /> : 'Connect'}
                      </button>
                    </div>
                  </label>
                  {gen.isSuccess && <p className="bac-ok">✓ Connected{gen.data?.user_name ? ` — ${gen.data.user_name}` : ''}</p>}
                  {gen.error && <p role="alert" className="bac-err">✗ {gen.error.message}
                    {kiteErrorHelp(gen.error.message) && <> · <span className="bac-hint">{kiteErrorHelp(gen.error.message)}</span></>}
                  </p>}
                </div>
              </details>}
          {/* §4 API Keys — collapsed behind disclosure */}
          {canConfigure && <div className="bac-advanced-keys">
            <details className="bac-disclosure">
              <summary>API keys</summary>
              <div className="bac-disclosure-body">
                {canUpdate && <div className="bac-advanced-toolbar">
                  {!editingKeys ? (
                    <button className="bac-btn bac-btn-ghost" type="button" onClick={() => {
                      setAccountLabel(cleanLabel); setApiKey(''); setApiSecret(''); update.reset(); setEditingKeys(true);
                    }}>Edit API keys</button>
                  ) : (
                    <button className="bac-btn bac-btn-ghost" type="button" onClick={() => {
                      setEditingKeys(false); setApiKey(''); setApiSecret(''); update.reset();
                    }}>Cancel API key edit</button>
                  )}
                </div>}
                <div className="bac-key-grid">
                  {(['api_key', 'api_secret'] as const).map((field) => {
                    const label = field === 'api_key' ? 'API key' : 'API secret';
                    const isRevealed = revealed[field] !== undefined;
                    return (
                      <div key={field} className="bac-key-row">
                        <span className="bac-key-label">{label}</span>
                        <input className="bac-input bac-input-mono" readOnly aria-label={`Saved ${label}`}
                          value={isRevealed ? (revealed[field] ?? '') : hasCred ? '•••••••••••' : ''}
                          placeholder={hasCred ? '' : 'Not configured'} autoComplete="off" spellCheck={false}
                        />
                        {canReveal && <button type="button" className="bac-btn bac-btn-icon"
                          aria-label={`${isRevealed ? 'Hide' : 'Reveal'} ${label}`}
                          aria-pressed={isRevealed}
                          disabled={!hasCred || revealBusy !== null}
                          onClick={() => void revealKey(field)}>
                          {isRevealed ? <EyeOffIcon /> : <EyeIcon />}
                        </button>}
                      </div>
                    );
                  })}
                </div>
                <p className="bac-hint">Saved secrets stay masked. Replacement never retrieves the old value.</p>
                {canUpdate && editingKeys && (
                  <div className="bac-form" style={{ marginTop: 10 }}>
                    <label className="bac-label">Account label
                      <input className="bac-input" placeholder="e.g. Main Kite" value={accountLabel} autoComplete="off" onChange={(e) => setAccountLabel(e.target.value)} />
                    </label>
                    <label className="bac-label">New API key <span className="bac-muted">(blank = keep)</span>
                      <input className="bac-input bac-input-mono" placeholder="Paste new API key" value={apiKey} autoComplete="off" onChange={(e) => setApiKey(e.target.value)} />
                    </label>
                    <label className="bac-label">New API secret <span className="bac-muted">(blank = keep)</span>
                      <input className="bac-input bac-input-mono" type="password" placeholder="Paste new API secret" value={apiSecret} autoComplete="new-password" onChange={(e) => setApiSecret(e.target.value)} />
                    </label>
                    {update.error && <p className="bac-err">✗ {update.error.message}</p>}
                    {update.isSuccess && <p className="bac-ok">✓ Saved</p>}
                    <button
                      className="bac-btn bac-btn-primary"
                      style={{ justifySelf: 'start' }}
                      disabled={update.isPending}
                      onClick={() => update.mutate(
                        {
                          id: acc.id,
                          ...(accountLabel.trim() ? { label: accountLabel.trim() } : {}),
                          ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
                          ...(apiSecret.trim() ? { api_secret: apiSecret.trim() } : {}),
                        },
                        { onSuccess: () => { setEditingKeys(false); setApiKey(''); setApiSecret(''); } },
                      )}>
                      {update.isPending ? 'Saving…' : 'Save changes'}
                    </button>
                  </div>
                )}
              </div>
            </details>
          </div>}


          {loginPreference && <section className="kite-account-preferred" aria-label="Preferred sign-in profile">
            <div><strong>{isPreferredLogin ? 'Preferred sign-in' : 'Use for future sign-ins'}</strong>
              <p>This preference affects your login choice only. It does not switch the account used for live trading or change existing positions.</p></div>
            {isPreferredLogin ? <span className="kite-account-preferred__status">Preferred</span> :
              <button className="bac-btn" type="button" disabled={!loginPermission.data?.allowed || preferredLogin.isPending}
                onClick={()=>preferredLogin.mutate()}>{preferredLogin.isPending?'Saving…':'Make preferred'}</button>}
            {!isPreferredLogin && loginPermission.data && !loginPermission.data.allowed &&
              <p className="kite-account-preferred__notice">Your administrator must approve Kite login management before you can change your preferred sign-in or active broker account. Existing positions and protective exits remain governed by separate safety controls.</p>}
            {preferredLogin.error&&<p role="alert">{preferredLogin.error.message}</p>}
            {loginPermission.isError && <div role="alert" className="kite-account-preferred__notice">
              <p>Could not verify your Kite login permission. Account switching and login preferences remain unavailable until access can be checked.</p>
              <button className="bac-btn" type="button" onClick={()=>void loginPermission.refetch()}>Retry login access check</button>
            </div>}
          </section>}
          {/* ── Footer: utility actions ── */}
          <div className="bac-footer">
            <div className="bac-row-gap">
              {!acc.is_active && (
                <button className="bac-btn" type="button"
                  disabled={Boolean(loginPreference) && (!loginPermission.data?.allowed || loginPermission.isLoading || activate.isPending)}
                  title={loginPreference && loginPermission.isError ? 'Cannot verify Kite login permission. Retry the access check.'
                    : loginPreference && loginPermission.isLoading ? 'Checking Kite login permission'
                    : loginPreference && loginPermission.data && !loginPermission.data.allowed
                      ? 'Administrator approval required to change the active broker account'
                      : 'Switch active execution account after broker safety checks'}
                  onClick={() => activate.mutate(acc.id)}>Set as active</button>
              )}
              <button className="bac-btn" disabled={test.isPending} onClick={() => test.mutate(acc.id)}>
                {test.isPending ? 'Checking…' : 'Check session'}
              </button>
              {test.data && (
                <span className={test.data.connected ? 'bac-ok' : 'bac-err'}>
                  {test.data.connected ? '✓ OK' : `✗ ${test.data.message ?? test.data.error}`}
                </span>
              )}
            </div>
            {canRemove && <button
              className="bac-btn bac-btn-danger bac-btn-ghost"
              onClick={async () => {
                const ok = await confirm({
                  title: `Remove “${cleanLabel}”?`,
                  body: 'The API keys and all saved credentials for this account will be permanently deleted.',
                  confirmLabel: 'Remove account',
                  danger: true,
                });
                if (ok) del.mutate(acc.id);
              }}>
              Remove
            </button>}
          </div>

            </div>
          </details>

        </div>
      )}
    </div>
  );
}

/** A Sterling user may add Kite credentials only while the administrator's switch is on. */
function OwnAddAccount() {
  const access = useKiteLoginManagementAccess();
  if (access.data?.allowed !== true) return null;
  return <AddAccount />;
}

function AddAccount() {
  const add = useAddKiteAccount();
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState('My Kite');
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');

  const submitAdd = () => {
    if (add.isPending || !apiKey.trim() || !apiSecret.trim()) return;
    add.mutate(
      { label, api_key: apiKey.trim(), api_secret: apiSecret.trim() },
      { onSuccess: () => { setOpen(false); setApiKey(''); setApiSecret(''); } }
    );
  };

  if (!open) return <button className="account-add" style={S.btn} onClick={() => setOpen(true)}>+ Add broker account</button>;
  return (
    <div style={S.card}>
      <div style={S.title}>ADD KITE ACCOUNT</div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div>
          <label style={S.label}>LABEL</label>
          <input
            style={S.input}
            aria-label="Account label"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') submitAdd(); }}
          />
        </div>
        <div>
          <label style={S.label}>API KEY</label>
          <input
            style={S.input}
            aria-label="API key"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') submitAdd(); }}
            placeholder="Kite Connect API key"
            autoComplete="off"
          />
        </div>
        <div>
          <label style={S.label}>API SECRET</label>
          <input
            style={S.input}
            aria-label="API secret"
            type="password"
            value={apiSecret}
            onChange={(e) => setApiSecret(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') submitAdd(); }}
            placeholder="Kite Connect API secret"
            autoComplete="new-password"
          />
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button style={S.btnGreen} disabled={add.isPending || !apiKey.trim() || !apiSecret.trim()} onClick={submitAdd}>
            {add.isPending ? 'ADDING…' : 'ADD'}
          </button>
          <button style={S.btn} onClick={() => setOpen(false)}>CANCEL</button>
        </div>
        {add.error && <div style={S.err}>✗ {add.error.message}</div>}
      </div>
    </div>
  );
}

function MarginCalc() {
  const orderMargin = useKiteOrderMargins();
  const basketMargin = useKiteBasketMargins();
  const orderCharges = useKiteOrderCharges();
  const [json, setJson] = useState('[{"exchange":"NSE","tradingsymbol":"INFY","transaction_type":"BUY","quantity":1,"order_type":"MARKET","product":"MIS"}]');
  const [method, setMethod] = useState<'order' | 'basket' | 'charges'>('order');
  const [considerPos, setConsiderPos] = useState(false);
  const [latched, setLatched] = useState<any>(null);

  const calculate = () => {
    try {
      const parsed = JSON.parse(json);
      if (method === 'order') orderMargin.mutate(parsed, { onSuccess: setLatched });
      else if (method === 'basket') basketMargin.mutate({ orders: parsed, consider_positions: considerPos }, { onSuccess: setLatched });
      else if (method === 'charges') orderCharges.mutate(parsed, { onSuccess: setLatched });
    } catch {
      alert('Invalid JSON');
    }
  };

  const busy = orderMargin.isPending || basketMargin.isPending || orderCharges.isPending;

  return (
    <div style={S.card}>
      <div style={S.title}>MARGIN & CHARGES CALCULATOR</div>
      <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
        {(['order', 'basket', 'charges'] as const).map((m) => (
          <button key={m} style={method === m ? S.btnGreen : S.btn} onClick={() => { setMethod(m); setLatched(null); }}>
            {m.toUpperCase()}
          </button>
        ))}
      </div>
      <textarea
        style={{ ...S.input, minHeight: 70, fontFamily: 'monospace', fontSize: 11, padding: 8 }}
        value={json}
        onChange={(e) => setJson(e.target.value)}
      />
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 8 }}>
        {method === 'basket' && (
          <label style={{ ...S.label, display: 'flex', gap: 6, alignItems: 'center', cursor: 'pointer' }}>
            <input type="checkbox" checked={considerPos} onChange={(e) => setConsiderPos(e.target.checked)} /> Consider positions
          </label>
        )}
        <button style={S.btnGreen} onClick={calculate} disabled={busy}>
          {busy ? <ButtonLoader /> : 'CALCULATE'}
        </button>
      </div>
      {latched && (
        <pre style={{ background: 'var(--k-surface-4)', padding: 8, borderRadius: 5, fontSize: 11, overflow: 'auto', maxHeight: 200, marginTop: 8 }}>
          {JSON.stringify(latched, null, 2)}
        </pre>
      )}
    </div>
  );
}

function Ticker() {
  const { data: ts } = useKiteTickerStatus(true);
  const sub = useKiteTickerSubscribe();
  const unsub = useKiteTickerUnsubscribe();
  const [tokens, setTokens] = useState('');
  const [mode, setMode] = useState('quote');

  const submitSubscribe = () => {
    if (sub.isPending) return;
    sub.mutate({
      instrument_tokens: tokens.split(',').map(Number).filter((n) => !isNaN(n)),
      mode,
    });
  };

  return (
    <div style={S.card}>
      <div style={S.title}>WEBSOCKET TICKER</div>
      {ts && (
        <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginBottom: 10 }}>
          <div><span style={S.label}>State</span><span style={{ color: ts.connected ? 'var(--k-green)' : ts.active ? 'var(--k-amber-2)' : 'var(--k-red-strong)', fontWeight: 700 }}>{ts.active ? (ts.connected ? 'Connected' : 'Connecting…') : 'Off'}</span></div>
          <div><span style={S.label}>Subscribed</span><span style={{ color: 'var(--k-text)' }}>{ts.subscribed?.length ?? 0} tokens</span></div>
          <div><span style={S.label}>Ticks</span><span style={{ color: 'var(--k-text)' }}>{ts.tick_count?.toLocaleString('en-IN') ?? 0}</span></div>
        </div>
      )}
      <div style={{ display: 'flex', gap: 8, alignItems: 'flex-end', flexWrap: 'wrap' }}>
        <div>
          <label style={S.label}>Tokens (comma-separated)</label>
          <input
            style={{ ...S.input, width: 260 }}
            value={tokens}
            onChange={(e) => setTokens(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') submitSubscribe(); }}
            placeholder="408065, 356865, 1270529"
          />
        </div>
        <div>
          <label style={S.label}>Mode</label>
          <select style={S.input} value={mode} onChange={(e) => setMode(e.target.value)}>
            {['ltp', 'quote', 'full'].map((m) => <option key={m}>{m}</option>)}
          </select>
        </div>
        <button
          style={S.btnGreen}
          onClick={submitSubscribe}
          disabled={sub.isPending}
        >SUBSCRIBE</button>
        <button
          style={S.btnRed}
          onClick={() => unsub.mutate({
            instrument_tokens: tokens.split(',').map(Number).filter((n) => !isNaN(n)),
          })}
          disabled={unsub.isPending}
        >UNSUBSCRIBE</button>
      </div>
      {sub.isSuccess && <div style={S.ok}>✓ Subscribed {sub.data?.count ?? sub.data?.subscribed?.length ?? '—'} tokens</div>}
      {sub.error && <div style={S.err}>✗ {sub.error.message}</div>}
      {unsub.isSuccess && <div style={S.ok}>✓ Unsubscribed</div>}
      {unsub.error && <div style={S.err}>✗ {unsub.error.message}</div>}
    </div>
  );
}

// ── Settings hub ─────────────────────────────────────────────────────────────
// Connect used to contain another horizontal tab bar, while display, exchange,
// Telegram and engine controls were injected above/between those tabs. A stable
// category rail gives every setting one predictable home and keeps each page calm.
//
// The rail is now grouped by what a setting decides, rather than by which
// component happened to own it. The three trading groups follow the order a
// user actually thinks in: am I live and who places the order → what do we
// scan → how is the trade handled. Each signal engine then keeps only the
// settings that exist because of that engine's own indicator.
type ConnectSection = SectionId;

type SectionDef = { id: ConnectSection; label: string; eyebrow: string; group: string };

const SECTION_ICONS: Record<ConnectSection, React.ReactNode> = {
  account: <Icons.Settings />,
  users: <Icons.Settings />,
  truedata: <Icons.Pulse />,
  github: <Icons.Settings />,
  diagnostics: <Icons.Reload />,
  mode: <Icons.Sliders />,
  manualRules: <Icons.Filter />,
  autoRules: <Icons.Pulse />,
  engine: <Icons.Chart />,
  sectorRs: <Icons.Chart />,
  niftyRegime: <Icons.Chart />,
  gammaMove: <Icons.Pulse />,
  snapback: <Icons.Chart />,
  apex: <Icons.Pulse />,
  stepup: <Icons.Chart />,
  vector: <Icons.Chart />,
  emaTrend: <Icons.Chart />,
  priceRules: <Icons.Chart />,
  archived: <Icons.Basket />,
  markets: <Icons.Basket />,
  notifications: <Icons.Bell />,
  experience: <Icons.Settings />,
  featureVersions: <Icons.Chart />,
  push: <Icons.Settings />,
  alertChannels: <Icons.Bell />,
  feedTest: <Icons.Settings />,
  dataLake: <Icons.Settings />,
};

const SECTION_DEFS: (SectionDef & { pageDescription: string })[] = [
  { id: 'account', label: 'Broker accounts', eyebrow: 'Sterling users & linked brokers', group: 'Connection',
    pageDescription: 'Manage app users and broker sign-in.' },
  { id: 'github', label: 'GitHub', eyebrow: 'Repository connection', group: 'Connection', pageDescription: 'View the GitHub connection managed by your administrator. No separate GitHub sign-in is needed.' },
  { id: 'truedata', label: 'TrueData Feed', eyebrow: 'Market data connection', group: 'Connection',
    pageDescription: 'TrueData credentials for historical and live market data.' },
  { id: 'diagnostics', label: 'Feed & API Checklist', eyebrow: 'Kite & TrueData health', group: 'Connection',
    pageDescription: 'Connectivity, Zerodha Kite API and TrueData feed health.' },
  { id: 'feedTest', label: 'Test data feeds', eyebrow: 'Search & verify quotes', group: 'Connection', pageDescription: 'Test provider data without changing your feed or sending an order.' },
  { id: 'mode', label: 'Trading Config', eyebrow: 'Execution, options & engines', group: 'Trading',
    pageDescription: 'Live status, safeguards, ALGO arming, strike profile, spread limits and engines.' },
  { id: 'manualRules', label: 'Manual Trade', eyebrow: 'Orders you place', group: 'Trading',
    pageDescription: 'What happens after you place an order.' },
  { id: 'autoRules', label: 'Algo Trade', eyebrow: 'Orders the algo places', group: 'Trading',
    pageDescription: 'What happens when the algo places an order.' },
  { id: 'engine', label: 'SuperTrend', eyebrow: 'Scan, entry & exit', group: 'Signal engines',
    pageDescription: 'Scan, entry and exit for the SuperTrend engine.' },
  { id: 'sectorRs', label: 'Sector RS', eyebrow: 'Nifty 30m RS · Top 3 sectors & LTP gate', group: 'Signal engines',
    pageDescription: 'Top-down Nifty 30m relative strength ranking across 6 sectors, Top-3 constituent gainers/losers, 30m/15m S/R levels, and consolidated LTP proximity selection.' },
  { id: 'niftyRegime', label: 'Nifty Regime', eyebrow: 'Read-only · Black-76 & 4 playbooks', group: 'Signal engines',
    pageDescription: 'Nifty 50 Options Regime Strategy desk with 30 Dec 2026 baseline, Black-76 pricing, 4 playbooks, 20-concept field guide, and STERLING_SIGNAL/v1 JSON.' },
  { id: 'gammaMove', label: 'Gamma Unwind', eyebrow: 'Zones, E2, E1 & gates', group: 'Signal engines',
    pageDescription: 'Daily zones, HOI-1 watchlists, 5-minute E2, E1 breakout and four-gate tiering.' },
  { id: 'snapback', label: 'Snapback', eyebrow: 'Stretched-breakout fade', group: 'Signal engines',
    pageDescription: 'Daily and intraday Snapback scans, history and replay.' },
  { id: 'emaTrend', label: 'EMA Trend', eyebrow: '10/21 EMA · ST10,3', group: 'Signal engines', pageDescription: 'Original Daily/Weekly EMA strategy, partial exits and add-backs. Practice only.' },
  { id: 'apex', label: 'APEX', eyebrow: 'Stock-option momentum', group: 'Signal engines',
    pageDescription: 'Quote-only signals, scanner diagnostics and account preferences.' },
  { id: 'stepup', label: 'StepUp Next', eyebrow: 'Universe & research', group: 'Signal engines', pageDescription: 'Account-specific universe, classification, runtime and research.' },
  { id: 'vector', label: 'VECTOR', eyebrow: 'Research & readiness', group: 'Signal engines', pageDescription: 'VECTOR research observations and publication readiness.' },
  { id: 'priceRules', label: 'Price Rules', eyebrow: 'Manual & one-shot entries', group: 'Signal engines',
    pageDescription: 'Exact option contracts, individually armed price conditions and owned exits.' },
  { id: 'archived', label: 'Archived', eyebrow: 'Optional strategies & tools', group: 'Signal engines',
    pageDescription: 'Enable or disable archived strategies and tools (Astrology, Backtest, Data) for your account.' },
  { id: 'markets', label: 'Markets & Tools', eyebrow: 'Funds & live data', group: 'Platform',
    pageDescription: 'Exchanges, funds, charges and live ticker tools.' },
  { id: 'notifications', label: 'Notifications', eyebrow: 'Kite Telegram alerts', group: 'Platform',
    pageDescription: 'Kite signal destinations and Telegram alerts.' },
  { id: 'alertChannels', label: 'Alert channels', eyebrow: 'Telegram, push, email, chat & more', group: 'Platform',
    pageDescription: 'Where Sterling alerts go, which severities each channel gets, and a test button for each.' },
  { id: 'push', label: 'Push notifications', eyebrow: 'Mobile & browser alerts', group: 'Platform', pageDescription: 'Devices, permissions, quiet hours and notification categories.' },
  { id: 'experience', label: 'Experience', eyebrow: 'Themes, fonts & motion', group: 'Platform',
    pageDescription: 'Themes, typography, backgrounds, motion and workspace preferences.' },
  { id: 'featureVersions', label: 'Feature Versions', eyebrow: 'PCR version', group: 'Platform', pageDescription: 'Choose Default PCR or Extended PCR.' },
  { id: 'dataLake', label: 'Offline Data', eyebrow: 'Where history is stored', group: 'Platform',
    pageDescription: 'Where downloaded market history is stored, and how to fetch more.' },
];

const RELEASE_SECTION_IDS = new Set<ConnectSection>(
  SECTION_DEFS.map((section) => section.id),
);

function releaseSection(value: string | null): ConnectSection | null {
  const resolved = value === 'users' ? 'account' : resolveSectionId(value);
  return resolved && RELEASE_SECTION_IDS.has(resolved) ? resolved : null;
}

function readInitialSection(): ConnectSection {
  return releaseSection(sessionStorage.getItem('sterling.page.connectSection'))
    ?? releaseSection(localStorage.getItem('kite_connect_tab'))
    ?? 'account';
}

function StatusPill({ tone, children }: { tone: 'good' | 'warn' | 'quiet'; children: React.ReactNode }) {
  const color = tone === 'good' ? 'var(--k-green-deep)' : tone === 'warn' ? 'var(--k-warn)' : 'var(--k-ink-5)';
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--k-ink-4)', padding: '3px 0', fontSize: 10.5, fontWeight: 650, whiteSpace: 'nowrap' }}>
      <span style={{ width: 6, height: 6, borderRadius: 3, background: color }} />{children}
    </span>
  );
}

function SectionHeading({ title, description }: { title: string; description: string }) {
  return (
    <div style={{ marginBottom: 18 }}>
      <h2 style={{ margin: 0, color: 'var(--k-ink-1)', fontSize: 19, fontWeight: 750, letterSpacing: '-.02em' }}>{title}</h2>

    </div>
  );
}

export function ConnectPane() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const stellar = useStellarTheme();
  const capabilities = useConfigurationCapabilities();
  const configuration = capabilities.isError ? undefined : capabilities.data;
  const brokerSettings = configurationAllowed(configuration, 'brokers');
  const telegramSettings = configurationAllowed(configuration, 'telegram');
  const integrationSettings = configurationAllowed(configuration, 'integrations');
  // Notifications is open to every user: they see which chat the administrator linked.
  const visibleSections = SECTION_DEFS.filter(item =>
    (!['truedata','github'].includes(item.id) || integrationSettings)&&(!studio||!['archived','vector'].includes(item.id)));
  const accountsQuery = useKiteAccounts();
  const { data, isLoading } = accountsQuery;
  const { data: kiteStatus } = useKiteStatus();
  // The Simulation view cannot touch the broker session, accounts, alerts or the live loss limit.
  const sim = useIsSimulation();
  const preferenceSync = usePreferenceSync();
  const active = data?.accounts.find((account) => account.is_active);
  const apiConnected = kiteStatus?.account_id && active && kiteStatus.account_id === active.id
    ? !!kiteStatus.connected
    : !!active?.connected;
  const connected = apiConnected;
  const liveTools = connected;
  const [section, setSection] = useState<ConnectSection>(readInitialSection);
  const [experienceView,setExperienceView]=useState<ArcPreferenceView>('appearance');
  useEffect(() => {
    if (['truedata','github'].includes(section) && !integrationSettings) setSection('account');
  }, [section, integrationSettings]);
  const page = SECTION_DEFS.find((s) => s.id === section) ?? SECTION_DEFS[0];
  const displayPageLabel=studio&&section==='experience'?(ARC_PREFERENCE_VIEWS.find(view=>view.id===experienceView)?.title||'Appearance'):page.label;
  useArcPageTitle('connect',studio&&section==='experience'?displayPageLabel:({gammaMove:'Gamma Unwind settings',snapback:'Snapback settings',emaTrend:'EMA Trend settings',engine:'SuperTrend settings',niftyRegime:'Nifty Regime desk',apex:'APEX settings',stepup:'StepUp settings',mode:'Trading config',manualRules:'Manual rules',autoRules:'Algorithm rules'} as Record<string,string>)[section]||page.label);
  const mainRef = React.useRef<HTMLDivElement>(null);

  const select = (next: ConnectSection) => {
    if (!RELEASE_SECTION_IDS.has(next)) return;
    // Only ONE section is mounted at a time, so navigating away unmounts the panel
    // and takes its unapplied draft with it — silently. That cost nothing while
    // every control wrote through immediately, but these pages are draft-and-Apply
    // now, so a click on the rail can discard a page of edits the user believes
    // are still pending.
    const draftBarEl = next !== section && hasUnsavedDraft()
      ? document.getElementById('settings-draft-bar') : null;
    // A panel can report a draft without any bar on screen (it scrolled away or
    // never rendered one). Refusing the click then looks like a dead rail, so
    // ask instead.
    if (next !== section && hasUnsavedDraft() && !draftBarEl
        && window.confirm('Discard unsaved settings changes and switch section?')) {
      resetDraftGuard();
    } else if (next !== section && hasUnsavedDraft()) {
      window.dispatchEvent(new CustomEvent('sterling-highlight-draft-bar'));
      if (draftBarEl) {
        if (typeof draftBarEl.scrollIntoView === 'function') {
          try {
            draftBarEl.scrollIntoView({ behavior: 'smooth', block: 'end' });
          } catch {
            // JSDOM environment fallback
          }
        }
        const applyBtn = draftBarEl.querySelector('button');
        if (applyBtn && typeof applyBtn.focus === 'function') {
          applyBtn.focus();
        }
      }
      return;
    }
    setSection(next);
    sessionStorage.setItem('sterling.page.connectSection', next);
  };

  React.useEffect(() => {
    const onOpen = (event: Event) => {
      const next = releaseSection((event as CustomEvent<string>).detail);
      if (next) select(next);
    };
    const onScrollToDraft = () => {
      const draftBarEl = document.getElementById('settings-draft-bar');
      if (draftBarEl && typeof draftBarEl.scrollIntoView === 'function') {
        try {
          draftBarEl.scrollIntoView({ behavior: 'smooth', block: 'end' });
        } catch {
          // JSDOM environment fallback
        }
      }
    };
    window.addEventListener('kite-connect-section', onOpen);
    window.addEventListener('kite-scroll-to-draft-bar', onScrollToDraft);
    return () => {
      window.removeEventListener('kite-connect-section', onOpen);
      window.removeEventListener('kite-scroll-to-draft-bar', onScrollToDraft);
    };
  }, [section]);

  if(studio&&['archived','vector'].includes(section))return <section aria-label="Excluded Studio destination"><h2>This destination is excluded from Studio</h2><p>Switch to Current to use the existing interface.</p><EditionPicker/></section>;
  return (
    <div className={`kite-settings-hub${stellar ? ' st-settings-page' : ''}`} style={{
      width: '100%', height: '100%', minHeight: '100%', boxSizing: 'border-box',
      padding: 0, background: 'var(--k-bg)', display: 'flex', flexDirection: 'column',
      overflow: 'hidden',
    }}>
      {!studio && <header className="settings-page-header">{stellar ? <div><p className="st-eyebrow">{page.group}</p><h2>{page.label}</h2><p>{page.pageDescription}</p></div> : <h1>{page.label}</h1>}</header>}

      <label className="mobile-settings-picker"><span className="su-section-select-label">Settings section</span>
        <select aria-label="Settings section" value={studio&&section==='experience'?`experience:${experienceView}`:section} onChange={event => {const next=event.target.value;if(studio&&next.startsWith('experience:')){select('experience');setExperienceView(next.slice(11) as ArcPreferenceView);}else {if(next==='experience')setExperienceView('appearance');select(next as ConnectSection);}}}>
          {visibleSections.map(item => <React.Fragment key={item.id}><option value={item.id}>{item.group} · {item.label}</option>{studio&&item.id==='experience'&&ARC_PREFERENCE_VIEWS.map(view=><option key={view.id} value={`experience:${view.id}`}>{view.title}</option>)}</React.Fragment>)}
        </select>
      </label>
      <div className="kite-settings-layout" style={{
        flex: 1, minHeight: 0, width: '100%',
        display: 'grid', gridTemplateColumns: '220px minmax(0, 1fr)', gap: 0, alignItems: 'stretch',
      }}>
        <nav className="st-settings-navigation" aria-label="Kite settings sections" style={{
          background: 'var(--k-bg)', borderRight: '1px solid var(--k-border)', padding: '10px 8px 16px',
          overflowY: 'auto', minHeight: 0,
        }}>
          {visibleSections.map((item, index) => {
            const selected = item.id === section;
            const startsGroup = index === 0 || visibleSections[index - 1].group !== item.group;
            return (
              <React.Fragment key={item.id}>
                {startsGroup && (
                  <div className="kite-rail-group" style={{
                    padding: '10px 11px 4px', color: 'var(--k-ink-5)', fontSize: 9,
                    fontWeight: 750, letterSpacing: .8, textTransform: 'uppercase',
                  }}>
                    {item.group}
                  </div>
                )}
                <button type="button" aria-current={selected ? 'page' : undefined} onClick={() => select(item.id)} style={{
                  width: '100%', minHeight: 46, border: 'none', borderLeft: `3px solid ${selected ? 'var(--k-brand)' : 'transparent'}`,
                  borderRadius: 7, background: selected ? 'var(--k-surface-warm)' : 'transparent',
                  display: 'flex', alignItems: 'center', gap: 10,
                  padding: '7px 10px', textAlign: 'left', cursor: 'pointer', fontFamily: 'inherit', marginBottom: 1,
                }}>
                  <span aria-hidden style={{
                    width: 28, height: 28, borderRadius: 7, flexShrink: 0,
                    display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                    background: selected ? 'var(--k-tint-warm-2)' : 'var(--k-surface-6)',
                    color: selected ? 'var(--k-brand)' : 'var(--k-ink-5)',
                  }}>
                    {SECTION_ICONS[item.id]}
                  </span>
                  <span style={{ minWidth: 0 }}>
                    <span style={{ display: 'block', color: 'var(--k-ink-1)', fontSize: 12.5, lineHeight: 1.25, fontWeight: selected ? 700 : 600 }}>{item.label}</span>

                  </span>
                </button>
                {studio&&item.id==='experience'&&selected&&<div className="su-preference-navigation" role="group" aria-label="Presentation settings">{ARC_PREFERENCE_VIEWS.map(view=><button type="button" key={view.id} aria-current={experienceView===view.id?'page':undefined} onClick={()=>setExperienceView(view.id)}>{view.title}</button>)}</div>}
              </React.Fragment>
            );
          })}
        </nav>

        <div role="region" aria-label={`${displayPageLabel} settings`} className="st-settings-editor" ref={mainRef} style={{
          minWidth: 0, minHeight: 0, overflowY: 'auto',
          padding: '24px 32px 116px', background: 'var(--k-bg)',
        }}>
          <div className="kite-settings-content-wrapper settings-editor" data-section={section} data-experience-view={studio&&section==='experience'?experienceView:undefined} style={{ maxWidth: 1000, width: '100%', margin: '0 auto', paddingBottom: 24 }}>
            {section === 'account' && sim && (
              <SimDeniedNote what="Broker login, logout and accounts" why="The simulation has its own virtual account and never signs in to Zerodha. Manage the real account from the LIVE view." />
            )}
            {section === 'account' && !sim && (
              <>
                <div className="account-hub">{configuration?.administrator && <a href="/administration" className="bac-btn">Open Administration</a>}


                {isLoading && <div style={S.hint}>Loading accounts…</div>}
                {data?.accounts.map(account => <AccountCard key={account.id} acc={account}
                  loginPreference={{ account_id:data.preferred_login_id??null,revision:data.preferred_login_revision??0 }} />)}
                {accountsQuery.isError && <div role="alert" style={S.hint}>Broker accounts could not be loaded. <button type="button" onClick={() => void accountsQuery.refetch()}>Retry accounts</button></div>}
                {data && data.accounts.length === 0 && <div style={{ ...S.hint, marginBottom: 10 }}>No broker account is assigned. Contact your Sterling administrator.</div>}
                {configuration?.administrator ? (configurationAllowed(configuration, 'brokers', 'create') && <AddAccount />) : configuration && <OwnAddAccount />}
                </div>
              </>
            )}


            {section === 'github' && integrationSettings && (sim ? <SimDeniedNote what="GitHub connections"/> : <GitHubConnection/>)}
            {section === 'truedata' && integrationSettings && (
              <>
                {sim ? <SimDeniedNote what="Market-data credentials" /> : <TrueDataCredentialsPanel />}
              </>
            )}

            {section === 'diagnostics' && (
              <>
                <SystemDiagnosticsChecklistPanel />
              </>
            )}

            {(section === 'mode' || section === 'manualRules' || section === 'autoRules') && <EngineConfigDraftBar />}
            {section === 'mode' && (
              <>
                <TradingModePanel />
                {sim ? (
                  <SimDeniedNote what="The live daily loss limit" why="The simulation has its own: it stops for the day at a 2% loss and warns at 1% of the virtual capital (change the capital from the Simulation banner)." />
                ) : <><ProductionSettingsPanel /><SharedRiskSettings /><DailyLossLimitPanel /></>}
                <KiteExchangeSettingsCard />
              </>
            )}

            {section === 'manualRules' && (
              <>
                <ManualRulesPanel />
              </>
            )}

            {section === 'autoRules' && (
              <>
                <AutomaticRulesPanel />
              </>
            )}

            {section === 'engine' && (
              <>
                <SuperTrendEnginePanel />
              </>
            )}

            {section === 'sectorRs' && (sim ? <SimDeniedNote what="Sector RS market-data settings" /> : <SectorRsSettingsPanel />)}

            {section === 'niftyRegime' && <NiftyRegimeSettingsPanel />}

            {section === 'gammaMove' && (
              <>
                <GammaMoveSettingsPanel />
              </>
            )}

            {section === 'snapback' && (
              <>
                <SnapbackSettings />
              </>
            )}

            {section === 'emaTrend' && <EmaTrendSettings />}

            {section === 'apex' && (sim ? <SimDeniedNote what="APEX market-data settings"/> : <ApexSettingsPanel />)}

            {section === 'stepup' && (sim ? <SimDeniedNote what="StepUp Next market-data settings"/> : <StepUpSettingsPanel />)}
            {section === 'vector' && (sim ? <SimDeniedNote what="VECTOR market-data settings"/> : <VectorSettingsPanel />)}

            {section === 'priceRules' && <PriceRulesPanel />}

            {section === 'archived' && <ArchivedStrategiesPanel />}

            {section === 'markets' && (
              <>
                {liveTools ? (
                  <><Funds /><MarginCalc /><Ticker /></>
                ) : (
                  <div style={S.card}>
                    <div style={S.title}>LIVE ACCOUNT TOOLS</div>
                    <div style={S.hint}>Funds, margin and ticker tools need a connected account. Log in first.</div>
                  </div>
                )}
              </>
            )}

            {section === 'notifications' && (
              <>
                {sim ? <SimDeniedNote what="Telegram alerts" why="They go to the owner's own chat and are set from the LIVE view. Simulation alerts are marked SIMULATION." />
                  : configuration?.administrator ? <KiteTelegramPanel />
                  : <><MyTelegramCard />{telegramSettings && <DelegatedTelegramPanel capabilities={configuration!} />}</>}
              </>
            )}

            {section === 'dataLake' && (
              <>
                <DataLakeSettingsPanel />
              </>
            )}

            {section === 'push' && <PushSettings />}
            {section === 'alertChannels' && (sim
              ? <SimDeniedNote what="Alert channels" why="They deliver the owner's live alerts and are set from the LIVE view." />
              : <NotificationChannelsSettings />)}
            {section === 'feedTest' && <FeedTestSettings />}
            {section === 'featureVersions' && <FeatureVersionSettings />}
            {section === 'experience' && (
              <>
                <section className="su-settings-storage" aria-label="Settings storage" style={{...S.card, padding:12}}><strong>Settings storage</strong><p role="status">{preferenceSync.state === 'saved' ? (studio?'Saved':'Saved to your account database.') : preferenceSync.state === 'error' ? preferenceSync.error : 'Saving your selections…'}</p>{preferenceSync.state === 'error' && <button onClick={() => void flushPreferences()}>Retry save</button>}</section>
                <StudioSettingsSection active={experienceView==='navigation'}><SpectrumSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='appearance'||experienceView==='typography'||experienceView==='start-screen'}><AppearanceSettings focusSection={studio?(experienceView==='typography'?'typography':experienceView==='start-screen'?'start-screen':'all'):'all'}/></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='navigation'}><NavigationSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='start-screen'}><DefaultSectionSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='strategy-order'}><SignalEngineOrderSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='density'}><DisplayScaleSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='motion'}><MotionStyleSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='ticker'}><TickerStripSettings /></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='icons'}><section style={{ marginBottom: 16, padding: 18, background: 'var(--k-bg)', border: '1px solid var(--k-border)', borderRadius: 9, boxShadow: 'var(--kite-europe-shadow-xs, 0 1px 2px rgba(0,0,0,.025))' }}>
                  <BrandIconPicker />
                </section></StudioSettingsSection>
                <StudioSettingsSection active={experienceView==='navigation'}><div style={{ ...S.card, display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                  <span aria-hidden style={{ color: 'var(--k-ink-5)', fontSize: 16 }}>ⓘ</span>
                  <div style={{ color: 'var(--k-ink-5)', fontSize: 11, lineHeight: 1.55 }}>
                    Signal-table layout and columns are set from the settings button in the signal table.
                  </div>
                </div></StudioSettingsSection>
              </>
            )}
          </div>
        </div>
      </div>

      <style>{`
        @media (max-width: 820px) {
          .kite-settings-hub { padding: 18px 14px 36px !important; }
          .kite-settings-layout { grid-template-columns: 1fr !important; gap: 14px !important; }
          .kite-settings-layout > nav { position: static !important; display: flex; overflow-x: auto; gap: 4px; }
          .kite-settings-layout > nav button { min-width: 156px; margin-bottom: 0 !important; }
          /* The group headings only read as headings in the vertical rail; in the
             horizontal scroller they would be islands of text between buttons. */
          .kite-rail-group { display: none; }
        }
        @media (max-width: 560px) {
          .kite-settings-hub > header { flex-direction: column; }
          .kite-settings-hub > header > div:last-child { justify-content: flex-start !important; }
          .kite-settings-status { width: 100%; box-sizing: border-box; }
        }
      `}</style>
    </div>
  );
}
