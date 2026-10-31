import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Icons } from '../../styles/kiteUI';
import {
  affectedText, blockedText, useAcknowledgeAlerts, useAlertList, useAlertStream,
  type AlertItem, type AlertSeverity,
} from '../../hooks/useAlertCentre';
import { openSettingsSection } from './config/registry';
import { FOOTER_HEIGHT } from './layoutConstants';

const SEVERITY_COLOR: Record<AlertSeverity, string> = {
  CRITICAL: 'var(--k-red-strong)',
  WARNING: 'var(--k-amber)',
  INFO: 'var(--k-blue-kite-fill)',
};

function clock(ms: number): string {
  if (!ms) return '';
  try {
    return new Date(ms).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', day: '2-digit', month: 'short' });
  } catch {
    return '';
  }
}

function undeliveredEverywhere(alert: AlertItem): boolean {
  return alert.severity === 'CRITICAL' && !alert.first_delivered_ms && alert.escalations > 0;
}

/** The four runbook fields, in the order an operator reads them. */
export function AlertBody({ alert }: { alert: AlertItem }) {
  return (
    <dl style={{ margin: '4px 0 0', display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '2px 8px', fontSize: 12 }}>
      <dt style={{ color: 'var(--k-dim)' }}>What</dt><dd style={{ margin: 0 }}>{alert.what_happened}</dd>
      <dt style={{ color: 'var(--k-dim)' }}>Trading</dt><dd style={{ margin: 0 }}>{blockedText(alert.trading_blocked)}</dd>
      <dt style={{ color: 'var(--k-dim)' }}>Affected</dt><dd style={{ margin: 0 }}>{affectedText(alert.affected)}</dd>
      <dt style={{ color: 'var(--k-dim)' }}>Do this</dt><dd style={{ margin: 0, fontWeight: 650 }}>{alert.next_action}</dd>
    </dl>
  );
}

