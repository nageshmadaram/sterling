import {StellarEmpty,StellarSkeleton} from './StellarUI';
import {StellarQueryState,StellarSnapshot} from './StellarWorkspaceUI';
import {stellarAmount} from './StellarFundsOverview';
import {STELLAR_CONTROL_MAX_AGE_MS} from './useObservationFreshness';

const quantity = (value: unknown) => {const n=stellarAmount(value);return n !== null && n >= 0 ? n.toLocaleString('en-IN') : '—';};
const price = (value: unknown) => {const n=stellarAmount(value);return n !== null && n > 0 ? n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2}) : '—';};

/** Displays the full quote already owned by PositionInfo; introduces no market-data query. */
export function StellarPositionDepth({quote,loading,error,fetching,updatedAt,retry}: {
  quote: any; loading?: boolean; error?: unknown; fetching?: boolean; updatedAt: number; retry?: () => unknown;
}) {
  const bids=quote?.depth?.buy, asks=quote?.depth?.sell;
  const known=Array.isArray(bids) && Array.isArray(asks);
  const levels=known ? Math.min(5,Math.max(bids.length,asks.length)) : 0;
  return <section className="st-position-depth" aria-label="Market depth"><header><h3>Market depth</h3><span>Broker full quote</span></header>
    {quote && <StellarSnapshot hasData updatedAt={updatedAt} error={error} fetching={fetching} maxAge={STELLAR_CONTROL_MAX_AGE_MS}/>}
    {error != null && <StellarQueryState label="Full quote" hasData={quote != null} error={error} fetching={fetching} retry={retry}/>}
    {loading && !quote ? <StellarSkeleton lines={4}/> : !known ? !error && <StellarEmpty title="Market depth unavailable" detail="The broker has not returned a depth ladder for this instrument."/> : !levels ? !error && <StellarEmpty title="No depth levels reported" detail="The full quote contains no bid or ask levels."/> : <div className="st-depth-scroll" tabIndex={0} role="region" aria-label="Market depth table"><table className="st-depth-table">
      <thead><tr><th scope="col">Bid qty</th><th scope="col">Bid price</th><th scope="col">Ask price</th><th scope="col">Ask qty</th></tr></thead>
      <tbody>{Array.from({length:levels},(_,index)=><tr key={index}><td>{quantity(bids[index]?.quantity)}</td><td data-side="bid">{price(bids[index]?.price)}</td><td data-side="ask">{price(asks[index]?.price)}</td><td>{quantity(asks[index]?.quantity)}</td></tr>)}</tbody>
    </table></div>}
  </section>;
}
