import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import {futuresUniverseForEnabledExchanges,indiaMarketDate,isResearchFuturesMaster,type DerivativesExchange} from './model';
import {PcrForegroundScan} from './PcrForegroundScan';

type Props={account:string;market:'open'|'closed'|'unknown';occupied:boolean};
export function KiteResearchMonitor(props:Props){
 const exchanges=useKiteExchanges();
 const venues=(['NFO','BFO'] as const).filter(v=>exchanges.includes(v));
 const [chosen,setChosen]=useState<DerivativesExchange>();
 const venue=chosen&&venues.includes(chosen)?chosen:venues[0];
 return <section className="kite-pcr-monitor" aria-label="Zerodha research">
  <div className="pcr-analysis-scope"><strong>Zerodha · Research monitor</strong>
   {venue&&<label>Options exchange<select value={venue} onChange={e=>setChosen(e.target.value as DerivativesExchange)}>
    {venues.map(v=><option key={v}>{v}</option>)}</select></label>}
  </div>
  {venue?<InstrumentPicker key={JSON.stringify([props.account,venue,indiaMarketDate()])} {...props} venue={venue}/>:
    <p>Enable NFO or BFO in Exchange Filters to load contracts.</p>}
 </section>;
}

function InstrumentPicker({account,market,occupied,venue}:Props&{venue:DerivativesExchange}){
 const [symbol,setSymbol]=useState('');
 const [requested,setRequested]=useState('');
 const [selected,setSelected]=useState('');
 const today=indiaMarketDate();
 const master=useQuery({queryKey:['kite-monitor-list',account,venue,today],enabled:false,retry:false,
  queryFn:async()=>{
   const raw=await api.get<unknown>('/api/v1/kite/research-futures?'+new URLSearchParams({account_id:account,exchange:venue}));
   if(!isResearchFuturesMaster(raw,venue,account))throw Error('Kite instrument list could not be verified.');
   return futuresUniverseForEnabledExchanges({[venue]:raw},{NFO:venue==='NFO',BFO:venue==='BFO'},today).items;
  }});
 const name=symbol.trim().toUpperCase();
 const chain=useQuery({queryKey:['kite-monitor-expiries',account,venue,requested,today],enabled:!!requested,
  gcTime:0,retry:false,refetchOnWindowFocus:false,refetchOnReconnect:false,
  queryFn:async()=>{
   const data=await api.get<ResearchOptionChain>('/api/v1/kite/research-option-chain?'+new URLSearchParams({account_id:account,underlying:requested}));
   if(data.account_id!==account||data.research_adapter_version!==1||data.option_exchange!==venue)
    throw Error('Check the symbol and selected exchange. The Kite response did not match this account and venue.');
   const dates=data.expiries.filter(x=>/^\d{4}-\d{2}-\d{2}$/.test(x.date)&&x.date>=today&&
     data.chain[x.date]?.some(r=>r.call&&r.put)).map(x=>x.date).sort();
   if(!dates.length)throw Error('Kite returned no current expiry with paired call and put contracts.');
   return dates;
  }});
 const dates=chain.isError||chain.isFetching?[]:chain.data??[];
 const expiry=dates.includes(selected)?selected:dates[0];
 return <>
  <form className="pcr-analysis-scope" onSubmit={e=>{
   e.preventDefault();
   if(!/^[A-Z0-9 .&_/-]{1,50}$/.test(name)||occupied||chain.isFetching)return;
   setSelected('');if(name===requested)void chain.refetch();else setRequested(name);
  }}>
   <label>Underlying<input placeholder="Search or enter symbol" list="kite-monitor-symbols" value={symbol} maxLength={50}
    onChange={e=>{setSymbol(e.target.value.toUpperCase());setRequested('');setSelected('');}}/></label>
   <datalist id="kite-monitor-symbols">{!master.isError&&master.data?.map(x=><option key={x.key} value={x.underlying}/>)}</datalist>
   <button type="button" disabled={occupied||master.isFetching} onClick={()=>void master.refetch()}>{master.isFetching?'Loading…':'Load Kite symbols'}</button>
   <button type="submit" disabled={occupied||!name||chain.isFetching}>{chain.isFetching?'Checking…':'Find expiries'}</button>
   {expiry&&<label>Option expiry<select value={expiry} onChange={e=>setSelected(e.target.value)}>{dates.map(d=><option key={d}>{d}</option>)}</select></label>}
  </form>
  {master.isSuccess&&<small>{master.data.length} futures underlyings from Kite. Enter a symbol directly for other listed options.</small>}
  {master.isError&&<p role="alert">{master.error.message}</p>}
  {requested&&chain.isError&&<p role="alert">{chain.error.message}</p>}
  {occupied?<p>Wait for the automatic scan to finish or stop it first.</p>:market!=='open'?
   <p>Fresh signals require an open, verified session. You can still look up expiries and review saved results.</p>:
   expiry&&name===requested?<PcrForegroundScan key={JSON.stringify([name,expiry])} scope={{account,venue,underlying:name}} expiry={expiry} guided/>:
   <p>Choose a symbol and find expiries to start a manual scan. No automatic plan is needed.</p>}
 </>;
}
