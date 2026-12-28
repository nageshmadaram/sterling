import {ArcOverview} from '../../studio/previewParity/PreviewLayout';
import {useEditionStore} from '../../studio/editionStore';
import {useMemo, useState} from 'react';
import {useKiteStatus, useKiteMargins, useKiteHoldings, useKitePositions, useKiteQuote, useKiteIPOs, useKiteCorporateActions} from '../../hooks/useKite';
import {useCandles} from '../../hooks/useCandles';
import {useLiveStatus} from '../../hooks/useLiveStatus';
import {useEngineActivity} from '../../hooks/useSterlingKiteEngine';
import {finiteValue, holdingTotals, openPosition, positionPnl, quoteChangePercent, dashboardState, type DashboardState} from '../kite/dashboardData';
import {Glyph} from '../../art/glyphs/Glyph';
import {StellarBadge, StellarCard, StellarEmpty, StellarInfo, StellarMeter, StellarSkeleton, stellarNumber, type StellarTone} from './StellarUI';
import {useObservationFreshness, STELLAR_ACCOUNT_MAX_AGE_MS, STELLAR_CONTROL_MAX_AGE_MS, STELLAR_CALENDAR_MAX_AGE_MS} from './useObservationFreshness';

const open = (detail: string) => window.dispatchEvent(new CustomEvent('kite-nav-click', {detail}));
const symbolOf = (row: Record<string, unknown>) => {
  const symbol = String(row.tradingsymbol || row.symbol || row.instrument || '');
  return !symbol ? '' : symbol.includes(':') ? symbol : `${row.exchange || 'NSE'}:${symbol}`;
};
const labelOf = (row: Record<string, unknown>) => symbolOf(row).split(':').at(-1) || 'Instrument';
const toneOf = (value: number | null): StellarTone => value === null || value === 0 ? 'neutral' : value > 0 ? 'positive' : 'negative';
const stateBadge = (state: DashboardState) => state === 'ready' ? null : <StellarBadge dot tone="warning">{state === 'stale' ? 'Stale' : state === 'offline' ? 'Disconnected' : state === 'loading' ? 'Loading' : 'Unavailable'}</StellarBadge>;
function Metric({label, value, state, tone = 'neutral', currency = true}: {label: string; value: number | null; state: DashboardState; tone?: StellarTone; currency?: boolean}) {
  const unavailable = state === 'unavailable' || (state === 'ready' && value === null);
  const badge = state === 'stale' ? 'Stale' : unavailable ? 'Unavailable' : null;
  return <section className="st-metric" aria-label={label}><span className="st-micro">{label}</span>{state === 'loading' ? <StellarSkeleton lines={1}/> : <strong className="st-number" data-tone={tone}>{stellarNumber(state === 'offline' || state === 'unavailable' ? null : value, currency)}</strong>}{badge && <StellarBadge tone="warning">{badge}</StellarBadge>}</section>;
}
function SourceState({state, label, retry}: {state: DashboardState; label: string; retry: () => unknown}) {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  if (state === 'loading') return <StellarSkeleton/>;
  if (state === 'offline') return <StellarEmpty icon="connect" title={`Connect to see ${label}`} detail={studio?"Broker data is unavailable.":"No broker values are confirmed for this book."} action={<button type="button" className="st-button" onClick={() => open('connect')}>Connect<Glyph name="arrow-right" size={14}/></button>}/>;
  if (state === 'unavailable') return <StellarEmpty title={`${label.charAt(0).toUpperCase() + label.slice(1)} unavailable`} detail={studio?"No data received.":"Missing values are not treated as zero."} action={<button type="button" className="st-button" onClick={retry}>Retry<Glyph name="refresh" size={14}/></button>}/>;
  return state === 'stale' ? <p className="st-inline-warning" role="status"><Glyph name="alert" size={15}/>{studio?'Saved data · freshness unconfirmed':'This snapshot is no longer confirmed fresh. Cached data remains visible.'}</p> : null;
}

