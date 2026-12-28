import {useEffect,useState} from 'react';
import {useEditionStore} from '../../studio/editionStore';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {useKiteResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import {PcrResearchTools} from './PcrResearchTools';
import {freshResearchSourceTime,indiaMarketDate,isResearchFuturesMaster,futuresUniverseForEnabledExchanges,type ResearchFuturesMaster,type DerivativesExchange} from './model';

/** Extended PCR's tools share its compact shell, without the legacy futures workspace. */
export function PcrAnalysisWorkspace({account}:{account:string}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const exchanges=useKiteExchanges(),[underlying,setUnderlying]=useState('NIFTY 50'),[venue,setVenue]=useState<DerivativesExchange>('NFO');
 const [requested,setRequested]=useState(''),[discover,setDiscover]=useState(false),[expiryChoice,setExpiryChoice]=useState(''),[clock,setClock]=useState(Date.now);
 const binding=JSON.stringify([account,venue,underlying]),enabled=exchanges.includes(venue),valid=/^[A-Z0-9 .&_/-]{1,50}$/.test(underlying);
 useEffect(()=>{const update=()=>setClock(Date.now());const timer=setInterval(update,30000);window.addEventListener('focus',update);document.addEventListener('visibilitychange',update);return()=>{clearInterval(timer);window.removeEventListener('focus',update);document.removeEventListener('visibilitychange',update);};},[]);
 const chainQuery=useKiteResearchOptionChain(underlying,enabled&&valid&&requested===binding,account);
 const scoped=enabled&&requested===binding&&!chainQuery.isError&&!chainQuery.isFetching&&chainQuery.data?.account_id===account&&chainQuery.data.research_adapter_version===1&&chainQuery.data.option_exchange===venue;
 const fresh=scoped&&freshResearchSourceTime(chainQuery.data?.oldest_quote_timestamp_ms,Math.max(clock,Date.now(),chainQuery.dataUpdatedAt));
 const chain=fresh?chainQuery.data:undefined;
 const expiry=chain?.expiries?.some(x=>x.date===expiryChoice)?expiryChoice:chain?.expiries?.[0]?.date??expiryChoice;
 const master=(exchange:DerivativesExchange)=>({queryKey:['pcr-analysis-universe',account,exchange],enabled:discover&&exchanges.includes(exchange),retry:false as const,staleTime:300000,refetchOnWindowFocus:false,
  queryFn:async()=>{const x=await api.get<ResearchFuturesMaster>('/api/v1/kite/research-futures?'+new URLSearchParams({account_id:account,exchange}));if(!isResearchFuturesMaster(x,exchange,account))throw Error('Kite universe scope unavailable');return x;}});
 const nfo=useQuery(master('NFO')),bfo=useQuery(master('BFO'));
 const universe=futuresUniverseForEnabledExchanges({NFO:!nfo.isError&&exchanges.includes('NFO')?nfo.data:undefined,BFO:!bfo.isError&&exchanges.includes('BFO')?bfo.data:undefined},{NFO:exchanges.includes('NFO'),BFO:exchanges.includes('BFO')},indiaMarketDate(new Date()));
 function refresh(){if(!valid||!enabled)return;setClock(Date.now());setRequested(binding);if(requested===binding)void chainQuery.refetch();}
 return <section className="pcr-analysis" aria-label="Extended PCR analysis">
  <form className="pcr-analysis-scope" onSubmit={e=>{e.preventDefault();refresh();}}>
   <label>Underlying<input aria-label="PCR analysis underlying" list="pcr-analysis-underlyings" value={underlying} maxLength={50} onChange={e=>{setUnderlying(e.target.value.toUpperCase());setExpiryChoice('');}}/></label>
   <datalist id="pcr-analysis-underlyings">{universe.items.map(x=><option key={x.key} value={x.underlying}>{x.exchange}</option>)}</datalist>
   <label>Exchange<select aria-label="PCR analysis exchange" value={venue} onChange={e=>{setVenue(e.target.value as DerivativesExchange);setExpiryChoice('');}}>{(['NFO','BFO'] as const).map(v=><option key={v} value={v} disabled={!exchanges.includes(v)}>{v}</option>)}</select></label>
   <button type="submit" disabled={!valid||!enabled||chainQuery.isFetching}>{chainQuery.isFetching?(studio?'Loading…':'Fetching…'):(studio?'Load snapshot':'Fetch latest Kite data')}</button>
   {chain&&<label>Expiry<select aria-label="PCR analysis expiry" value={expiry} onChange={e=>setExpiryChoice(e.target.value)}>{chain.expiries?.map(x=><option key={x.date} value={x.date}>{x.date}</option>)}</select></label>}
  </form>
  {!enabled&&<p role="status">This exchange is disabled in Exchange Filters.</p>}
  {chainQuery.isError&&requested===binding&&<p role="alert">Latest option observation unavailable. {chainQuery.error?.message}</p>}
  {requested===binding&&chainQuery.isSuccess&&!fresh&&!chainQuery.isFetching&&<p role="status">Kite returned no admitted current observation. Source time, account and exchange must be verified; old quotes are not current signals.</p>}
  {chain&&<p className="pcr-analysis-note">Kite · {venue} · Oldest quote {new Date(chain.oldest_quote_timestamp_ms!).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST · Returned strikes only</p>}
  <details className="pcr-feed-controls"><summary>Kite instrument coverage</summary><button type="button" onClick={()=>{setDiscover(true);if(discover){if(exchanges.includes('NFO'))void nfo.refetch();if(exchanges.includes('BFO'))void bfo.refetch();}}} disabled={nfo.isFetching||bfo.isFetching}>Refresh Kite universe</button>
   {discover&&<p>{universe.items.length} available underlyings · {universe.complete?'Enabled returned masters enumerated':'Coverage incomplete'}. Listing coverage does not verify current quotes.</p>}
  </details>
  <PcrResearchTools key={binding} chain={chain} expiry={expiry} marketDate={indiaMarketDate(new Date())} now={Math.max(clock,Date.now())} archiveScope={enabled&&valid?{account,underlying,venue}:undefined}/>
 </section>;
}
