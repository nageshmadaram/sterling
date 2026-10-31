import { formatInstrumentText } from '../../lib/instrument';
import React, { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useKiteOrderUpdates, useKiteStatus } from '../../hooks/useKite';
import { useKiteNotifications, notifyOrder, type KiteNotif, type NotifKind } from '../../store/useKiteNotifications';

// Kite's own colour language: cancelled=blue, complete=green, rejected=red,
// open/pending=amber, placed=blue.
const COLOR: Record<NotifKind, string> = {
  placed: 'var(--k-blue-kite-fill)', open: 'var(--kite-europe-warning, var(--k-amber))', complete: 'var(--kite-europe-success, var(--k-green))',
  cancelled: 'var(--k-blue-kite-fill)', rejected: 'var(--kite-europe-danger, var(--k-red-strong))', error: 'var(--kite-europe-danger, var(--k-red-strong))', info: 'var(--k-blue-kite-fill)',
};

function statusToKind(status: string): NotifKind {
  const s = (status || '').toUpperCase();
  if (s.includes('REJECT')) return 'rejected';
  if (s.includes('CANCEL')) return 'cancelled';
  if (s.includes('COMPLETE')) return 'complete';
  if (s.includes('OPEN') || s.includes('TRIGGER') || s.includes('PENDING') || s.includes('RECEIVED')) return 'open';
  return 'info';
}

const TITLE: Record<NotifKind, string> = {
  placed: 'Order placed', open: 'Order awaiting execution', complete: 'Order completed',
  cancelled: 'Order cancelled', rejected: 'Order rejected', error: 'Order status uncertain', info: 'Order update',
};

// Live order postbacks (Kite -> stream WS) -> notification store. Active whenever the
// broker session is connected.
function OrderUpdateBridge() {
  const { data: status } = useKiteStatus();
  const live = !!status?.connected;
  const update = useKiteOrderUpdates(live);
  useEffect(() => {
    if (!update) return;
    const kind = statusToKind(update.status || '');
    const side = (update.transaction_type || '').toUpperCase();
    const verb = kind === 'complete' ? 'is complete' : kind === 'cancelled' ? 'is cancelled'
      : kind === 'rejected' ? 'is rejected' : kind === 'open' ? 'is open' : 'updated';
    notifyOrder({
      kind, title: TITLE[kind],
      message: `${side ? side + ' ' : ''}${update.tradingsymbol ?? 'Order'} ${verb}. Broker status: ${update.status || 'not provided'}.`, 
      orderId: update.order_id,
    });
  }, [update]);
  return null;
}

function Toast({ n }: { n: KiteNotif }) {
  const dismiss = useKiteNotifications((s) => s.dismiss);
  const color = COLOR[n.kind] ?? 'var(--k-blue-kite-fill)';
  useEffect(() => {
    // Failed or uncertain orders require acknowledgement, not a vanishing toast.
    if (n.kind === 'rejected' || n.kind === 'error') return;
    const t = window.setTimeout(() => dismiss(n.id), 8000);
    return () => window.clearTimeout(t);
  }, [n.id, n.kind, dismiss]);
  return (
    <div className="kite-notice kite-notification-toast" data-kind={n.kind} role={n.kind === 'error' || n.kind === 'rejected' ? 'alert' : 'status'} aria-atomic="true" style={{
      display: 'flex', background: 'var(--k-bg)', borderRadius: 8, overflow: 'hidden',
      boxShadow: 'var(--shadow-lg, 0 8px 28px rgba(0,0,0,0.16))', border: '1px solid var(--k-border-3)',
      minWidth: 0, width: '100%', maxWidth: '100%', animation: 'kn-in .18s ease',
    }}>
      <div style={{ width: 6, background: color, flexShrink: 0 }} />
      <div style={{ padding: '12px 14px', flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
          <span style={{ color, fontSize: 15, fontWeight: 700 }}>{n.title}</span>
          <button type="button" className="kite-notification-dismiss" onClick={() => dismiss(n.id)} aria-label={`Dismiss ${n.title} notification`}
            style={{ background: 'none', border: 'none', color: 'var(--k-dim)', cursor: 'pointer', fontSize: 17, lineHeight: 1, padding: 0, flexShrink: 0 }}>×</button>
        </div>
        <div style={{ fontSize: 13, color: 'var(--k-text)', marginTop: 3, lineHeight: 1.45, wordBreak: 'break-word' }}>{formatInstrumentText(n.message)}</div>
        {n.orderId && <div style={{ fontSize: 11, color: 'var(--k-dim)', marginTop: 6, fontFamily: 'monospace' }}>Order ID: {n.orderId}</div>}
        {(n.kind === 'rejected' || n.kind === 'error') && <div style={{ fontSize: 12, color: 'var(--k-ink-4)', marginTop: 7 }}>Review broker details and current order status before submitting another order. A failed request does not establish that no order was placed.</div>}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 9 }}>
          <button type="button" onClick={() => window.dispatchEvent(new CustomEvent('kite-nav-click', { detail: 'orders' }))} style={{ background: 'none', border: 0, padding: 0, color: 'var(--k-blue-kite-fill)', fontSize: 12, fontWeight: 650, cursor: 'pointer' }}>Open Orders</button>
          <span style={{ color: 'var(--k-dim)', fontSize: 11 }}>{new Date(n.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
        </div>
      </div>
    </div>
  );
}

// Stack of order toasts, bottom-right. Portaled to <body> with zIndex above
// .term-root (10000) so it isn't trapped by the app's z-index:1 children — see
// reference_modal_stacking_term_root.
export function KiteNotifications() {
  const items = useKiteNotifications((s) => s.items);
  return (
    <>
      <OrderUpdateBridge />
      {createPortal(
        <div className="kite-notification-stack" role="region" aria-label="Kite order notifications" tabIndex={items.length ? 0 : -1} style={{
          position: 'fixed', right: 'max(12px, env(safe-area-inset-right))',
          bottom: 'max(12px, env(safe-area-inset-bottom))',
          width: 'min(380px, calc(100vw - 24px))',
          maxHeight: 'calc(100dvh - 24px)', overflowY: 'auto',
          overscrollBehavior: 'contain', scrollbarWidth: 'thin',
          zIndex: 100000, display: 'flex', flexDirection: 'column', gap: 10,
          pointerEvents: 'auto',
        }}>
          <style>{'@keyframes kn-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }'}</style>
          {items.map((n) => (
            <div key={n.id} style={{ pointerEvents: 'auto' }}><Toast n={n} /></div>
          ))}
        </div>,
        document.body,
      )}
    </>
  );
}

export default KiteNotifications;
