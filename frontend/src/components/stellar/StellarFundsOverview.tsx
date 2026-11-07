import {StellarBadge, StellarCard, StellarEmpty, StellarInfo, StellarMeter, StellarSkeleton, stellarNumber} from './StellarUI';
import {StellarSnapshot, StellarSummary} from './StellarWorkspaceUI';

/** Missing, blank and non-finite broker values never establish a zero balance. */
export function stellarAmount(value: unknown): number | null {
  if (typeof value !== 'number' && typeof value !== 'string') return null;
  if (typeof value === 'string' && !value.trim()) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function MarginSegment({name, index, info}: {name: string; index: string; info: any}) {
  const available = info?.available || {};
  const used = info?.utilised || {};
  const net = stellarAmount(info?.net);
  const debits = stellarAmount(used.debits);
  const collateral = stellarAmount(available.collateral);
  const liquid = stellarAmount(used.liquid_collateral);
  const fields: [string, unknown][] = [
    ['Available cash', available.live_balance ?? available.cash], ['Opening balance', available.opening_balance],
    ['Payin', available.intraday_payin], ['Payout', used.payout], ['SPAN', used.span],
    ['Delivery margin', used.delivery], ['Exposure', used.exposure], ['Options premium', used.option_premium],
    ['Liquid collateral', used.liquid_collateral], ['Equity collateral', available.collateral],
    ['Total collateral', collateral !== null && liquid !== null ? collateral + liquid : null],
  ];
  return <StellarCard index={index} title={name} caption="MARGIN ACCOUNT" action={<StellarBadge>{info ? 'Broker reported' : 'Unavailable'}</StellarBadge>}>
    {!info ? <StellarEmpty title={`${name} margin unavailable`} detail="The broker has not returned this segment. No balance is assumed."/> : <>
      <StellarSummary label={`${name} margin summary`} items={[
        {label:'Available margin',value:stellarNumber(net,true),tone:net !== null && net < 0 ? 'negative' : 'neutral'},
        {label:'Used margin',value:stellarNumber(debits,true)},
      ]}/>
      <div className="st-margin-utilisation"><StellarMeter label={`${name} margin utilisation`} value={debits} max={net !== null && debits !== null ? net + debits : null} tone="warning"/></div>
      <dl className="st-margin-ledger">{fields.map(([label,value]) => <div key={label}><dt>{label}</dt><dd>{stellarNumber(stellarAmount(value),true)}</dd></div>)}</dl>
    </>}
  </StellarCard>;
}

export function StellarFundsOverview({data, loading, error, fetching, updatedAt, retry}: {
  data: any; loading: boolean; error: unknown; fetching: boolean; updatedAt: number; retry: () => unknown;
}) {
  return <section className="st-funds-overview" aria-label="Broker margin overview">
    <header className="st-funds-heading"><div><p className="st-eyebrow">CAPITAL &amp; MARGINS</p><h2>Your available capital</h2><p>Equity and commodity balances reported by the connected broker.</p></div>
      <StellarInfo label="About broker margins">Utilisation is used margin divided by available plus used margin. Missing values are unavailable. Transfers are managed through your broker.</StellarInfo></header>
    <div className="st-ledger-context"><StellarSnapshot updatedAt={updatedAt} hasData={data != null} error={error} fetching={fetching}/><button type="button" className="st-button" disabled={fetching} onClick={() => void retry()}>{fetching ? 'Refreshing…' : 'Refresh margins'}</button></div>
    {error != null && <div className="st-read-error" role="alert"><strong>Broker margins unavailable.</strong><p>{data ? 'Showing the last known snapshot. These balances may have changed.' : 'Balances are unknown until the broker responds.'}</p><button type="button" className="st-button" disabled={fetching} onClick={() => void retry()}>Retry margins</button></div>}
    {loading && !data ? <StellarSkeleton lines={8}/> : data ? <div className="st-funds-grid"><MarginSegment name="Equity" index="01" info={data.equity}/><MarginSegment name="Commodity" index="02" info={data.commodity}/></div> : !error && <StellarEmpty title="Waiting for broker margins" detail="Balances appear after a successful broker response."/>}
    <p className="st-ledger-note">All amounts in INR. Add or withdraw funds through the connected broker’s own application.</p>
  </section>;
}
