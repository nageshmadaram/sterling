import React from 'react';

/**
 * Readable, non-destructive recovery for backend broker-detachment refusals.
 * The backend remains the authority for positions, orders, GTT and other
 * exposure. Nothing here forces a logout or submits a broker order.
 */
export function KiteLogoutSafetyNotice({
  message,
  onClose,
}: {
  message: string;
  onClose: () => void;
}) {
  const flatnessRefused = /broker flatness cannot be proved|sterling still tracks exposure|cannot verify local exposure/i.test(message);
  if (!flatnessRefused) {
    return <p className="kite-connected-error" role="alert">{message}</p>;
  }
  const match = message.match(/broker still holds position\(s\):\s*([^;\n]+)/i);
  const symbols = match?.[1]?.trim().slice(0, 180) || '';
  return (
    <section role="alert" aria-label="Kite logout blocked by broker exposure" className="kite-logout-blocker">
      <strong>Logout blocked — broker exposure must be verified</strong>
      {symbols && <p>Open broker position: <b>{symbols}</b></p>}
      <p>
        Sterling is keeping the Kite session available because it cannot prove the
        account has no live positions, orders or other obligations.
      </p>
      <p>
        Review Positions, Orders, GTT and protective orders in Kite. Once broker
        exposure is resolved and verified, select <b>Log out</b> again.
        The backend will repeat all safety checks.
      </p>
      <div className="kite-logout-blocker__actions">
        <a href="https://kite.zerodha.com/" target="_blank" rel="noopener noreferrer">
          Review in Kite <span aria-hidden="true">↗</span>
        </a>
        <button type="button" onClick={onClose}>
          Close window — stay connected
        </button>
      </div>
    </section>
  );
}