export function StellarMarketHistory() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const history = useCandles('NSE:NIFTY 50', 'D', 260);
  const [range, setRange] = useState<'1m' | '3m' | '1y'>('3m');
  const [hover, setHover] = useState<number | null>(null);
  const all = useMemo(() => {
    const rows = (Array.isArray(history.data) ? history.data : []).filter(row => row && typeof row === 'object').map(row => ({time:finiteValue(row.time),value:finiteValue(row.close)}))
      .filter((row): row is {time:number;value:number} => row.time !== null && row.value !== null)
      .sort((a,b) => a.time - b.time);
    return rows.filter((row,index) => index === rows.length - 1 || row.time !== rows[index + 1].time);
  }, [history.data]);
  const data = useMemo(() => {
    if (!all.length) return [];
    const cutoff = new Date(all.at(-1)!.time * 1000);
    cutoff.setUTCMonth(cutoff.getUTCMonth() - (range === '1m' ? 1 : range === '3m' ? 3 : 12));
    return all.filter(row => row.time >= cutoff.getTime() / 1000);
  }, [all, range]);
  const last = data.at(-1), first = data[0];
  const stale = history.isError || (Array.isArray(history.data) && history.data.some(row => row?.stale === true));
  const selected = hover === null ? last : data[Math.min(data.length - 1,hover)];
  const change = first && last && first.value !== 0 ? (last.value - first.value) / first.value * 100 : null;
  const values = data.map(row => row.value);
  const low = values.length ? Math.min(...values) : 0, high = values.length ? Math.max(...values) : 0;
  const spread = high - low || Math.max(1,Math.abs(high) * .01);
  const points = data.map((row,index) => `${(index / Math.max(1,data.length - 1) * 584 + 8).toFixed(2)},${(162 - (row.value - low) / spread * 144).toFixed(2)}`).join(' ');
  const date = (time: number) => new Date(time * 1000).toLocaleDateString('en-IN',{day:'2-digit',month:'short',year:'numeric',timeZone:'Asia/Kolkata'});
  return <StellarCard title="NIFTY 50" className="st-dashboard-history" action={<label className="st-inline-select-label"><span className="st-sr-only">Chart period</span><select className="st-inline-select" aria-label="Chart period" value={range} onChange={event => {setRange(event.currentTarget.value as '1m' | '3m' | '1y');setHover(null);}}><option value="1m">1 month</option><option value="3m">3 months</option><option value="1y">1 year</option></select></label>}>
    {history.isLoading ? <StellarSkeleton lines={5}/> : !data.length ? <StellarEmpty icon="chart" title="Market history unavailable" detail={studio?"No history received.":"The daily feed has not returned any prices. No chart is inferred."} action={<button type="button" className="st-button" onClick={() => void history.refetch()}>Retry history</button>}/> : <>
      {stale && <p className="st-inline-warning" role="status">{studio?'Saved history · freshness unconfirmed':'Stored history snapshot. The feed could not confirm fresh history.'}</p>}
      <div className="st-chart-summary"><div><strong className="st-number">{stellarNumber(selected?.value ?? null)}</strong><span>{selected ? date(selected.time) : ''}</span></div><StellarBadge tone={toneOf(change)}>{change === null ? 'Change unavailable' : `${change >= 0 ? '+' : ''}${change.toFixed(2)}%`}</StellarBadge></div>
      <div className={`st-history-plot${studio?' chartbox':''}`} role={studio?'group':'img'} tabIndex={studio?0:undefined} aria-roledescription={studio?'interactive chart':undefined} aria-label={`NIFTY 50, ${data.length} daily observations. Latest ${stellarNumber(last?.value ?? null)}. Period change ${change === null ? 'unavailable' : `${change.toFixed(2)} percent`}.${studio?' Use arrow keys, Home or End to inspect values. Escape returns to the latest observation.':''}`} onKeyDown={event=>{
        if(!studio||event.ctrlKey||event.altKey||event.metaKey||!['ArrowLeft','ArrowRight','Home','End','Escape'].includes(event.key))return;
        event.preventDefault();const current=hover??data.length-1;
        setHover(event.key==='Escape'?null:event.key==='Home'?0:event.key==='End'?data.length-1:Math.max(0,Math.min(data.length-1,current+(event.key==='ArrowLeft'?-1:1))));
      }}>
        <svg aria-hidden={studio||undefined} viewBox="0 0 600 184" preserveAspectRatio="none" onPointerMove={event => {const rect = event.currentTarget.getBoundingClientRect();setHover(Math.max(0,Math.min(data.length - 1,Math.round((event.clientX - rect.left) / rect.width * (data.length - 1)))));}} onPointerLeave={() => setHover(null)}>
          {[18,66,114,162].map(y => <line key={y} x1="0" x2="600" y1={y} y2={y} className="st-chart-grid"/>)}
          <polygon points={`8,178 ${points} 592,178`} className="st-chart-area"/>
          <polyline points={points} className="st-chart-line"/>
          {hover !== null && data[hover] && <line x1={hover / Math.max(1,data.length - 1) * 584 + 8} x2={hover / Math.max(1,data.length - 1) * 584 + 8} y1="12" y2="178" className="st-chart-crosshair"/>}
        </svg><span className="st-chart-high">{stellarNumber(high)}</span><span className="st-chart-low">{stellarNumber(low)}</span><span className="st-sr-only" role="status" aria-live="polite">{studio&&hover!==null&&selected?`${date(selected.time)}: ${stellarNumber(selected.value)}`:''}</span>
      </div><div className="st-chart-axis"><span>{first && date(first.time)}</span><span>{last && date(last.time)}</span></div>
    </>}
  </StellarCard>;
}

