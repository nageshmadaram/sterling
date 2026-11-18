import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Icons } from '../../styles/kiteUI';
import {
  affectedText, blockedText, useAcknowledgeAlerts, useAlertList, useAlertStream,
  type AlertItem, type AlertSeverity,
} from '../../hooks/useAlertCentre';
import { openSettingsSection } from './config/registry';
import {KiteSheetFrame,useKiteSheetHeight} from './KiteExpandableSheet';
import {useFocusTrap,useScrollLock} from './replay/primitives/useFocusTrap';
import {toLayoutPx} from '../../styles/applyViewportScale';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';

const SEVERITY_CHIP: Record<AlertSeverity, { tone: string; label: string }> = {
  CRITICAL: { tone: 'critical', label: 'Critical' },
  WARNING: { tone: 'warn', label: 'Warning' },
  INFO: { tone: 'info', label: 'Info' },
};

/**
 * Producers often repeat the title at the start of "what happened"
 * ("Broker Login Required (Kite X): No valid session…"). Show the title once.
 */
export function withoutRepeatedTitle(title: string, text: string): string {
  const core = title.split(/\s+[-–(]/)[0].trim().toLowerCase();
  if (!core || !text.toLowerCase().startsWith(core)) return text;
  // Producers end the repeated prefix with ": " ("… - all (Kite login successful): Your…").
  const after = text.slice(core.length);
  const colon = after.indexOf(': ');
  const rest = (colon >= 0 && colon < 80 ? after.slice(colon + 2) : after.replace(/^\s*[-–:]?\s*/, '')).trim();
  return rest ? rest.charAt(0).toUpperCase() + rest.slice(1) : text;
}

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
    <dl className="kite-alert__facts">
      <dt>What</dt><dd>{withoutRepeatedTitle(alert.title, alert.what_happened)}</dd>
      <dt>Trading</dt><dd>{blockedText(alert.trading_blocked)}</dd>
      <dt>Affected</dt><dd>{affectedText(alert.affected)}</dd>
      <dt>Do this</dt><dd className="kite-alert__action">{alert.next_action}</dd>
    </dl>
  );
}

/** Measure visible bottom chrome rather than guessing a phone-only offset. */
function useCriticalAlertBottom() {
  const [bottom, setBottom] = useState(0);
  useEffect(() => {
    const elements = () => [...document.querySelectorAll('.mobile-pane-tabs, .sterling-workspace-footer, .st-workspace-footnote')];
    const measure = () => {
      const edges = elements().map(el => el.getBoundingClientRect()).filter(r =>
        r.height > 0 && r.width > 0 && r.top >= window.innerHeight / 2 && r.top < window.innerHeight);
      setBottom(toLayoutPx(Math.max(0, ...edges.map(r => window.innerHeight - r.top))));
    };
    measure();
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    elements().forEach(el => observer?.observe(el));
    let frame = 0;
    const resized = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => { elements().forEach(el => observer?.observe(el)); measure(); }); };
    window.addEventListener('resize', resized);
    window.visualViewport?.addEventListener('resize', measure);
    return () => { observer?.disconnect(); cancelAnimationFrame(frame); window.removeEventListener('resize', resized); window.visualViewport?.removeEventListener('resize', measure); };
  }, []);
  return bottom;
}

/** Persistent bottom notice. Only explicit successful acknowledgement removes it. */
export function CriticalAlertBanner() {
  const { data } = useAlertList();
  const ack = useAcknowledgeAlerts();
  const bottom = useCriticalAlertBottom();
  const open = (data?.items ?? []).filter(item => item.severity === 'CRITICAL' && !item.acknowledged);
  if (!open.length) return null;
  const top = open[0];
  return createPortal(
    <section role="alert" aria-label="Unacknowledged critical alert" data-testid="critical-alert-banner"
      className="kite-critical-banner" style={{'--critical-bottom': `${bottom}px`} as React.CSSProperties}>
      <div className="kite-critical-banner__header">
        <span className="kite-critical-banner__severity"><Icons.Warning/>Critical</span>
        {open.length > 1 && <span className="kite-critical-banner__count">+{open.length - 1} more</span>}
      </div>
      <strong className="kite-critical-banner__title">{top.title}</strong>
      <div className="kite-critical-banner__body" tabIndex={0} role="region" aria-label="Alert instructions">
        <p className="kite-critical-banner__status">{blockedText(top.trading_blocked)}</p>
        <p className="kite-critical-banner__text">{top.next_action}</p>
        {undeliveredEverywhere(top) && <p className="kite-critical-banner__delivery">Not delivered to any phone or chat channel yet.</p>}
      </div>
      <div className="kite-critical-banner__actions">
        {undeliveredEverywhere(top) && <button type="button" className="sdl-btn sdl-btn--compact kite-critical-banner__secondary"
          aria-label="Alert channels" onClick={() => openSettingsSection('alertChannels')}>Alert channels</button>}
        <button type="button" className="sdl-btn sdl-btn--compact kite-critical-banner__primary" disabled={ack.isPending}
          onClick={() => ack.mutate([top.id])}>{ack.isPending ? 'Acknowledging…' : 'Acknowledge'}</button>
      </div>
      {ack.isError && <p className="kite-critical-banner__error" role="status">Could not acknowledge. Please try again.</p>}
    </section>, document.body,
  );
}

