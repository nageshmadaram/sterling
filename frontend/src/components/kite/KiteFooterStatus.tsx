import React from 'react';
import { fmtTimeIST } from '../../lib/format';
import { useKiteAccounts, useKiteStatus } from '../../hooks/useKite';
import {
  recoveryLabel,
  recoveryNeedsAttention,
  safeModeEngaged,
  useLiveStatus,
} from '../../hooks/useLiveStatus';
import { openSettingsSection } from './config/registry';

type Tone = 'good' | 'warn' | 'bad';
/** SDL status chip tones (src/sdl/components/sdl.css). */
const CHIP: Record<Tone, string> = { good: 'sdl-chip--ok', warn: 'sdl-chip--warn', bad: 'sdl-chip--critical' };
const chipClass = (tone: Tone) => `sb-tool sdl-chip ${CHIP[tone]} kite-status-chip`;

/**
 * What blocks new entries, in the footer so it is visible on every page. The detail and
 * the Resume action live in Trading Config. Nothing renders when the status endpoint is
 * unavailable: an invented "LIVE" would be worse than a blank.
 */
function LiveStateChip() {
  const live = useLiveStatus().data;
  const status = live?.available ? live.status : null;
  if (!status) return null;

  const engaged = safeModeEngaged(status);
  let tone: Tone = 'good';
  let text = 'LIVE ACCOUNT';
  let hint = 'Live account mode. Each entry still requires session, strategy, signal and risk admission.';
  if (engaged === true) {
    tone = 'bad';
    text = 'SAFE MODE';
    hint = `Safe mode: new entries blocked${status.safeMode.reason ? ` (${status.safeMode.reason})` : ''}. Open Trading Config to resume.`;
  } else if (status.killSwitch === true) {
    tone = 'bad';
    text = 'HALTED';
    hint = `Kill switch engaged: new entries blocked${status.killSwitchReason ? ` (${status.killSwitchReason})` : ''}. Exits and stops keep running.`;
  } else if (status.liveExecution === false) {
    tone = 'warn';
    text = 'ENTRIES OFF';
    hint = 'New entries are switched off. Exits and stops keep running.';
  } else if (recoveryNeedsAttention(status)) {
    tone = 'warn';
    text = 'RECOVERY';
    hint = `Recovery: ${recoveryLabel(status.recoveryState)}. New entries are blocked until it clears.`;
  } else if (engaged === null) {
    tone = 'warn';
    text = 'LIVE ?';
    hint = 'Safe-mode state could not be read.';
  } else if (status.exposure.fresh !== true || status.exposure.observed !== true) {
    tone = 'warn';
    text = 'EXPOSURE ?';
    hint = 'Broker exposure is stale or unverified. New entry readiness is unconfirmed.';
  }
  return (
    <button
      type="button"
      onClick={() => openSettingsSection('mode')}
      title={hint}
      data-testid="footer-live-state"
      className={chipClass(tone)}
    >
      <span className="sdl-chip__dot" aria-hidden="true" />
      {text}
    </button>
  );
}

export function KiteFooterStatus({ onOpenSession }: { onOpenSession: () => void }) {
  const status = useKiteStatus().data;
  const accounts = useKiteAccounts().data;
  const storedActive = accounts?.accounts.find(account =>
    account.id === (status?.account_id || accounts.active_id));
  const hasUnexpiredSavedToken = !!storedActive?.connected
    && (!storedActive.token_expires_at_ms || storedActive.token_expires_at_ms > Date.now());
  const explicitlyRejected = /\b(rejected|expired|not logged in|revoked|identity could not)\b/i
    .test(status?.message || '');
  const savedUnverified = !status?.connected && hasUnexpiredSavedToken && !explicitlyRejected;
  const unknown = !!status?.transient;
  const connected = !!status?.connected;
  const brokerText = connected ? 'KITE' : savedUnverified ? 'KITE SAVED ?' : unknown ? 'KITE ?' : 'KITE OFF';

  const brokerHint = connected
    ? `Connected${status?.user_name ? ` · ${status.user_name}` : ''}${
        status?.token_expires_at_ms
          ? ` · expires ${fmtTimeIST(status.token_expires_at_ms)} IST`
          : ''}`
    : savedUnverified
      ? 'Kite token is saved, but the active broker connection is not verified. Tap to check; new real-money entries remain disabled.'
      : unknown
      ? 'Could not reach Kite to check the session. The stored token is untouched — nothing has expired.'
      : 'Not connected. Click to reconnect.';

  return (
    <span className="kite-status-chips">
      <LiveStateChip />
      <button
        type="button"
        onClick={onOpenSession}
        aria-haspopup="dialog"
        title={brokerHint}
        className={chipClass(connected ? 'good' : (savedUnverified || unknown) ? 'warn' : 'bad')}
      >
        <span className="sdl-chip__dot" aria-hidden="true" />
        {brokerText}
      </button>
    </span>
  );
}

export default KiteFooterStatus;
