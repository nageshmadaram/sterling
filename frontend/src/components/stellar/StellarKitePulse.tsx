import {useEffect, useLayoutEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {useKiteStatus} from '../../hooks/useKite';
import {useFeedHealth} from '../../hooks/useFeedHealth';
import {reconnectLiveFeed, streamLastActivityAt} from '../../hooks/useKiteLiveTicks';
import {useEngineActivity} from '../../hooks/useSterlingKiteEngine';
import {useLiveStatus} from '../../hooks/useLiveStatus';
import {useView} from '../../store/useViewStore';

/** Uses the active book's existing queries; never polls an account outside KITE. */
export function StellarKitePulse() {
  const [host, setHost] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => {setHost(document.getElementById('stellar-pulse-slot'));}, []);
  const status = useKiteStatus();
  const activity = useEngineActivity();
  const safety = useLiveStatus();
  const health = useFeedHealth();
  const view = useView();
  const started = useRef<number | null>(null);
  const [duration, setDuration] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (status.isFetching) started.current = performance.now();
    else if (started.current !== null) {if (!status.isError) setDuration(Math.round(performance.now() - started.current)); started.current = null;}
  }, [status.isFetching, status.isError]);
  useEffect(() => {const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer);}, []);
  if (!host) return null;
  const statusFresh = !status.isError && status.dataUpdatedAt > 0 && now - status.dataUpdatedAt < 65_000;
  const connected = statusFresh && status.data?.connected === true;
  const broker = !statusFresh ? 'Broker unverified' : connected ? 'Broker connected' : status.data?.transient ? 'Broker check unavailable' : 'Broker disconnected';
  const safetyFresh = !safety.isError && safety.dataUpdatedAt > 0 && now - safety.dataUpdatedAt < 35_000;
  const routing = safetyFresh && safety.data?.available ? safety.data.status.liveExecution : null;
  const marketOpen = !activity.isError && activity.dataUpdatedAt > 0 && now - activity.dataUpdatedAt < 35_000 ? activity.data?.market_open : undefined;
  const lastTick = streamLastActivityAt();
  return createPortal(<>
    <span><i className="st-status-dot" data-tone={connected ? 'positive' : 'warning'}/>{view === 'simulation' ? 'Simulation book' : broker}</span>
    <span title={health.detail}><i className="st-status-dot" data-tone={health.level === 'live' ? 'positive' : health.level === 'idle' ? 'neutral' : 'warning'}/>{health.label}</span>
    <span>{marketOpen === true ? 'Market open' : marketOpen === false ? 'Market closed' : 'Market state unknown'}</span>
    <span className="st-routing-status" data-tone={routing === true ? 'negative' : routing === false ? 'positive' : 'warning'}>{view === 'simulation' ? 'Virtual execution' : routing === false ? 'Live routing off' : routing === true ? 'Live routing enabled' : 'Routing unverified'}</span>
    <span className="st-pulse-tail" title={duration === null ? 'Waiting for a measured status refresh' : 'Elapsed duration of the last observed broker-status query refresh; includes client processing'}>{status.isFetching ? 'Syncing…' : statusFresh ? `Synced ${Math.max(0, Math.floor((now - status.dataUpdatedAt) / 1000))}s ago` : 'Sync unconfirmed'}{duration !== null ? ` · ${duration} ms refresh` : ''}</span>
    {lastTick > 0 && <span className="st-last-tick" title="Age of the last stream activity">Tick {Math.max(0, Math.floor((now - lastTick) / 1000))}s</span>}
    {(health.level === 'down' || health.level === 'stale') && <button type="button" className="st-pulse-retry" onClick={() => reconnectLiveFeed()}>Reconnect</button>}
  </>, host);
}
