import {useState} from 'react';
import {useArcPageTitle} from '../../studio/arc/pageTitles';
import {useKiteStatus} from '../../hooks/useKite';
import {useView} from '../../store/useViewStore';
import {PcrVersionSwitcher} from '../../components/kite/FeatureVersionSettings';
import {PcrBoardHistory} from './PcrBoardHistory';
import {PcrSignalWorkspace} from './PcrSignalWorkspace';
import {PcrAnalysisWorkspace} from './PcrAnalysisWorkspace';

/** The former Options Intelligence entry now opens only the Extended PCR workspace. */
export function OptionsIntelligencePane(){
 const broker=useKiteStatus(),book=useView(),account=broker.data?.account_id??'';
 return <ExtendedPcrAccount key={book+':'+account} account={book==='live'?account:''} connected={book==='live'&&broker.data?.connected===true&&!!account}/>;
}
function ExtendedPcrAccount({account,connected}:{account:string;connected:boolean}){
 const [analysis,setAnalysis]=useState(false);
 useArcPageTitle('pcr',analysis?'PCR analysis':'PCR');
 return <>
  <header className="pcr-workspace-header pcr-unified-bar">
   <h1 className="pcr-unified-title">{analysis?'PCR analysis':'PCR'}</h1>
   <PcrVersionSwitcher/>
   {connected&&<button type="button" className="pcr-analysis-btn" onClick={()=>setAnalysis(v=>!v)}>{analysis?'Signals':'Analysis'}</button>}
  </header>
  {!connected?<section className="pcr-signal-workspace"><h2 className="pcr-screen-reader">PCR Signals</h2><p role="status">Connect an authorized Zerodha Kite account in the Broker book.</p>{account&&<PcrBoardHistory account={account} now={Date.now()} open={false}/>}</section>:
   analysis?<PcrAnalysisWorkspace account={account}/>:<PcrSignalWorkspace account={account}/>}
 </>;
}
