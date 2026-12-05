import {lazy, Suspense, useEffect, useMemo, useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {useKiteResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import {useKiteStatus} from '../../hooks/useKite';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import {effectiveLicensedResearchVersion,capabilityAllowed} from '../../store/licensePolicy';
import {Glyph} from '../../art/glyphs/Glyph';
import {useView} from '../../store/useViewStore';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import {FuturesFlowPane} from './FuturesFlowPane';
import {openSettingsSection} from '../../components/kite/config/registry';
import {effectiveResearchVersion, type ResearchSurface} from './versionRouting';
import {indiaMarketDate, isResearchFuturesMaster, type ResearchFuturesMaster, analyzeVisibleChain, expectedResearchOptionExchange, freshResearchSourceTime, futuresUniverseForEnabledExchanges, type DerivativesExchange} from './model';
import './optionsIntelligence.css';
import {PcrResearchRadar} from './PcrResearchRadar';
import {ResearchSourceShell} from '../brokers/ResearchSourceShell';

const ResearchHistory=lazy(()=>import('../research-workspace/ResearchWorkspace').then(m=>({default:m.ResearchWorkspace})));
const KiteMarketData=lazy(()=>import('../../components/kite/MarketDataPane').then(m=>({default:m.MarketDataPane})));
const KiteOiView=lazy(()=>import('../../components/kite/OIView').then(m=>({default:m.OIView})));
const AllFuturesBoard=lazy(()=>import('./AllFuturesBoard').then(m=>({default:m.AllFuturesBoard})));
const VolatilitySmilePane=lazy(()=>import('./VolatilitySmilePane').then(m=>({default:m.VolatilitySmilePane})));
type Screen = 'all' | 'chain' | 'flow' | 'workspace';
const fmt = (value: number) => new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2}).format(value);
const validSymbol = (name: string) => /^[A-Z0-9 .&_/-]{1,50}$/.test(name);

async function getContracts(exchange: DerivativesExchange,accountId:string): Promise<ResearchFuturesMaster> {
  const data=await api.get<unknown>('/api/v1/kite/research-futures?exchange=' + exchange+'&account_id='+encodeURIComponent(accountId));
  if(!isResearchFuturesMaster(data,exchange,accountId))throw new Error('Research master account, exchange or source metadata was not confirmed.');
  return data;
}

type PaneProps={initialScreen?:Screen;researchSurface?:ResearchSurface;initialSymbol?:string};
export function OptionsIntelligencePane(props:PaneProps={}) {return <ResearchSourceShell><KiteResearchPane {...props}/></ResearchSourceShell>;}

function KiteResearchPane(props:PaneProps={}) {
  const broker=useKiteStatus();
  const book=useView();
  return <AccountResearchPane key={book+':'+(broker.data?.account_id??'')} {...props}/>;
}