export function StellarDashboard() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const status = useKiteStatus();
  const connected = !status.isError && status.data?.connected === true;
  const margins = useKiteMargins(connected);
  const holdings = useKiteHoldings(connected);
  const positions = useKitePositions(connected);
  const ipos = useKiteIPOs(connected);
  const actions = useKiteCorporateActions(connected);
  const activity = useEngineActivity();
  const safety = useLiveStatus();
  const brokerFresh = useObservationFreshness(status.dataUpdatedAt, STELLAR_ACCOUNT_MAX_AGE_MS);
  const holdingsFresh = useObservationFreshness(holdings.dataUpdatedAt, STELLAR_ACCOUNT_MAX_AGE_MS);
  const positionsFresh = useObservationFreshness(positions.dataUpdatedAt, STELLAR_ACCOUNT_MAX_AGE_MS);
  const marginsFresh = useObservationFreshness(margins.dataUpdatedAt, STELLAR_ACCOUNT_MAX_AGE_MS);
  const safetyFresh = useObservationFreshness(safety.dataUpdatedAt, STELLAR_CONTROL_MAX_AGE_MS);
  const activityFresh = useObservationFreshness(activity.dataUpdatedAt, STELLAR_CONTROL_MAX_AGE_MS);
  const iposFresh = useObservationFreshness(ipos.dataUpdatedAt, STELLAR_CALENDAR_MAX_AGE_MS);
  const actionsFresh = useObservationFreshness(actions.dataUpdatedAt, STELLAR_CALENDAR_MAX_AGE_MS);
  const [bias,setBias] = useState<'all' | 'positive' | 'negative'>('all');
  const holdingsRows = Array.isArray(holdings.data) ? holdings.data : [];
  const positionRows = Array.isArray(positions.data?.net) ? positions.data.net : [];
  const holdState = dashboardState({connected,loading:status.isLoading || holdings.isLoading,error:holdings.isError || !holdingsFresh || !brokerFresh,hasData:Array.isArray(holdings.data)});
  const positionState = dashboardState({connected,loading:status.isLoading || positions.isLoading,error:positions.isError || !positionsFresh || !brokerFresh,hasData:Array.isArray(positions.data?.net)});
  const marginState = dashboardState({connected,loading:status.isLoading || margins.isLoading,error:margins.isError || !marginsFresh || !brokerFresh,hasData:!!margins.data});
  const calendarState = dashboardState({connected,loading:ipos.isLoading || actions.isLoading,error:ipos.isError || actions.isError || !iposFresh || !actionsFresh || !brokerFresh,hasData:Array.isArray(ipos.data) || Array.isArray(actions.data)});
  const totals = holdingTotals(holdingsRows);
  const openRows = positionRows.filter(openPosition);
  const pnlValues = openRows.map(positionPnl);
  const pnl = pnlValues.every(value => value !== null) ? pnlValues.reduce<number>((sum,value) => sum + (value ?? 0),0) : null;
  const available = finiteValue(margins.data?.equity?.net);
  const used = finiteValue(margins.data?.equity?.utilised?.debits);
  const commodityAvailable = finiteValue(margins.data?.commodity?.net);
  const commodityUsed = finiteValue(margins.data?.commodity?.utilised?.debits);
  const symbols = useMemo(() => [...new Set([...holdingsRows,...positionRows].map(symbolOf).filter(Boolean))].slice(0,60), [holdings.data,positions.data]);
  const quotes = useKiteQuote(symbols, connected && symbols.length > 0, 30_000, 'quote');
  const movers = symbols.map(symbol => ({symbol,price:finiteValue(quotes.data?.[symbol]?.last_price),change:quoteChangePercent(quotes.data?.[symbol] || {})}))
    .filter(row => row.price !== null && row.change !== null)
    .filter(row => bias === 'all' || (bias === 'positive' ? row.change! > 0 : row.change! < 0))
    .sort((a,b) => Math.abs(b.change!) - Math.abs(a.change!)).slice(0,8);
  const knownSafety = safetyFresh && !safety.isError && safety.data?.available ? safety.data.status : null;
  const safetyExpired = safety.data?.available === true && safety.dataUpdatedAt > 0 && !safetyFresh;
  const events = [...(Array.isArray(ipos.data) ? ipos.data : []).map(item => ({item,kind:'IPO'})),...(Array.isArray(actions.data) ? actions.data : []).map(item => ({item,kind:'Corporate action'}))].slice(0,5);
  const marketState = activityFresh && !activity.isError ? activity.data?.market_open : undefined;
  return <div className="st-dashboard" data-studio-preview={studio?'v1':undefined} aria-label="Account overview" aria-busy={status.isLoading}>
    {(!connected || !brokerFresh) && <div className="st-connection-notice" role="status"><span>{status.isLoading ? 'Checking broker connection' : status.isError || !brokerFresh ? 'Broker connection unverified' : status.data?.transient ? 'Broker check unavailable' : 'Broker not connected'}</span><button type="button" className="st-button" onClick={() => open('connect')}>Connect</button></div>}
    {studio ? <ArcOverview metricsOnly
      funds={{label:'Available funds',value:stellarNumber(marginState==='ready'||marginState==='stale'?available:null,true),open:()=>open('more')}}
      used={stellarNumber(marginState==='ready'||marginState==='stale'?used:null,true)}
      balanceLabel="Opening balance"
      balance={stellarNumber(marginState==='ready'||marginState==='stale'?finiteValue(margins.data?.equity?.available?.opening_balance):null,true)}
      day={{label:'Open position P&L',value:stellarNumber(positionState==='ready'||positionState==='stale'?pnl:null,true),open:()=>open('positions')}}
      dayIcon={<Glyph name="chart" size={20}/>} sparkline={<span>{positionState==='ready'?'Broker snapshot':positionState}</span>}
      holdings={{label:'Holdings',value:stellarNumber(holdState==='ready'||holdState==='stale'?totals.current:null,true),open:()=>open('holdings')}}
      holdingsIcon={<Glyph name="holdings" size={20}/>} holdingsSummary={holdState==='ready'?`${holdingsRows.length} holdings`:holdState}
      portfolio={null} watchlist={null} signals={null}/>:<div className="st-metric-strip"><Metric label="Available margin" value={available} state={marginState}/><Metric label="Holdings value" value={totals.current} state={holdState}/><Metric label="Open position P&L" value={pnl} tone={toneOf(pnl)} state={positionState}/></div>}
    <div data-studio-preserve className={`st-dashboard-grid st-dashboard-primary${studio?' grid':''}`} >
      <StellarMarketHistory/>
      <StellarCard title="Portfolio" className="st-portfolio-snapshot" action={stateBadge(holdState)}>
        <SourceState state={holdState} label="holdings" retry={() => holdings.refetch()}/>
        {(holdState === 'ready' || holdState === 'stale') && <><dl className="st-portfolio-totals"><div><dt>Invested</dt><dd>{stellarNumber(totals.investment,true)}</dd></div><div><dt>Unrealised P&amp;L</dt><dd data-tone={toneOf(totals.pnl)}>{stellarNumber(totals.pnl,true)}</dd></div></dl>{holdingsRows.length ? <div className="st-table-scroll" tabIndex={0} role="region" aria-label="Portfolio holdings table"><table className="st-data-table"><caption className="st-sr-only">First five portfolio holdings</caption><thead><tr><th>Instrument</th><th>Quantity</th><th>Last price</th><th>Value</th></tr></thead><tbody>{holdingsRows.slice(0,5).map((row,index) => {const quantity=finiteValue(row.quantity),last=finiteValue(row.last_price ?? row.close_price);return <tr key={`${symbolOf(row)}-${index}`}><th scope="row">{labelOf(row)}<small>{row.exchange || 'Exchange unavailable'}</small></th><td>{stellarNumber(quantity)}</td><td>{stellarNumber(last)}</td><td>{stellarNumber(quantity !== null && last !== null ? quantity * last : null,true)}</td></tr>;})}</tbody></table></div> : <StellarEmpty icon="holdings" title="No holdings returned" detail="The connected account returned an empty holdings list."/>}</>}
      </StellarCard>
      <StellarCard title="Execution safeguards" className="st-dashboard-safeguards" action={<StellarBadge dot tone={knownSafety ? 'neutral' : 'warning'}>{knownSafety ? 'Observed' : safetyExpired ? 'Stale' : 'Unverified'}</StellarBadge>}>
        <div className="st-safeguard-list">{[
          {label:'Live routing',value:knownSafety?.liveExecution === false ? 'Off' : knownSafety?.liveExecution === true ? 'Enabled' : 'Unknown',tone:knownSafety?.liveExecution === true ? 'negative' : knownSafety?.liveExecution === false ? 'positive' : 'warning'},
          {label:'Kill switch',value:knownSafety?.killSwitch === true ? 'Engaged' : knownSafety?.killSwitch === false ? 'Released' : 'Unknown',tone:knownSafety?.killSwitch === true ? 'positive' : 'warning'},
          {label:'Safe mode',value:knownSafety?.safeMode.state || 'Unknown',tone:'neutral'},
          {label:'Recovery',value:knownSafety?.recoveryState || 'Unknown',tone:'neutral'},
          {label:'Exposure',value:knownSafety?.exposure.fresh === true ? 'Fresh' : knownSafety?.exposure.fresh === false ? 'Stale' : 'Unknown',tone:knownSafety?.exposure.fresh === true ? 'positive' : 'warning'},
        ].map(row => <div key={row.label}><span>{row.label}</span><StellarBadge tone={row.tone as StellarTone}>{row.value}</StellarBadge></div>)}</div>
      </StellarCard>
    </div>
    <details data-studio-preserve className="st-dashboard-more">
      <summary>More account and market data</summary>
      <div className="st-dashboard-grid st-dashboard-secondary">
      <StellarCard title="Capital allocation" action={<StellarInfo label="About capital allocation">Margin usage is used margin divided by available plus used margin. Missing components remain unavailable.</StellarInfo>}>
        <SourceState state={marginState} label="margins" retry={() => margins.refetch()}/>
        {(marginState === 'ready' || marginState === 'stale') && <div className="st-allocation"><StellarMeter label="Equity margin used" value={used} max={available !== null && used !== null ? available + used : null} tone="warning"/><dl><div><dt>Available</dt><dd>{stellarNumber(available,true)}</dd></div><div><dt>Utilised</dt><dd>{stellarNumber(used,true)}</dd></div></dl><StellarMeter label="Commodity margin used" value={commodityUsed} max={commodityAvailable !== null && commodityUsed !== null ? commodityAvailable + commodityUsed : null} tone="neutral"/><dl><div><dt>Available</dt><dd>{stellarNumber(commodityAvailable,true)}</dd></div><div><dt>Utilised</dt><dd>{stellarNumber(commodityUsed,true)}</dd></div></dl></div>}
        <button className="st-card-link" type="button" onClick={() => open('more')}>View account tools<Glyph name="arrow-right" size={14}/></button>
      </StellarCard>
      <StellarCard title="Portfolio movers" action={<label className="st-inline-select-label"><span className="st-sr-only">Mover direction</span><select className="st-inline-select" aria-label="Mover direction" value={bias} onChange={event => setBias(event.currentTarget.value as 'all' | 'positive' | 'negative')}><option value="all">All</option><option value="positive">Gainers</option><option value="negative">Decliners</option></select></label>}>
        {quotes.isError && <p className="st-inline-warning" role="status">Quote refresh failed. Available prices may be stale.</p>}
        {!connected ? <StellarEmpty icon="chart" title="Portfolio quotes unconfirmed" detail="Connect your broker to see movement in your holdings and positions."/> : !movers.length ? <StellarEmpty icon="chart" title="No matching moves" detail={!symbols.length ? 'Your holdings and positions provide the instruments for this list.' : 'No confirmed quotes match this filter.'}/> : <div className="st-mover-list">{movers.map(row => <div key={row.symbol}><span><strong>{row.symbol.split(':').at(-1)}</strong><small>{row.symbol.split(':')[0]}</small></span><span className="st-number">{stellarNumber(row.price)}</span><StellarBadge tone={toneOf(row.change)}>{row.change! >= 0 ? '+' : ''}{row.change!.toFixed(2)}%</StellarBadge><i className="st-move-indicator" data-tone={toneOf(row.change)}><b style={{width:`${Math.max(2,Math.abs(row.change!) / Math.max(...movers.map(item => Math.abs(item.change!)),1) * 100)}%`}}/></i></div>)}</div>}
      </StellarCard>
      <StellarCard title="Market calendar" action={<StellarBadge dot>{marketState === false ? 'Market closed' : marketState === true ? 'Market open' : 'State unknown'}</StellarBadge>}>
        <SourceState state={calendarState} label="calendar" retry={() => {void ipos.refetch();void actions.refetch();}}/>
        {(calendarState === 'ready' || calendarState === 'stale') && (events.length ? <div className="st-calendar-list">{events.map(({item,kind},index) => <article key={`${kind}-${index}`}><span className="st-calendar-icon"><Glyph name="calendar" size={17}/></span><div><strong>{String(item.name || item.company_name || item.tradingsymbol || item.symbol || 'Exchange event')}</strong><small>{String(item.event || item.purpose || kind)}</small></div><span>{String(item.ex_date || item.open_date || item.date || 'Date unavailable')}</span></article>)}</div> : <StellarEmpty icon="calendar" title="No events returned" detail="The available exchange sources contain no calendar entries."/>)}
      </StellarCard>
      </div>
    </details>
  </div>;
}