/** Mounted once per tab: live socket bridge + the critical banner. */
export function NotificationCentre() {
  useAlertStream();
  return <CriticalAlertBanner />;
}

function AlertRow({ alert, onAck, busy }: { alert: AlertItem; onAck: () => void; busy: boolean }) {
  const failed = (alert.deliveries ?? []).filter((d) => d.state === 'failed' || (d.state === 'pending' && d.attempts > 0));
  const chip = SEVERITY_CHIP[alert.severity];
  return (
    <li className="kite-alert" data-severity={alert.severity} data-acknowledged={alert.acknowledged || undefined}>
      <div className="kite-alert__head">
        <span className={`sdl-chip sdl-chip--${chip.tone}`}><span className="sdl-chip__dot" aria-hidden="true" />{chip.label}</span>
        <time>{clock(alert.created_at_ms)}</time>
      </div>
      <strong className="kite-alert__title">{alert.title}</strong>
      <AlertBody alert={alert} />
      {alert.held_in_memory && <p className="kite-alert__note" data-tone="warn">Held in memory: the database is unavailable.</p>}
      {undeliveredEverywhere(alert) && <p className="kite-alert__note" data-tone="critical">Not delivered to any phone or chat channel. Retrying every channel.</p>}
      {failed.length > 0 && !alert.acknowledged && (
        <p className="kite-alert__note">
          Retrying: {failed.map((d) => `${d.channel}${d.last_error ? ` (${d.last_error})` : ''}`).join(', ')}
        </p>
      )}
      {!alert.acknowledged && (
        <button type="button" className="sdl-btn sdl-btn--secondary sdl-btn--compact kite-alert__ack" disabled={busy} onClick={onAck}>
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
  const panelRef = useRef<HTMLElement>(null);
  const {height,setHeight,reset}=useKiteSheetHeight();
  const unread = data?.unacknowledged ?? 0;
  const critical = data?.critical_unacknowledged ?? 0;

  const close=useCallback(()=>setOpen(false),[]);
  useMobileBackLayer(open,close,'kite-notifications');
  useFocusTrap(panelRef,open,{onEscape:close});
  useScrollLock(open);

  const label = unread ? `Notifications, ${unread} unread${critical ? `, ${critical} critical` : ''}` : 'Notifications';
  return (
    <>
      <button type="button" className="kw-pane-control" aria-label={label} title={label} aria-haspopup="dialog" aria-expanded={open}
        onClick={() => {if(!open)reset();setOpen((value) => !value);}}>
        <Icons.Bell />
        {unread > 0 && (
          <span data-testid="notification-unread" className="kite-footer-badge" data-critical={critical ? 'true' : undefined}>
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && createPortal(
        <KiteSheetFrame ref={panelRef} label="Notification centre" title="Notifications"
          closeLabel="Close notifications" height={height} onHeightChange={setHeight}
          onClose={close} actions={<>
            <button type="button" className="sdl-btn sdl-btn--tertiary sdl-btn--compact"
              onClick={() => { setOpen(false); openSettingsSection('alertChannels'); }}>Channels</button>
            <button type="button" className="sdl-btn sdl-btn--secondary sdl-btn--compact"
              disabled={!unread || ack.isPending} onClick={() => ack.mutate('all')}>{ack.isPending ? 'Acknowledging…' : 'Acknowledge all'}</button>
          </>}>
          <ul className="kite-alert-list">
            {ack.isError && <li className="kite-alert-list__state" data-tone="critical" role="status">Could not acknowledge. Please try again.</li>}
            {isError && <li className="kite-alert-list__state" data-tone="critical">Notifications could not be loaded. Retrying.</li>}
            {!isError && !(data?.items.length) && <li className="kite-alert-list__state">No notifications yet.</li>}
            {(data?.items ?? []).map((alert) => (
              <AlertRow key={alert.id} alert={alert} busy={ack.isPending} onAck={() => ack.mutate([alert.id])} />
            ))}
          </ul>
        </KiteSheetFrame>,
        document.body,
      )}
    </>
  );
}