function AccountResearchPane({initialScreen='all',researchSurface='chain-oi',initialSymbol='NIFTY 50'}:{initialScreen?:Screen;researchSurface?:ResearchSurface;initialSymbol?:string}={}) {
  const versions=useExperienceOptions(s=>s.options.featureVersions);
  const commercialUseEnabled=useExperienceOptions(s=>s.options.commercialUseEnabled);
  const globalExtendedVersionEnabled=useExperienceOptions(s=>s.options.extendedVersionEnabled);
  // PCR is explicitly selected by its own workspace, not the global preference.
  const extendedVersionEnabled=researchSurface==='pcr'||globalExtendedVersionEnabled;
  const effectiveChainVersion=researchSurface==='pcr'
    ? (capabilityAllowed('sterling-pcr',commercialUseEnabled)?'enhanced':null)
    : effectiveResearchVersion(researchSurface,versions,commercialUseEnabled,extendedVersionEnabled);
  const effectiveFnoVersion=effectiveLicensedResearchVersion('fno',versions.fno,commercialUseEnabled,extendedVersionEnabled);
  const book = useView();
  const brokerResearch = book === 'live';
  const broker = useKiteStatus();
  const brokerAccountId=broker.data?.account_id??'';
  const brokerVerified = brokerResearch && broker.data?.connected === true && Boolean(brokerAccountId);
  const [screen, setScreen] = useState<Screen>(initialScreen);
  const [historyOpened,setHistoryOpened]=useState(initialScreen==='workspace');
  const [loadUniverse, setLoadUniverse] = useState(false);
  const [symbol, setSymbol] = useState(initialSymbol);
  const [symbolInput, setSymbolInput] = useState(initialSymbol);
  const [expiryChoice, setExpiryChoice] = useState('');
  const [search, setSearch] = useState('');
  const [exchange, setExchange] = useState<'ALL' | DerivativesExchange>('ALL');
  const [shown, setShown] = useState(80);
  const [depth, setDepth] = useState(true);
  const [tilt, setTilt] = useState(24);
  const [yaw, setYaw] = useState(-8);
  const [researchClock,setResearchClock]=useState(()=>Date.now());
  useEffect(()=>{
    if(!extendedVersionEnabled)return;
    const updateClock=()=>setResearchClock(Date.now());
    const timer=setInterval(updateClock,30_000);
    // Browser timers may pause while the device sleeps or the tab is hidden.
    window.addEventListener('focus',updateClock);
    document.addEventListener('visibilitychange',updateClock);
    return ()=>{
      clearInterval(timer);
      window.removeEventListener('focus',updateClock);
      document.removeEventListener('visibilitychange',updateClock);
    };
  },[extendedVersionEnabled,screen]);
  // A disabled exchange must neither trigger broker requests nor expose cached rows.
  const enabledExchanges = useKiteExchanges();
  const nfoEnabled = enabledExchanges.includes('NFO');
  const bfoEnabled = enabledExchanges.includes('BFO');
  const nfo = useQuery({queryKey:['kite-options-intelligence',brokerAccountId,'instruments','NFO'],
    queryFn:()=>getContracts('NFO',brokerAccountId),enabled:extendedVersionEnabled && screen!=='workspace' && loadUniverse && brokerVerified && nfoEnabled && effectiveFnoVersion==='enhanced',staleTime:300_000,
    retry:false,refetchOnWindowFocus:false});
  const bfo = useQuery({queryKey:['kite-options-intelligence',brokerAccountId,'instruments','BFO'],
    queryFn:()=>getContracts('BFO',brokerAccountId),enabled:extendedVersionEnabled && screen!=='workspace' && loadUniverse && brokerVerified && bfoEnabled && effectiveFnoVersion==='enhanced',staleTime:300_000,
    retry:false,refetchOnWindowFocus:false});
  // React Query retains data after a rejected refetch. That cache cannot
  // certify the current scope, especially after an identity/source rejection.
  const nfoMaster=!nfo.isError&&isResearchFuturesMaster(nfo.data,'NFO',brokerAccountId)?nfo.data:undefined;
  const bfoMaster=!bfo.isError&&isResearchFuturesMaster(bfo.data,'BFO',brokerAccountId)?bfo.data:undefined;
  const mastersFetching=(nfoEnabled&&nfo.isFetching)||(bfoEnabled&&bfo.isFetching);
  const mastersUnavailable=(nfoEnabled&&(nfo.isError||(nfo.data!==undefined&&!nfoMaster)))||
    (bfoEnabled&&(bfo.isError||(bfo.data!==undefined&&!bfoMaster)));
  const masterAdmissionScope=String(Boolean(nfoMaster))+':'+String(Boolean(bfoMaster));
  const marketDate=indiaMarketDate(new Date());
  const universe = useMemo(() => futuresUniverseForEnabledExchanges(
    {NFO:nfoMaster,BFO:bfoMaster}, {NFO:nfoEnabled,BFO:bfoEnabled},marketDate,
  ),[nfoMaster,bfoMaster,nfoEnabled,bfoEnabled,marketDate]);
  const coverageComplete = universe.complete && nfoEnabled && bfoEnabled;
  const names = useMemo(() => {
    const term = search.trim().toUpperCase();
    return universe.items.filter(row=>(exchange==='ALL'||row.exchange===exchange) &&
      (!term || row.underlying.includes(term) || row.contract.includes(term)));
  },[search,exchange,universe.items]);
  const expectedVenue=expectedResearchOptionExchange(symbol,universe.items);
  const bfoResearchExpected=expectedVenue==='BFO';
  const chainExchangeEnabled=expectedVenue==='BFO'?bfoEnabled:nfoEnabled;
  const exchangeScope=String(nfoEnabled)+':'+String(bfoEnabled);
  const [monitorScope,setMonitorScope]=useState('');
  const currentMonitorScope=JSON.stringify([brokerAccountId,expectedVenue,symbol,marketDate]);
  const monitorAllowed=researchSurface==='pcr'&&screen==='chain'&&brokerVerified&&chainExchangeEnabled&&effectiveChainVersion==='enhanced'&&extendedVersionEnabled;
  const monitorEnabled=monitorAllowed&&monitorScope===currentMonitorScope;
  useEffect(()=>{setMonitorScope(previous=>monitorAllowed&&previous===currentMonitorScope?previous:'');},[monitorAllowed,currentMonitorScope]);
  const chainQuery=useKiteResearchOptionChain(
    symbol,
    extendedVersionEnabled && brokerVerified && screen==='chain' &&
      effectiveChainVersion==='enhanced' && chainExchangeEnabled && validSymbol(symbol),
    brokerAccountId,monitorEnabled,
  );
  const chainVenueValid=chainQuery.data?.account_id===brokerAccountId &&
    chainQuery.data?.research_adapter_version===1 &&
    chainQuery.data?.option_exchange===expectedVenue;
  const chainSourceFresh=freshResearchSourceTime(
    chainQuery.data?.oldest_quote_timestamp_ms,
    Math.max(Date.now(),researchClock,chainQuery.dataUpdatedAt),
  );
  const chain=chainExchangeEnabled && chainVenueValid && chainSourceFresh && !chainQuery.isError
    ?chainQuery.data:undefined;
  const expiry = chain?.expiries?.some(row=>row.date===expiryChoice)
    ? expiryChoice : chain?.expiries?.[0]?.date ?? '';
  const metrics = useMemo(() => analyzeVisibleChain(
    Array.isArray(chain?.chain?.[expiry]) ? chain.chain[expiry] : []),
    [chain,expiry]);
  const chartRows = useMemo(() => {
    if (!metrics) return [];
    const index = metrics.rows.reduce((best,row,i,all) =>
      Math.abs(row.strike-(chain?.atm_strike ?? 0)) <
        Math.abs(all[best].strike-(chain?.atm_strike ?? 0)) ? i : best,0);
    return metrics.rows.slice(Math.max(0,index-14),Math.max(0,index-14)+29);
  },[chain?.atm_strike,metrics]);
  const ceiling = Math.max(1,...chartRows.map(row=>Math.max(row.callOi,row.putOi)));
  const select = (underlying: string) => {
    setSymbol(underlying);setSymbolInput(underlying);setExpiryChoice('');setScreen('chain');
  };
  if (!extendedVersionEnabled) return <section className="options-lab" aria-label="Sterling extended research disabled"><p role="status" className="options-lab-empty">Extended Version is disabled. Existing Sterling KITE research remains available; turn on Extended Version in Settings to open this new module.</p></section>;
  if (!brokerResearch) return <section className="options-lab" aria-label="Sterling options intelligence"><div className="options-lab-empty" role="status"><h2>Broker research view required</h2><p>This research tool uses account-scoped broker data. Switch to the Broker book through Sterling's existing account selector. No order, execution setting or simulated trade is changed.</p></div></section>;
  if (!brokerVerified) return <section className="options-lab" aria-label="Sterling options intelligence"><div className="options-lab-empty" role="status"><h2>Broker connection not verified</h2><p>{broker.isFetching?'Checking the active KITE session…':broker.data?.transient?'Unable to verify broker access due to a temporary connection problem. Your credentials have not been changed.':'Connect an authorized KITE session before loading broker data.'}</p><button type="button" className="options-lab-secondary" disabled={broker.isFetching} onClick={()=>void broker.refetch()}>Retry status</button></div></section>;
  return <section className="options-lab" aria-label="Sterling options intelligence">
    <header className="options-lab-hero">
      <div><p className="options-lab-eyebrow"><Glyph name="chart" size={16}/> KITE / RESEARCH / ORIGINAL STERLING MODULE</p>
        <h2>Options Intelligence</h2>
        <p>Explore exchange-listed futures and inspect option positioning using the existing authenticated KITE data path.</p>
        <div className="options-lab-tags"><span>Read-only</span><span>Zero order actions</span><span>Original implementation</span></div>
      </div>
      <div className="options-lab-orbit" aria-hidden="true"><div className="options-lab-orbit-core">OI</div><i/><i/><i/></div>
    </header>
    <nav className="options-lab-tabs" aria-label="Options intelligence views">
      <button type="button" aria-current={screen==='all'?'page':undefined} onClick={()=>setScreen('all')}>
        <Glyph name="layers" size={16}/> All F&amp;O</button>
      <button type="button" aria-current={screen==='chain'?'page':undefined} onClick={()=>setScreen('chain')}>
        <Glyph name="chart" size={16}/> Chain &amp; OI</button>
      <button type="button" aria-current={screen==='flow'?'page':undefined} onClick={()=>setScreen('flow')}><Glyph name="trend-up" size={16}/> Futures Flow</button>
      <button type="button" aria-current={screen==='workspace'?'page':undefined} onClick={()=>{setHistoryOpened(true);setScreen('workspace');}}>Research history</button>
      {researchSurface!=='pcr'&&<button type="button" className="options-lab-version-link" onClick={()=>openSettingsSection('featureVersions')}><Glyph name="settings" size={16}/> Feature Versions</button>}
      <label className="options-lab-depth"><input type="checkbox" checked={depth} onChange={event=>setDepth(event.target.checked)}/> Dimensional view</label>
    </nav>
    {historyOpened&&<div hidden={screen!=='workspace'}><Suspense fallback={<p role="status">Loading research history…</p>}><ResearchHistory accountId={brokerAccountId}/></Suspense></div>}
    {screen==='workspace'?null: screen==='all' && effectiveFnoVersion===null ? <p role="alert" className="options-lab-empty">No licensed All F&amp;O implementation is available in this usage mode. Change your licence eligibility or choose an allowed feature.</p> : screen==='all' && effectiveFnoVersion==='kite' ? <section className="options-lab-workspace" aria-label="KITE instrument-search version"><p className="options-lab-note">KITE version selected in Settings → Feature Versions. This is the existing instrument-search and quote workflow; it does not certify full exchange-wide All F&amp;O coverage.</p><Suspense fallback={<p role="status">Loading KITE market-data tools…</p>}><KiteMarketData /></Suspense></section> : screen==='all' ? <div className="options-lab-workspace">
      <div className="options-lab-overview">
        <div><h3>All F&amp;O underlyings</h3><p>Deduplicated active futures from authenticated NFO and BFO broker instrument masters. Coverage is relative to each returned master, not certified exchange completeness.</p></div>
        <button type="button" onClick={()=>{setLoadUniverse(true);if(loadUniverse){if(nfoEnabled)void nfo.refetch();if(bfoEnabled)void bfo.refetch();}}}
          disabled={mastersFetching} className="options-lab-primary">
          <Glyph name="refresh" size={15}/>{mastersFetching?'Loading instruments…':loadUniverse?'Refresh universe':'Load All F&O'}
        </button>
      </div>
      {loadUniverse && <div role="status" className="options-lab-provenance">
        {mastersFetching?'Broker instrument master is loading.':mastersUnavailable
          ? 'Partial data: at least one exchange request failed.'
          : coverageComplete?'Both returned broker instrument masters enumerated without search-result truncation.':'Broker-master enumeration unverified. Check source integrity and enabled NFO/BFO exchange filters.'}
        {nfoEnabled && bfoEnabled && nfoMaster && bfoMaster && !mastersUnavailable && nfo.dataUpdatedAt>0 && bfo.dataUpdatedAt>0 && <span> Fetched {new Date(Math.min(nfo.dataUpdatedAt,bfo.dataUpdatedAt)).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</span>}
      </div>}
      {(mastersUnavailable) && <p role="alert">At least one enabled exchange master could not be verified. Its cached instruments are hidden. Retry the master refresh; no sample instruments are substituted.</p>}
      {!loadUniverse && <div className="options-lab-empty">Load the authenticated instrument master to discover F&amp;O symbols. No market data is fetched automatically.</div>}
      {loadUniverse && <>
        <div className="options-lab-filters">
          <label>Search underlying<input type="search" value={search} placeholder="NIFTY, RELIANCE, SENSEX…" onChange={event=>{setSearch(event.target.value);setShown(80);}}/></label>
          <label>Exchange<select value={exchange} onChange={event=>{setExchange(event.target.value as typeof exchange);setShown(80);}}><option value="ALL">NFO + BFO</option><option value="NFO">NFO</option><option value="BFO">BFO</option></select></label>
        </div>
        <div className="options-lab-count">{names.length.toLocaleString('en-IN')} matching futures underlyings {coverageComplete?'(broker-master listings enumerated)':'(coverage unverified)'}</div>
        {universe.items.length>0&&<Suspense fallback={<p role="status">Loading the futures breadth inspector…</p>}><AllFuturesBoard key={brokerAccountId+':'+exchangeScope+':'+marketDate+':'+masterAdmissionScope+':'+nfo.dataUpdatedAt+':'+bfo.dataUpdatedAt} accountId={brokerAccountId} universe={names} complete={coverageComplete&&names.length===universe.items.length} onInspect={select}/></Suspense>}
        <div className="options-lab-universe">
          {names.slice(0,shown).map(item=><button key={item.key} type="button" onClick={()=>select(item.underlying)}
            className="options-lab-symbol" title={'Inspect '+item.underlying+' option chain'}>
            <strong>{item.underlying}</strong><small>{item.exchange} · nearest future {item.expiry}</small><Glyph name="arrow-right" size={15}/></button>)}
        </div>
        {shown<names.length && <button type="button" className="options-lab-secondary" onClick={()=>setShown(value=>value+80)}>Show more ({names.length-shown} remaining)</button>}
        {universe.notes.map(note=><p className="options-lab-note" key={note}>{note}</p>)}
      </>}
    </div> : screen==='flow' && capabilityAllowed('sterling-flow',commercialUseEnabled) ? <FuturesFlowPane key={brokerAccountId+':'+exchangeScope+':'+marketDate+':'+masterAdmissionScope+':'+nfo.dataUpdatedAt+':'+bfo.dataUpdatedAt} accountId={brokerAccountId} universe={universe.items} loaded={loadUniverse} complete={coverageComplete} onLoad={()=>setLoadUniverse(true)}/> : screen==='flow' ? <p role="alert" className="options-lab-empty">Futures positioning is disabled in the selected usage mode because no authorized implementation is available.</p> : <div className="options-lab-workspace">
      <div className="options-lab-overview">
        <div><h3>Option chain and open interest</h3><p>Selected-expiry analytics. Positioning is descriptive, not an order recommendation.</p></div>
        <form className="options-lab-symbol-search" onSubmit={event=>{event.preventDefault();if(validSymbol(symbolInput)){setSymbol(symbolInput);setExpiryChoice('');}}}>
          <label className="options-lab-symbol-input">Underlying<input aria-label="Underlying symbol" value={symbolInput} maxLength={50} onChange={event=>setSymbolInput(event.target.value.toUpperCase())}/></label>
          <button type="submit" className="options-lab-primary" disabled={!validSymbol(symbolInput)}>Inspect</button>
        </form>
      </div>
      {!validSymbol(symbolInput) && <p role="alert">Use a valid exchange underlying symbol.</p>}
      {!chainExchangeEnabled&&<p role="status">The selected options exchange is disabled in Exchange Filters. Cached research is hidden.</p>}
      {effectiveChainVersion==='enhanced'&&<button type="button" className="options-lab-secondary"
        onClick={()=>{setResearchClock(Date.now());void chainQuery.refetch();}}
        disabled={!brokerVerified||!chainExchangeEnabled||!validSymbol(symbol)||chainQuery.isFetching}>
        Refresh source-timestamped research
      </button>}
      {effectiveChainVersion==='enhanced'&&chainQuery.isSuccess&&!chainVenueValid&&<p role="alert" className="options-lab-note">The research response is missing supported adapter metadata or reports a different account or options exchange. No unverified metrics are shown.</p>}
      {effectiveChainVersion==='enhanced'&&chainQuery.data&&chainVenueValid&&!chainSourceFresh&&<p role="alert" className="options-lab-note">The broker's oldest returned quote timestamp is absent or expired. Previously displayed metrics are hidden; refresh the research snapshot to check for current data.</p>}
      {bfoResearchExpected&&chainQuery.isFetching&&<p role="status" className="options-lab-note">Verifying BFO option-chain source and exchange identity…</p>}
      {chainQuery.isFetching && <p role="status">Fetching strikes from the connected KITE account…</p>}
      {chainQuery.isError && <p role="alert">Option chain unavailable. {chainQuery.error?.message ?? 'Broker data missing.'} No synthetic prices shown.</p>}
      {chain && <div className="options-lab-provenance">
        Source: Sterling Extended read-only option-chain endpoint · Exchange {chain.option_exchange} · Oldest quote {new Date(chain.oldest_quote_timestamp_ms!).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST · Coverage: returned strikes/expiries only
      </div>}
      {chain && <label className="options-lab-expiry">Expiry<select value={expiry} onChange={event=>setExpiryChoice(event.target.value)} aria-label="Option expiry">
        {(chain.expiries??[]).map(item=><option key={item.date} value={item.date}>{item.label} · {item.date}</option>)}
      </select></label>}
      {researchSurface==='pcr'&&effectiveChainVersion==='enhanced'&&chainExchangeEnabled&&<label><input type="checkbox" checked={monitorEnabled} onChange={e=>setMonitorScope(e.target.checked?currentMonitorScope:'')}/> Monitor snapshots every 30 seconds (visible tab only; not streaming)</label>}
      {researchSurface==='pcr'&&effectiveChainVersion==='enhanced'&&
        <PcrResearchRadar key={brokerAccountId+':'+expectedVenue+':'+symbol+':'+expiry+':'+marketDate}
          chain={chainQuery.isFetching?undefined:chain} expiry={expiry} marketDate={marketDate} now={Math.max(Date.now(),researchClock)}
          archiveScope={brokerVerified&&chainExchangeEnabled&&validSymbol(symbol)?{account:brokerAccountId,underlying:symbol.trim().toUpperCase().replace(/^(NSE|BSE):/,''),venue:expectedVenue}:undefined}/>}
      {!chainExchangeEnabled ? null : bfoResearchExpected&&effectiveChainVersion==='kite' ? <p role="status">The native KITE OI view has not been verified for BFO. Select Sterling Enhanced OI to inspect an exchange-attested read-only BFO research chain without changing KITE order controls.</p> : effectiveChainVersion===null ? <p role="alert">The selected OI implementation is not permitted in this usage mode. No data has been shown.</p> : effectiveChainVersion==='kite' ? (symbol ? <section aria-label="KITE open interest version"><p className="options-lab-note">KITE original OI interface, selected in Settings → Feature Versions. It uses its own expiry controls and observed-session comparison rules.</p><Suspense fallback={<p role="status">Loading KITE OI view…</p>}><KiteOiView symbol={symbol} mode="total" allowPlaceholder={false} /></Suspense></section> : <p role="status">No verified option-chain data available to display in the KITE OI view. Placeholder data is not permitted here.</p>) : metrics ? <>
        <div className="options-lab-metrics" data-depth={depth}>
          <div><span>Call OI</span><strong>{fmt(metrics.callOi)}</strong></div>
          <div><span>Put OI</span><strong>{fmt(metrics.putOi)}</strong></div>
          <div><span>Put / call OI</span><strong>{metrics.pcr==null?'Unavailable':metrics.pcr.toFixed(3)}</strong></div>
          <div><span>Visible-strike max pain</span><strong>{metrics.maxPainVisible==null?'Unavailable':fmt(metrics.maxPainVisible)}</strong></div>
          <div><span>Call OI wall</span><strong>{metrics.callWall==null?'Unavailable':fmt(metrics.callWall)}</strong></div>
          <div><span>Put OI wall</span><strong>{metrics.putWall==null?'Unavailable':fmt(metrics.putWall)}</strong></div>
        </div>
        <div className="options-lab-graph" data-depth={depth}>
          <h3>Open-interest geometry <small>Up to 29 near-ATM strikes · no synthetic data</small></h3>
          <div className="options-lab-legend"><span>Call OI</span><span>Put OI</span></div>
          {depth&&<div className="options-lab-geometry-controls"><label>Inclination <input type="range" aria-label="OI graph inclination" min="0" max="48" value={tilt} onChange={event=>setTilt(Number(event.target.value))}/>{tilt}°</label><label>Rotation <input type="range" aria-label="OI graph rotation" min="-18" max="18" value={yaw} onChange={event=>setYaw(Number(event.target.value))}/>{yaw}°</label><button type="button" className="options-lab-secondary" onClick={()=>{setTilt(24);setYaw(-8);}}>Reset view</button></div>}
          <div className="options-lab-bars" data-depth={depth} style={{transform:depth ? 'perspective(1100px) rotateX('+tilt+'deg) rotateZ('+yaw+'deg)' : undefined}} role="img" aria-label="Call and put open interest by strike for selected expiry">
            {chartRows.map(row=><div className="options-lab-strike" key={row.strike}>
              <span className="options-lab-call" title={'Call OI '+fmt(row.callOi)} style={{height:(100*row.callOi/ceiling)+'%'}}/>
              <span className="options-lab-put" title={'Put OI '+fmt(row.putOi)} style={{height:(100*row.putOi/ceiling)+'%'}}/>
              <small>{fmt(row.strike)}</small>
            </div>)}
          </div>
        </div>
        <p className="options-lab-note">The dimensional geometry shows the same underlying OI values without changing calculations; inclination and rotation are visual only. OI/PCR, walls and max pain use only returned strikes. Full-market GEX requires independently verified lot sizes, Greeks and convention; order flow requires synchronized futures observations. Neither is inferred from incomplete data.</p>
      </> : chainQuery.isSuccess && <p role="alert">No trustworthy OI metrics for this expiry. Invalid or missing inputs are rejected.</p>}
      {effectiveChainVersion==='enhanced'&&chain&&expiry&&Array.isArray(chain.chain?.[expiry])&&
        <Suspense fallback={<p role="status">Loading observed volatility analysis…</p>}>
          <VolatilitySmilePane key={symbol+':'+expiry} rows={chain.chain[expiry]} expiry={expiry}/>
        </Suspense>}
    </div>}
    <details className="options-lab-boundary"><summary>Coverage and safety boundaries</summary>
      <p>Available: interactive All F&amp;O discovery, bounded manually sampled futures breadth, exchange/search filters, per-symbol expiry selection, observed IV-by-strike visualization, visible-strike OI, PCR, OI walls, limited max pain, and manual timestamp-verified futures positioning samples.</p>
      <p>The Research history workspace provides captured-history studies and explicit model exposure proxies. Continuous market-wide order flow, actual dealer ownership and unrestricted upstream code are not certified. Standalone strategy/payoff tools are removed from this research scope.</p>
      <p>The research views read broker data and save observations only when requested. They never authorize an order or change trade settings. When you select the existing KITE market-data view, its original local watchlist interactions remain available. Neither mode bypasses backend access controls.</p>
    </details>
  </section>;
}
