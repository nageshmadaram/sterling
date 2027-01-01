import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useStudioSurface } from '../../studio/useStudioSurface';
import { useFeedHealth } from '../../hooks/useFeedHealth';
import { reconnectLiveFeed, streamLastActivityAt } from '../../hooks/useKiteLiveTicks';
import { useSwipeDismiss } from '../../hooks/useSwipeDismiss';
import { Button, Toast, ToastStack, type ToastTone } from '../../sdl/components';

/** How long "Back to live" stays after an outage the operator was told about. */
export const RECOVERED_MS = 2_500;

/**
 * Says so when the screen is not live.
 * Supports swipe-to-dismiss (left, right, or up) like a native mobile notification.
 */
export function LiveFeedBadge() {
  const health = useFeedHealth();
  const surface = useStudioSurface();
  const [dismissed, setDismissed] = useState(false);
  const [recovered, setRecovered] = useState(false);
  const shown = useRef(false);
  const visible = health.level === 'down' || health.level === 'stale' || health.level === 'broker-down';

  useEffect(() => {
    if (visible) {
      shown.current = true;
      setRecovered(false);
      return undefined;
    }
    if (health.level === 'live' || health.level === 'idle') setDismissed(false);
    if (health.level === 'live' && shown.current) {
      shown.current = false;
      setRecovered(true);
      const timer = window.setTimeout(() => setRecovered(false), RECOVERED_MS);
      return () => window.clearTimeout(timer);
    }
    if (health.level === 'idle') {
      shown.current = false;
      setRecovered(false);
    }
    return undefined;
  }, [visible, health.level]);

  const swipe = useSwipeDismiss(recovered ? undefined : () => setDismissed(true));

  if (!(visible && !dismissed) && !recovered) return null;
  const paused = health.level === 'down' && health.label !== 'Reconnecting…';
  const tone: ToastTone = recovered ? 'success' : paused ? 'critical' : 'warning';
  const last = streamLastActivityAt();
  const lastLabel = last > 0
    ? new Date(last).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : '';
  const canRetry = health.level === 'down' || health.level === 'stale';

  return createPortal(
    <ToastStack {...surface} className="su-feed-status sterling-feed-toast-stack" label="Live data status" placement="top">
      <div className="sterling-swipe-toast" style={swipe.style} {...swipe.handlers}>
        <Toast
          className="sdl-toast--pill live-feed-notice sterling-feed-toast"
          data-testid="live-feed-badge"
          data-level={recovered ? 'recovered' : health.level}
          tone={tone}
          role="status"
          aria-live="polite"
          icon={<span className="sdl-pulse" aria-hidden="true" />}
          title={recovered ? 'Back to live' : health.label}
          onDismiss={recovered ? undefined : () => setDismissed(true)}
          dismissLabel="Dismiss live feed warning"
          meta={!recovered && lastLabel ? `Last update ${lastLabel}` : undefined}
          actions={!recovered && canRetry
            ? <Button variant="tertiary" size="compact" onClick={() => reconnectLiveFeed()}>Retry now</Button>
            : undefined}
        >
          {recovered ? undefined : health.detail}
        </Toast>
      </div>
    </ToastStack>,
    document.body,
  );
}
