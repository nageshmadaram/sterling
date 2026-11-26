import React, { useState } from 'react';

/**
 * Human-readable, non-mutating explanation of the server's broker-flatness
 * refusal. The server remains the only authority for session revocation.
 * This UI must never turn HTTP 423 into success or silently exit positions.
 */
export function brokerLogoutBlocked(message: string, status?:number): boolean {
  // HTTP 423 is authoritative: do not depend on the server's exact wording.
  return status === 423
    || /broker flatness cannot be proved/i.test(message)
    || /broker still holds position\(s\)/i.test(message)
    || /Sterling (?:still tracks|manages live) exposure/i.test(message)
    || /disconnection requires a verified account and positions read/i.test(message);
}

function reportedPosition(message: string): string | null {
  const match = message.match(/broker still holds position\(s\):\s*([A-Z0-9_.,\s-]+)/i);
  if (!match) return null;
  // Restrict to instrument-like tokens only; never echo arbitrary server
  // diagnostics into a highlighted position badge.
  const symbols = match[1].trim().split(/[,\s]+/).filter(symbol => /^[A-Z0-9_.-]{3,48}$/i.test(symbol));
  return symbols.slice(0, 3).join(', ') || null;
}

export function KiteProtectedLogout({
  message, isPending, onRetry, onDisconnect, onSignOutSterling, onDismiss,
}: {
  message: string;
  isPending: boolean;
  onRetry: () => void;
  onDisconnect: () => void;
  onSignOutSterling: () => void;
  onDismiss: () => void;
}) {
  const position = reportedPosition(message);
  const locallyManaged=/Sterling (?:still tracks|manages live) exposure/i.test(message);
  const [acknowledged, setAcknowledged] = useState(false);
  return (
    <section className="kite-logout-protected" role="alert" aria-label="Protected Kite logout">
      <strong>{locallyManaged ? 'Sterling-managed exposure active' : position ? 'Broker position still open' : 'Broker exposure unverified'}</strong>
      {position && <p className="kite-logout-position">Broker-reported position: <code>{position}</code></p>}
      <p>{position
        ? 'Your broker position stays open when you sign out. You can sign out of SterlingHQ without disconnecting its Kite monitoring.'
        : 'Kite logout is blocked until the broker and Sterling exposure checks are satisfied. You can sign out of SterlingHQ without disconnecting Kite monitoring.'}</p>
      <p className="kite-logout-refusal">{message}</p>
      <button type="button" className="kite-logout-local-signout" onClick={onSignOutSterling}>
        Sign out of SterlingHQ
      </button>
      {position && !locallyManaged && <>
        <p>You can also disconnect the Kite API while keeping your broker position. SterlingHQ will stop monitoring this account. Existing positions, orders, GTTs and their protection must be managed directly in Kite.</p>
        <label className="kite-logout-acknowledge">
          <input type="checkbox" checked={acknowledged}
            onChange={event => setAcknowledged(event.target.checked)}/>
          <span>I understand SterlingHQ will stop monitoring and managing this Kite account, even though positions remain open.</span>
        </label>
        <button type="button" className="kite-logout-explicit-disconnect"
          disabled={!acknowledged || isPending} onClick={onDisconnect}>
          {isPending ? 'Disconnecting…' : 'Disconnect Kite anyway'}
        </button>
      </>}
      <div className="kite-logout-recovery-actions">
        <a href="https://kite.zerodha.com/" target="_blank" rel="noopener noreferrer">
          Review positions in Kite <span aria-hidden="true">↗</span>
        </a>
        <button type="button" disabled={isPending} onClick={onRetry}>
          {isPending ? 'Checking…' : 'Retry standard logout'}
        </button>
      </div>
      <button type="button" className="kite-logout-dismiss" onClick={onDismiss}>
        Close window · stay connected
      </button>
    </section>
  );
}
