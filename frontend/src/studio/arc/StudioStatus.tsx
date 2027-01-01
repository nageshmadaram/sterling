import { useContext, useEffect, useLayoutEffect, useState } from 'react';
import { QueryClientContext } from '@tanstack/react-query';
import { useMobileBackLayer } from '../../hooks/useMobileBackLayer';
import { useAlertList } from '../../hooks/useAlertCentre';
import { MobileBottomBarSettingsButton } from '../../components/kite/MobileBottomBarSettings';
import './status.css';

export function useStudioStatusHost(enabled: boolean) {
  const [host, setHost] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => {
    setHost(enabled ? document.getElementById('studio-status-actions') : null);
  }, [enabled]);
  return enabled && host?.isConnected ? host : null;
}

function UnreadCountInner() {
  const { data } = useAlertList();
  const unread = data?.unacknowledged ?? 0;
  const critical = data?.critical_unacknowledged ?? 0;
  if (!unread) return null;
  return (
    <span
      className="su-dock-badge"
      data-critical={critical > 0 ? 'true' : undefined}
      data-testid="studio-status-badge"
      aria-hidden="true"
    >
      {unread > 99 ? '99+' : unread}
    </span>
  );
}

/** Tiny Android/iOS-style unread notifications count badge over the dock Status icon. */
export function StudioStatusBadge() {
  const qc = useContext(QueryClientContext);
  if (!qc) return null;
  return <UnreadCountInner />;
}

/**
 * Single portal owner for Sterling status actions and pulse chips:
 * - Mobile (<= 900px): renders as a sleek single-row horizontally scrollable tray BELOW the bottom dock when toggled.
 * - Desktop (>= 901px): stays pinned as the fixed bottom status strip.
 * Portal slots stay mounted in the DOM so KiteLayout / StellarKiteLayout / StellarKitePulse never lose their host.
 */
export function StudioStatus({
  open: controlledOpen,
  onOpenChange,
}: {
  open?: boolean;
  onOpenChange?: (next: boolean) => void;
} = {}) {
  const [mobile, setMobile] = useState(() => (typeof window !== 'undefined' ? window.innerWidth <= 900 : false));
  const [internalOpen, setInternalOpen] = useState(false);
  const open = controlledOpen ?? internalOpen;
  const setOpen = (next: boolean) => {
    if (onOpenChange) onOpenChange(next);
    else setInternalOpen(next);
  };

  useMobileBackLayer(mobile && open, () => setOpen(false), 'studio-status');
  useEffect(() => {
    const close = () => setOpen(false);
    window.addEventListener('kite-page-changed', close);
    return () => window.removeEventListener('kite-page-changed', close);
  }, []);
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const q = window.matchMedia('(max-width:900px)');
    const sync = () => {
      setMobile(q.matches);
      if (!q.matches) setOpen(false);
    };
    q.addEventListener('change', sync);
    return () => q.removeEventListener('change', sync);
  }, []);

  return (
    <div
      id="studio-status-tray"
      className="su-system-status"
      role="region"
      aria-label="Status controls"
      data-open={!mobile || open ? 'true' : 'false'}
    >
      <div className="su-status-body">
        <div
          id="studio-pulse-slot"
          className="st-system-pulse su-system-pulse"
          role="region"
          aria-label="System and data status"
        />
        <div id="studio-status-actions" />
        <div className="su-status-customize">
          <MobileBottomBarSettingsButton />
        </div>
      </div>
    </div>
  );
}
