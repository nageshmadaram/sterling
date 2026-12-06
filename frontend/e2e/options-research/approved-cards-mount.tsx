import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {SignalCard} from '../../src/features/options-intelligence/PcrSignalWorkspace';
import {PcrScalpObservationCard} from '../../src/features/options-intelligence/PcrScalpObservationCard';
import {card,now} from './approved-card-fixture';
import '../../src/sdl/tokens.css';
import './fixture.css';
function Fixture(){
 const [revision,setRevision]=useState(0),[account,setAccount]=useState('A');
 return <main className="pcr-signal-workspace"><h1>Extended PCR card layout</h1><p>Illustrative handover data · isolated fixture · no live market connection</p>
 <div><button onClick={()=>setRevision(v=>v+1)}>Refresh same observation</button><button onClick={()=>setAccount(v=>v==='A'?'B':'A')}>Change account</button><span>Fixture refresh {revision}</span></div>
 <div className="pcr-card-grid" key={account}>
 <SignalCard key="original" card={{...card,ltp:card.ltp+revision*.01}} now={now}/>
 <SignalCard key="historical" card={{...card,side:'put',mode:'btst',symbol:'ILLUSTRATIVEPE',intelligence:undefined}} now={now} historical/>
 <PcrScalpObservationCard underlying="AXISBANK" symbol="ILLUSTRATIVECE" expiry="2026-11-26" strike={1400} side="call" statusText="Historical" signal={{source_ms:now-100,callback_ms:now,spot:1398.4,bid:25.1,ask:25.2,entry_cap:26,quantity:100,evidence:{version:'pcr-scalp-observation-v1',prior_source_ms:now-1100,prior_callback_ms:now-1000,prior_spot:1395.6,prior_bid:24.51,prior_ask:24.6,entry_reference:25.3,sell_vwap_velocity:.5,sell_vwap_acceleration:.2}}}><p>Illustrative depth observation only.</p></PcrScalpObservationCard>
 </div></main>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
