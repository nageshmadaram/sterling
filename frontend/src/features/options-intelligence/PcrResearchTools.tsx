import {useEffect,useMemo,useRef,useState} from 'react';
import {useEditionStore} from '../../studio/editionStore';
import {useArcPageTitle} from '../../studio/arc/pageTitles';
import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import {api} from '../../utils/api';
import {adaptKitePcr} from './kitePcrAdapter';
import {observePcr,type PcrObservation} from './pcrResearchModel';
import {appendObservation,emptyHistory,summarizeHistory} from './pcrPositioningHistory';
import {PcrPositioning} from './PcrPositioning';
import {PcrDataCoverage} from './PcrDataCoverage';
import {PcrReplay,type ReplayScope} from './PcrReplay';
import {PcrArchiveExport} from './PcrArchiveExport';
import {PcrOperationalReadiness} from './PcrOperationalReadiness';
import {PcrDurableRecorder} from './PcrDurableRecorder';
import './pcrResearchRadar.css';

export function PcrResearchTools({chain,expiry,marketDate,now,archiveScope}:{chain?:ResearchOptionChain;expiry:string;marketDate:string;now:number;archiveScope?:ReplayScope}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const [tab,setTab]=useState<'positioning'|'coverage'|'replay'>('positioning');
 const [storageOpen,setStorageOpen]=useState(false),[recordingTool,setRecordingTool]=useState<'export'|'readiness'|'recorder'>('export');
 useArcPageTitle('pcr',tab==='coverage'?(storageOpen?({export:'Archive downloads',readiness:'Operational readiness',recorder:'Chain recorder'}[recordingTool]):'Data coverage'):tab==='replay'?'PCR replay':'PCR positioning');
 const [baseline,setBaseline]=useState<PcrObservation|null>(null),[history,setHistory]=useState(emptyHistory);
 const [status,setStatus]=useState(''),[busy,setBusy]=useState(false),lock=useRef(false);
 const snapshot=useMemo(()=>adaptKitePcr(chain,expiry),[chain,expiry]);
 const observation=useMemo(()=>observePcr(snapshot),[snapshot]);
 const eligible=observation&&expiry>=marketDate;
 useEffect(()=>{if(observation&&expiry>=marketDate)setHistory(h=>appendObservation(h,observation,now));},[observation,expiry,marketDate,now]);
 const current=!!eligible&&history.frames.at(-1)?.sourceTime===observation.sourceTime&&now-observation.sourceTime<=180000;
 async function save(){
  if(!eligible||!snapshot||!archiveScope||snapshot.account!==archiveScope.account||snapshot.venue!==archiveScope.venue||lock.current)return;
  lock.current=true;setBusy(true);setStatus('');
  try{
   const x=await api.post<{account_id:string;snapshot:{id:string;deduplicated:boolean;capture_receipt:{payload_available_ms:number;wire_receipt_known:false}|null}}>('/api/v1/kite/research-workspace/capture',{account_id:archiveScope.account,underlying:archiveScope.underlying,exchange:archiveScope.venue,kind:'chain',recording:true});
   const receipt=x.snapshot?.capture_receipt;
   if(x.account_id!==archiveScope.account||!x.snapshot||!/^[a-f0-9]{64}$/.test(x.snapshot.id)||typeof x.snapshot.deduplicated!=='boolean'||!(receipt===null||receipt&&Number.isSafeInteger(receipt.payload_available_ms)&&receipt.payload_available_ms>0&&receipt.wire_receipt_known===false))throw Error('Archive scope or receipt unavailable');
   setStatus((x.snapshot.deduplicated?'Existing identical observation retained: ':'Broker observation saved: ')+x.snapshot.id.slice(0,12)+(receipt?' · Original acquisition receipt retained':' · Original receipt unavailable'));
  }catch(e){setStatus(e instanceof Error?e.message:'Observation was not confirmed saved');}
  finally{lock.current=false;setBusy(false);}
 }
 return <section className="pcr-research-tools" aria-label="PCR research tools">
  <nav aria-label="PCR workspace views">{([['positioning','Positioning'],['coverage','Data coverage'],['replay','Replay / Studies']] as const).map(([value,label])=><button type="button" key={value} aria-pressed={tab===value} onClick={()=>{if(value!==tab)setStorageOpen(false);setTab(value);}}>{label}</button>)}</nav>
  {tab==='positioning'?<PcrPositioning history={history} available={current}/>:tab==='coverage'?<>
   {eligible&&<div className="pcr-analysis-scope"><button type="button" onClick={()=>setBaseline(observation)}>Use as comparison baseline</button><button type="button" disabled={busy||!archiveScope} onClick={()=>void save()}>Save broker observation to research archive</button></div>}
   {status&&<p role="status">{status}</p>}
   <PcrDataCoverage snapshot={snapshot} baseline={baseline} now={now} timeline={current?summarizeHistory(history):null}/>
   {archiveScope&&<details className="su-pcr-storage" open={storageOpen} onToggle={e=>{if(e.target===e.currentTarget)setStorageOpen(e.currentTarget.open);}}><summary>{studio&&storageOpen?'Back to data coverage':'Recording and storage'}</summary>
    {studio&&<label className="su-pcr-tool-picker">Tool<select aria-label="PCR recording tool" value={recordingTool} onChange={e=>setRecordingTool(e.currentTarget.value as typeof recordingTool)}><option value="export">Archive downloads</option><option value="readiness">Operational readiness</option><option value="recorder">Chain recorder</option></select></label>}
    <div className="su-pcr-tool" hidden={studio&&recordingTool!=='export'} style={!studio?{display:'contents'}:undefined}><PcrArchiveExport key={'export:'+archiveScope.account} account={archiveScope.account}/></div>
    <div className="su-pcr-tool" hidden={studio&&recordingTool!=='readiness'} style={!studio?{display:'contents'}:undefined}><PcrOperationalReadiness key={archiveScope.account} account={archiveScope.account}/></div>
    <div className="su-pcr-tool" hidden={studio&&recordingTool!=='recorder'} style={!studio?{display:'contents'}:undefined}><PcrDurableRecorder key={'recorder:'+archiveScope.account} account={archiveScope.account}/></div>
   </details>}
  </>:archiveScope?<PcrReplay key={JSON.stringify(archiveScope)} scope={archiveScope}/>:<p>Authorized research scope unavailable.</p>}
 </section>;
}
