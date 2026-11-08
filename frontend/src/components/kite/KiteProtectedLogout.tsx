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
  message, isPending, onRetry, onDismiss,
}: {
  message: string;
  isPending: boolean;
  onRetry: () => void;
  onDismiss: () => void;
}) {
  const position = reportedPosition(message);
  return (
    <section className="kite-logout-protected" role="alert" aria-label="Protected Kite logout">
      <strong>{position ? 'Logout blocked: broker position open' : 'Logout blocked: exposure unverified'}</strong>
      <p>
        Sterling kept your Kite session connected because the broker-flatness
        check did not pass. Logging out would stop this connection's monitoring.
      </p>
      {position && <p className="kite-logout-position">Broker-reported position: <code>{position}</code></p>}
      <p>Review your positions, pending orders, and GTTs directly in Kite. Retry only after verifying that no broker exposure remains.</p>
      <div className="kite-logout-recovery-actions">
        <a href="https://kite.zerodha.com/" target="_blank" rel="noopener noreferrer">
          Review in Kite <span aria-hidden="true">↗</span>
        </a>
        <button type="button" disabled={isPending} onClick={onRetry}>
          {isPending ? 'Checking…' : 'Retry protected logout'}
        </button>
      </div>
      <button type="button" className="kite-logout-dismiss" onClick={onDismiss}>
        Close window · stay connected
      </button>
    </section>
  );
}
