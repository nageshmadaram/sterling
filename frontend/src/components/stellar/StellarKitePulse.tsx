import {useEffect, useLayoutEffect, useState} from 'react';
import {createPortal} from 'react-dom';
import {useKiteStatus} from '../../hooks/useKite';
import {useFeedHealth} from '../../hooks/useFeedHealth';
import {reconnectLiveFeed} from '../../hooks/useKiteLiveTicks';
import {useEngineActivity} from '../../hooks/useSterlingKiteEngine';
import {useLiveStatus} from '../../hooks/useLiveStatus';
import {useView} from '../../store/useViewStore';
import {useEditionStore} from '../../studio/editionStore';
import {isObservationFresh, STELLAR_ACCOUNT_MAX_AGE_MS, STELLAR_CONTROL_MAX_AGE_MS} from './useObservationFreshness';

/** Uses the active book's existing queries; never polls an account outside KITE. */
export function StellarKitePulse() {
  const [host, setHost] = useState<HTMLElement | null>(null);
  const studio = useEditionStore(s => s.pref.edition === 'studio');
  useLayoutEffect(() => {setHost(document.getElementById(studio ? 'studio-pulse-slot' : 'stellar-pulse-slot'));}, [studio]);
  const status = useKiteStatus();
  const activity = useEngineActivity();
  const safety = useLiveStatus();
  const health = useFeedHealth();
  const view = useView();
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) setNow(Date.now());
    }, 5000);
    return () => window.clearInterval(timer);
  }, []);
  if (!host) return null;
  const statusFresh = !status.isError && isObservationFresh(status.dataUpdatedAt, STELLAR_ACCOUNT_MAX_AGE_MS, now);
  const connected = statusFresh && status.data?.connected === true;
  const broker = !statusFresh ? 'Broker unverified' : connected ? 'Broker connected' : status.data?.transient ? 'Broker check unavailable' : 'Broker disconnected';
  const safetyFresh = !safety.isError && isObservationFresh(safety.dataUpdatedAt, STELLAR_CONTROL_MAX_AGE_MS, now);
  const routing = safetyFresh && safety.data?.available ? safety.data.status.liveExecution : null;
  const marketOpen = !activity.isError && isObservationFresh(activity.dataUpdatedAt, STELLAR_CONTROL_MAX_AGE_MS, now) ? activity.data?.market_open : undefined;
  return createPortal(<>
    <span><i className="st-status-dot" data-tone={connected ? 'positive' : 'warning'}/>{view === 'simulation' ? 'Simulation book' : broker}</span>
    <span title={health.detail}><i className="st-status-dot" data-tone={health.level === 'live' ? 'positive' : health.level === 'idle' ? 'neutral' : 'warning'}/>{health.label}</span>
    <span>{marketOpen === true ? 'Market open' : marketOpen === false ? 'Market closed' : 'Market state unknown'}</span>
    <span className="st-routing-status" data-tone={routing === true ? 'negative' : routing === false ? 'positive' : 'warning'}>{view === 'simulation' ? 'Virtual execution' : routing === false ? 'Live routing off' : routing === true ? 'Live routing enabled' : 'Routing unverified'}</span>
    {(health.level === 'down' || health.level === 'stale') && <button type="button" className="st-pulse-retry" onClick={() => reconnectLiveFeed()}>Reconnect</button>}
  </>, host);
}
