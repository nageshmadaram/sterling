import React from 'react';

/**
 * Human-readable, non-mutating explanation of the server's broker-flatness
 * refusal. The server remains the only authority for session revocation.
 * This UI must never turn HTTP 423 into success or silently exit positions.
 */
export function brokerLogoutBlocked(message: string): boolean {
  return /broker flatness cannot be proved/i.test(message)
    || /broker still holds position\(s\)/i.test(message);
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
  message, isPending, onRetry, onSignOutSterling, onDismiss,
}: {
  message: string;
  isPending: boolean;
  onRetry: () => void;
  onSignOutSterling: () => void;
  onDismiss: () => void;
}) {
  const position = reportedPosition(message);
  return (
    <section className="kite-logout-protected" role="alert" aria-label="Protected Kite logout">
      <strong>{position ? 'Broker position still open' : 'Broker exposure unverified'}</strong>
      {position && <p className="kite-logout-position">Broker-reported position: <code>{position}</code></p>}
      <p>
        Your broker position stays open when you sign out. You can sign out of
        Sterling now, without disconnecting its Kite monitoring.
      </p>
      <button type="button" className="kite-logout-local-signout" onClick={onSignOutSterling}>
        Sign out of Sterling
      </button>
      {position && <p>
        Kite API disconnection with an open position requires the newer Sterling backend.
        This server will not disconnect your monitored broker account while exposure remains.
        You can sign out of this browser now, or review the position directly in Kite.
      </p>}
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
