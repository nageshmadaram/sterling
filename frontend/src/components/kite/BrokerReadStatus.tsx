import {useStellarTheme} from '../stellar/useStellarTheme';
import {StellarSkeleton} from '../stellar/StellarUI';
import React from 'react';

/** A failed broker read never establishes empty inventory. Keep cached rows visible. */
export function BrokerReadStatus({label, error, hasData, retry, isFetching = false}: {
  label: 'orders' | 'positions' | 'holdings'; error: unknown; hasData: boolean;
  retry: () => unknown; isFetching?: boolean;
}) {
  const stellar = useStellarTheme();
  if (stellar && !error && !hasData) return <div className="st-read-loading"><p role="status">Loading broker {label}…</p><StellarSkeleton lines={4}/></div>;
  if (!error && hasData) return null;
  if (!error) return <p role="status" style={{color:'var(--k-dim)',fontSize:13}}>Loading broker {label}…</p>;
  return <div className={stellar ? 'st-read-error' : undefined} role="alert" style={{padding:'12px 14px',margin:'12px 0',border:'1px solid var(--k-amber-2)',borderRadius:4,color:'var(--k-text)',fontSize:13,lineHeight:1.5}}>
    <strong>Broker {label} unavailable.</strong> Current {label === 'positions' ? 'exposure is' : `${label} are`} unknown.
    {hasData && <span> Showing the last known snapshot; quantities, status and P&amp;L may be stale.</span>}
    <button type="button" disabled={isFetching} aria-busy={isFetching} onClick={()=>void retry()}
      style={{marginLeft:12,border:0,background:'transparent',color:'var(--k-blue-kite-fill)',cursor:isFetching?'wait':'pointer',font:'inherit'}}>Retry {label}</button>
  </div>;
}
