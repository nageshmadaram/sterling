import {canonicalResearchDestination} from './navigation';
import {Suspense,lazy} from 'react';
import {Tabs,tabPanelProps} from '../sdl/components';
import {useSavedSelection} from '../hooks/useSavedSelection';
import {StellarSkeleton} from '../components/stellar/StellarUI';
const DataLake = lazy(()=>import('../components/kite/DataLakePane').then(m=>({default:m.DataLakePane})));
const MarketData = lazy(()=>import('../components/kite/MarketDataPane').then(m=>({default:m.MarketDataPane})));
const UnifiedBacktest = lazy(()=>import('../components/backtest/UnifiedBacktestPane').then(m=>({default:m.UnifiedBacktestPane})));
const ExecutionEvidence = lazy(()=>import('../components/backtest/ExecutionAttributionDashboard').then(m=>({default:m.ExecutionAttributionDashboard})));
const LegacyBacktest = lazy(()=>import('../components/kite/BacktestPane').then(m=>({default:m.BacktestPane})));
/** Both existing resource owners remain available under one canonical destination. */
export function ResearchResourcePage({kind}:{kind:'data'|'backtest'}) {
  const valid=kind==='data'?['lake','market']:['research','legacy','evidence'];
  const params=new URLSearchParams(window.location.search);
  const requested=canonicalResearchDestination(params.get('page')||kind,params.get('tab')).tab;
  const [selected,setSelected]=useSavedSelection(`workspace.control.${kind}`,valid[0],valid.includes(requested||'')?requested:null);
  const value=valid.includes(selected)?selected:valid[0];
  const tabs=kind==='data'?[{value:'lake',label:'Historical storage'},{value:'market',label:'Market data'}]:[{value:'research',label:'Strategy research'},{value:'legacy',label:'Historical runs'},{value:'evidence',label:'Execution evidence'}];
  const choose=(next:string)=>{setSelected(next);const url=new URL(location.href);url.searchParams.set('tab',next);history.replaceState(history.state,'',url);};
  const prefix=`control-${kind}`;
  return <div className="control-resource-page"><Tabs label={kind==='data'?'Data resources':'Backtest resources'} value={value} onChange={choose} tabs={tabs} idPrefix={prefix}/><div {...tabPanelProps(prefix,value)} className="control-resource-panel"><Suspense fallback={<StellarSkeleton lines={6}/>}>
    {kind==='data'?(value==='market'?<MarketData/>:<DataLake/>):(value==='evidence'?<ExecutionEvidence/>:value==='legacy'?<LegacyBacktest/>:<UnifiedBacktest showEvidence={false}/>)}
  </Suspense></div></div>;
}