/** Persistent red banner while any CRITICAL is unacknowledged. */
export function CriticalAlertBanner() {
  const { data } = useAlertList();
  const ack = useAcknowledgeAlerts();
  const open = (data?.items ?? []).filter((item) => item.severity === 'CRITICAL' && !item.acknowledged);
  if (!open.length) return null;
  const top = open[0];
  return (
    <div role="alert" aria-label="Unacknowledged critical alert" data-testid="critical-alert-banner"
      style={{ position: 'fixed', top: 0, left: 0, right: 0, zIndex: 10050, background: 'var(--k-red-strong)', color: '#fff', padding: '8px 16px', display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', boxShadow: '0 2px 10px rgba(0,0,0,.35)' }}>
      <strong style={{ letterSpacing: '.02em' }}>CRITICAL · {top.title}</strong>
      <span style={{ flex: '1 1 260px', minWidth: 0 }}>
        {blockedText(top.trading_blocked)}. Do this: {top.next_action}
        {undeliveredEverywhere(top) && <> — <b>not delivered to any phone or chat channel yet</b></>}
        {open.length > 1 && <> (+{open.length - 1} more)</>}
      </span>
      {undeliveredEverywhere(top) && (
        <button type="button" onClick={() => openSettingsSection('alertChannels')}
          style={{ background: 'transparent', color: '#fff', border: '1px solid #fff', borderRadius: 6, padding: '3px 10px', cursor: 'pointer' }}>
          Alert channels
        </button>
      )}
      <button type="button" disabled={ack.isPending} onClick={() => ack.mutate([top.id])}
        style={{ background: '#fff', color: 'var(--k-red-strong)', border: 0, borderRadius: 6, padding: '4px 12px', fontWeight: 700, cursor: 'pointer' }}>
        Acknowledge
      </button>
    </div>
  );
}

/** Mounted once per tab: live socket bridge + the critical banner. */
export function NotificationCentre() {
  useAlertStream();
  return <CriticalAlertBanner />;
}

function AlertRow({ alert, onAck, busy }: { alert: AlertItem; onAck: () => void; busy: boolean }) {
  const failed = (alert.deliveries ?? []).filter((d) => d.state === 'failed' || (d.state === 'pending' && d.attempts > 0));
  return (
    <li style={{ listStyle: 'none', padding: '10px 12px', borderBottom: '1px solid var(--k-border-3)', opacity: alert.acknowledged ? 0.65 : 1, borderLeft: `3px solid ${SEVERITY_COLOR[alert.severity]}` }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'baseline' }}>
        <span style={{ color: SEVERITY_COLOR[alert.severity], fontWeight: 750, fontSize: 11 }}>{alert.severity}</span>
        <strong style={{ flex: 1, minWidth: 0, fontSize: 13 }}>{alert.title}</strong>
        <time style={{ color: 'var(--k-dim)', fontSize: 11 }}>{clock(alert.created_at_ms)}</time>
      </div>
      <AlertBody alert={alert} />
      {alert.held_in_memory && <p style={{ margin: '4px 0 0', fontSize: 11, color: 'var(--k-amber)' }}>Held in memory: the database is unavailable.</p>}
      {undeliveredEverywhere(alert) && <p style={{ margin: '4px 0 0', fontSize: 11, color: 'var(--k-red-strong)' }}>Not delivered to any phone or chat channel. Retrying every channel.</p>}
      {failed.length > 0 && !alert.acknowledged && (
        <p style={{ margin: '4px 0 0', fontSize: 11, color: 'var(--k-dim)' }}>
          Retrying: {failed.map((d) => `${d.channel}${d.last_error ? ` (${d.last_error})` : ''}`).join(', ')}
        </p>
      )}
      {!alert.acknowledged && (
        <button type="button" className="kw-pane-control" disabled={busy} onClick={onAck} style={{ marginTop: 6, fontSize: 12, padding: '2px 10px', width: 'auto' }}>
          Acknowledge
        </button>
      )}
    </li>
  );
}

/** Footer bell: unread count and the notification list. */
export function NotificationBell() {
  const { data, isError } = useAlertList();
  const ack = useAcknowledgeAlerts();
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const unread = data?.unacknowledged ?? 0;
  const critical = data?.critical_unacknowledged ?? 0;

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  const label = unread ? `Notifications, ${unread} unread${critical ? `, ${critical} critical` : ''}` : 'Notifications';
  return (
    <>
      <button type="button" className="kw-pane-control" aria-label={label} title={label} aria-expanded={open}
        onClick={() => setOpen((value) => !value)} style={{ position: 'relative' }}>
        <Icons.Bell />
        {unread > 0 && (
          <span data-testid="notification-unread" style={{ position: 'absolute', top: -3, right: -4, minWidth: 14, height: 14, padding: '0 2px', display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: 8, background: critical ? 'var(--k-red-strong)' : 'var(--k-brand-fill)', color: 'var(--k-on-accent)', fontSize: 8, fontWeight: 750 }}>
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && createPortal(
        <div ref={panelRef} role="dialog" aria-label="Notification centre"
          style={{ position: 'fixed', left: 10, bottom: FOOTER_HEIGHT + 8, width: 'min(440px, calc(100vw - 32px))', maxHeight: 'min(70vh, 640px)', display: 'flex', flexDirection: 'column', background: 'var(--k-bg)', color: 'var(--k-text)', border: '1px solid var(--k-border-strong-4)', borderRadius: 10, boxShadow: '0 12px 32px rgba(0,0,0,.35)', zIndex: 10040 }}>
          <header style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '10px 12px', borderBottom: '1px solid var(--k-border-3)' }}>
            <strong style={{ flex: 1 }}>Notifications</strong>
            <button type="button" className="kw-pane-control" style={{ width: 'auto', padding: '2px 8px', fontSize: 12 }}
              onClick={() => { setOpen(false); openSettingsSection('alertChannels'); }}>Channels</button>
            <button type="button" className="kw-pane-control" style={{ width: 'auto', padding: '2px 8px', fontSize: 12 }}
              disabled={!unread || ack.isPending} onClick={() => ack.mutate('all')}>Acknowledge all</button>
            <button type="button" className="kw-pane-control" aria-label="Close notifications" onClick={() => setOpen(false)}>✕</button>
          </header>
          <ul style={{ margin: 0, padding: 0, overflowY: 'auto' }}>
            {isError && <li style={{ listStyle: 'none', padding: 12, color: 'var(--k-red-strong)' }}>Notifications could not be loaded. Retrying.</li>}
            {!isError && !(data?.items.length) && <li style={{ listStyle: 'none', padding: 12, color: 'var(--k-dim)' }}>No notifications yet.</li>}
            {(data?.items ?? []).map((alert) => (
              <AlertRow key={alert.id} alert={alert} busy={ack.isPending} onAck={() => ack.mutate([alert.id])} />
            ))}
          </ul>
        </div>,
        document.body,
      )}
    </>
  );
}
