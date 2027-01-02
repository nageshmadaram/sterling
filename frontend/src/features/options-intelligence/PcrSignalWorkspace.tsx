import {BtstSignal} from './BtstSignal';
import {PcrBoardHistory} from './PcrBoardHistory';
import {PcrMarketBoard} from './PcrMarketBoard';
import {KiteResearchMonitor} from './KiteResearchMonitor';
import {useEditionStore} from '../../studio/editionStore';
import {useEffect,useState,useRef} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {validAutomaticJob,type Job,type Card} from './PcrAutomaticScan';
import {PcrSavedOpportunities} from './PcrSavedOpportunities';
import {PcrDurableStream} from './PcrDurableStream';
import {PcrScalpProgress} from './PcrScalpProgress';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import {PcrCompactSignalCard,PcrCardPlanning} from './PcrCompactSignalCard';
import {PcrSignalIntelligence} from './PcrSignalIntelligence';
import './pcrSignalWorkspace.css';

const base='/api/v1/kite/research-workspace/pcr';
type ApprovedScope={mode:string;exchange:'NFO'|'BFO'};
const modeText:Record<string,string>={
 sensex_mapping:'SENSEX members could not all be matched to Kite',
 sensex_known_event:'SENSEX member event in the overnight window',
 sensex_calendar:'Next BSE session unverified',
 sensex_event_gap:'SENSEX event calendar unavailable',
 sensex_unconfirmed:'SENSEX matched · Overnight event coverage unverified',
 mapping:'NIFTY members could not all be matched to Kite',
 known_event:'NIFTY member event in the overnight window',
 event_gap:'NIFTY event calendar unavailable',
 unconfirmed:'NIFTY matched · Overnight event coverage unverified',
 queued:'Queued',paused:'Paused for today',window:'Outside eligible session',calendar:'Next session unverified',evidence:'Waiting for reviewed events and index membership',feed:'Waiting for fresh full-mode stock and option ticks',
 ticks:'Waiting for three aligned option ticks',permission:'Check stream permission',
 changed:'Account or contract changed',unavailable:'Stream or contract unavailable',timeout:'Stream timed out',pending:'Waiting for market scan',scanning:'Scanning',candidate:'Signal saved',wait:'No qualifying signal',incomplete:'Incomplete scan',stopped:'Stopped'};
type Status={btst_reference?:{sensex?:{effective:string;members:string[];upcoming:{date:string;symbol:string;kind:string}[]}|null;members:number;members_asof:string;events_asof:string|null;next_event:string|null;upcoming?:{date:string;symbol:string;kind:string}[];clearance:false}|null;background_modes?:string[];mode_states?:Record<string,string>;schedule_revision?:number;active_mode?:string|null;account_id:string;market:'open'|'closed'|'unknown';connected:boolean;scanner_configured:boolean;board_configured?:boolean;board_auto?:boolean;board_history?:boolean;board_open?:('NFO'|'BFO')[];approved_scopes?:ApprovedScope[];approved_rolling_sweeps?:number;scalp_configured?:boolean;scalp_repeat_configured?:boolean;universe_history_configured?:boolean;automatic_history_configured?:boolean;live_entry_authorized:false};
const approvedModes=['continuation','context_continuation','breakout','reversal','directional','dual','hero_zero','btst'];
export function validApprovedScopes(scopes:unknown):scopes is ApprovedScope[]{
 return Array.isArray(scopes)&&scopes.length<=16&&scopes.every(s=>s&&approvedModes.includes(s.mode)&&['NFO','BFO'].includes(s.exchange))&&new Set(scopes.map(s=>s.mode+':'+s.exchange)).size===scopes.length;
}
type Horizon='All'|'Scalp'|'Intraday'|'BTST'|'Expiry'|'Dual';
const horizons:Horizon[]=['All','Scalp','Intraday','BTST','Expiry','Dual'];
const category=(mode:string):Horizon=>mode==='btst'?'BTST':mode==='dual'?'Dual':['directional','hero_zero'].includes(mode)?'Expiry':'Intraday';
const fmt=(x:number|null|undefined)=>x==null?'—':x.toLocaleString('en-IN',{maximumFractionDigits:2});
const isFresh=(c:Card,now:number)=>c.quote_ms<=now&&now-c.quote_ms<=30000;
export function SignalCard({card:c,now,historical=false}:{card:Card;now:number;historical?:boolean}){
 const fresh=!historical&&isFresh(c,now);
 if(c.mode==='btst')return <BtstSignal card={c} current={fresh}/>;
 const mode=category(c.mode),short=mode==='Intraday'?'IN':mode==='Expiry'?'EX':mode==='Dual'?'DU':mode==='Scalp'?'SC':'BTST';
 return <PcrCompactSignalCard underlying={c.underlying} expiry={c.expiry} strike={c.strike} side={c.side} horizon={short}
  timestamp={c.signal_ms} premium={c.ltp} change={c.ltp-c.entry_reference} status={historical?'Historical':fresh?'Current research':'Expired research'} premiumLabel={c.side==='dual'?'Combined CE + PE':undefined}>
  <PcrCardPlanning stop={c.mode==='btst'?null:c.planning?.stop_reference} entry={c.entry_reference} target={c.planning?.target_reference} observed={c.ltp} pair={c.side==='dual'}/>
  <PcrSignalIntelligence card={c}/>
  <p className="pcr-intel-foot">{c.symbol} · Expiry {c.expiry} · {c.mode==='btst'?'Overnight research; no guaranteed overnight stop. ':''}{c.side==='dual'?'Equal-unit pair; combined references, no atomic fill assumption. ':''}Max entry ₹{fmt(c.max_entry)} · Qty {c.quantity} · Full debit risk ₹{fmt(c.full_loss_reference)}. Conditional research, not actual fills or guaranteed stops.</p>
 </PcrCompactSignalCard>;
}
export function PcrSignalWorkspace({account}:{account:string}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const [horizon,setHorizon]=useState<Horizon>('All'),[history,setHistory]=useState(false),[clock,setClock]=useState(Date.now);
 const [batch,setBatch]=useState(false),[manual,setManual]=useState(false);
 const [archiveRevision,setArchiveRevision]=useState(0);
 const [busy,setBusy]=useState(false),[error,setError]=useState('');const lock=useRef(false),alive=useRef(true);
 const exchanges=useKiteExchanges();
 const venues=(['NFO','BFO'] as const).filter(v=>exchanges.includes(v));
 const both=exchanges.includes('NFO')&&exchanges.includes('BFO');
 useEffect(()=>{alive.current=true;const update=()=>setClock(Date.now());const timer=setInterval(update,1000);window.addEventListener('focus',update);document.addEventListener('visibilitychange',update);return()=>{alive.current=false;clearInterval(timer);window.removeEventListener('focus',update);document.removeEventListener('visibilitychange',update);};},[]);
 const status=useQuery({queryKey:['pcr-signal-status',account],queryFn:async()=>{
  const x=await api.get<Status>(base+'/signal-status?'+new URLSearchParams({account_id:account}));
  if(x.account_id!==account||!['open','closed','unknown'].includes(x.market)||typeof x.connected!=='boolean'||typeof x.scanner_configured!=='boolean'||x.live_entry_authorized!==false)throw Error('Scanner status unavailable');
  if((x.approved_scopes!==undefined&&!validApprovedScopes(x.approved_scopes))||(x.scalp_configured!==undefined&&typeof x.scalp_configured!=='boolean')||(x.scalp_repeat_configured!==undefined&&typeof x.scalp_repeat_configured!=='boolean')||(x.scalp_repeat_configured===true&&x.scalp_configured!==true))throw Error('Scanner authorization status unavailable');
  if(x.approved_rolling_sweeps!==undefined&&(!Number.isSafeInteger(x.approved_rolling_sweeps)||x.approved_rolling_sweeps<1||x.approved_rolling_sweeps>32))throw Error('Rolling authorization status unavailable');
  return x;
 },refetchInterval:30000,retry:false});
 const jobs=useQuery({queryKey:['pcr-signal-job',account],queryFn:async()=>{
  const x=await api.get<{account_id:string;job:Job|null}>(base+'/automatic-scan?'+new URLSearchParams({account_id:account}));
  if(x.account_id!==account||(x.job!==null&&!validAutomaticJob(x.job,account)))throw Error('Signal feed unavailable');
  return x.job;
 },refetchInterval:5000,retry:false});
 const job=jobs.isError?null:jobs.data;
 const background=status.data?.background_modes?.includes(horizon);
 const modeState=status.data?.mode_states?.[horizon];
 const reference=horizon==='BTST'&&!status.isError?status.data?.btst_reference:null;
 useEffect(()=>{if(status.data?.schedule_revision)setArchiveRevision(v=>v+1)},[status.data?.schedule_revision]);
 const lastSaved=useRef({id:'',count:0});
 useEffect(()=>{
  const id=job?.job_id??'',count=job?.saved_history_count??0;
  if(id&&count>0&&(lastSaved.current.id!==id||count>lastSaved.current.count))setArchiveRevision(v=>v+1);
  lastSaved.current={id,count};
 },[account,job?.job_id,job?.saved_history_count]);
 const sessionReady=!status.isError&&status.data?.market==='open'&&status.data.connected===true;
 const ready=sessionReady&&status.data?.scanner_configured===true&&both;
 const approved=(status.isError?[]:status.data?.approved_scopes??[]).filter(s=>horizon==='All'||category(s.mode)===horizon);
 // A mode may cover both venues: do not send it if one enrolled venue is disabled.
 const selectedModes=[...new Set(approved.map(s=>s.mode))].filter(mode=>approved.filter(s=>s.mode===mode).every(s=>exchanges.includes(s.exchange)));
 const approvedReady=sessionReady&&selectedModes.length>0;
 const rollingReady=approvedReady&&horizon==='Intraday'&&status.data?.automatic_history_configured===true&&(status.data.approved_rolling_sweeps??1)>1;
 const scalpReady=sessionReady&&status.data?.scalp_configured===true&&exchanges.includes('NFO');
 const cooling=job?.ended_ms!=null&&clock-job.ended_ms<35000;
 const cards=(job?.rows??[]).flatMap(r=>r.card&&exchanges.includes(r.card.exchange as 'NFO'|'BFO')?[r.card]:[]).sort((a,b)=>b.signal_ms-a.signal_ms);
 const fresh=status.data?.market==='open'&&status.data.connected&&!status.isError?cards.filter(c=>isFresh(c,clock)):[]; 
 const visible=fresh.filter(c=>horizon==='All'||category(c.mode)===horizon);
 const evaluated=job?.rows.filter(r=>r.state==='candidate'||r.state==='wait').length??0;
 async function act(kind:'sweep'|'approved'|'repeat'|'stop'){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError('');
  try{
   if(kind==='stop'){if(!job)return;await api.post(base+'/automatic-stop',{account_id:account,job_id:job.job_id});}
   else {if(!(kind==='sweep'?ready:kind==='repeat'?rollingReady:approvedReady)||jobs.isError||jobs.isPending||job?.state==='running'||cooling)return;
    const x=kind==='sweep'?await api.post<Job>(base+'/universe-scan',{account_id:account,scan_all:true}):await api.post<Job>(base+'/automatic-scan',{account_id:account,modes:selectedModes,...(kind==='repeat'?{repeat:true}:{})});
    if(!validAutomaticJob(x,account)||(kind!=='sweep'&&x.rows.some(r=>!selectedModes.includes(r.mode)||!exchanges.includes(r.exchange as 'NFO'|'BFO'))))throw Error('Scanner response unavailable');}
   if(alive.current)await jobs.refetch();
  }catch(e){if(alive.current)setError(e instanceof Error?e.message:'Scanner request failed');}
  finally{lock.current=false;if(alive.current)setBusy(false);}
 }
 const message=status.isPending?'Checking market status…':status.isError?'Market status unavailable.':!status.data?.connected?'Connect Zerodha Kite.':status.data.market==='closed'?'Market closed. No fresh signals.':status.data.market==='unknown'?'Market session unavailable.':job?.state==='running'?'Scanning eligible instruments…':job?.state==='interrupted'?'Scan interrupted.':job?.state==='completed'?'Scan complete.':(ready||approvedReady||scalpReady)?'Ready for authorized research.':'No automatic plan configured for this view.';
 const otherHistory=<PcrSavedOpportunities key={account+':history:'+horizon} account={account} strategy={horizon} autoLoad historyDays={15} refreshRevision={archiveRevision}/>;
 const daily=status.data?.board_history===true&&(horizon==='All'||horizon==='Intraday');
 const historyPane=daily?<PcrBoardHistory key={account} account={account} now={clock} open={sessionReady}/>:null;
 return <section className="pcr-signal-workspace" aria-label="Extended PCR signals">
  <h2 className="pcr-screen-reader">PCR Signals</h2>
  <div className="pcr-feed-toolbar"><nav aria-label="PCR signal horizons">{horizons.map(h=><button type="button" key={h} aria-pressed={horizon===h} onClick={()=>{if(h!==horizon){setManual(false);setHorizon(h);}}}>{h}</button>)}</nav>
  </div>
  {historyPane}
  {status.data?.connected&&!status.isError&&(horizon==='All'||horizon==='Intraday')&&
    <PcrMarketBoard key={JSON.stringify([account,venues])} account={account} venues={venues}
      automatic={status.data.board_auto===true} configured={status.data.board_configured===true}
      open={venues.length>0&&venues.every(v=>status.data?.board_open?.includes(v))}
      occupied={busy||(job?.state==='running'&&!status.data?.active_mode)||manual} now={clock} onRunning={setBatch}
      renderCard={(card,expired)=><SignalCard card={card} now={clock} historical={expired}/>}/>}

  {horizon!=='BTST'&&<div className="pcr-feed-status">{!background&&!(status.data?.board_auto&&status.data?.connected&&!status.isError&&(horizon==='All'||horizon==='Intraday'))&&<p role="status">{message}</p>}
   {job?.state==='running'&&<button type="button" disabled={busy} onClick={()=>void act('stop')}>Stop scan</button>}
   <details className="pcr-feed-controls"><summary>Scan controls</summary>
    <p>{fresh.length} fresh · {evaluated}/{job?.enrolled??0} scanned{(job?.planned_sweeps??1)>1?' · '+(job?.completed_sweeps??0)+'/'+job?.planned_sweeps+' sweeps · '+(job?.completed_evaluations??0)+' evaluations':''}{job?.history_retention_enabled===true?' · '+(job.saved_history_count??0)+' saved to history':''}</p>
    {job?.state!=='running'&&<div className="pcr-signal-actions">{(horizon==='All'||horizon==='Intraday')&&<button type="button" disabled={batch||manual||!ready||busy||jobs.isError||jobs.isPending||cooling} onClick={()=>void act('sweep')}>Scan all eligible</button>}{horizon!=='Scalp'&&<button type="button" disabled={batch||manual||!approvedReady||busy||jobs.isError||jobs.isPending||cooling} onClick={()=>void act('approved')}>Scan approved {horizon==='All'?'plans':horizon}</button>}{rollingReady&&<button type="button" disabled={batch||manual||busy||jobs.isError||jobs.isPending||cooling} onClick={()=>void act('repeat')}>Repeat approved intraday · {status.data?.approved_rolling_sweeps} sweeps</button>}</div>}
   </details>
  </div>}
  {horizon==='BTST'&&job?.state==='running'&&<button type="button" disabled={busy} onClick={()=>void act('stop')}>Stop scan</button>}
  {status.data?.connected&&!status.isError&&(horizon==='All'||horizon==='Intraday')&&
    <details className="pcr-feed-controls" key={horizon} open={manual} onToggle={e=>{if(batch&&status.data?.board_auto){e.currentTarget.open=false;return;}setManual(e.currentTarget.open);}}>
     <summary>{batch&&status.data?.board_auto?'Pause automatic scans for single-symbol research':'Single-symbol research'}</summary>
     {manual&&<KiteResearchMonitor key={account} account={account} market={status.data.market} occupied={batch||job?.state==='running'||busy}/>}
    </details>}
  {background&&!sessionReady&&status.data?.market!=='closed'&&<p role="status">{message}</p>}
  {background&&sessionReady&&(horizon!=='BTST'||!['window','pending','candidate','wait','queued'].includes(modeState??'pending'))&&<p role="status">{modeText[modeState??'pending']}</p>}
  {!background&&status.data&&!status.isError&&horizon==='Scalp' &&!status.data.scalp_configured&&<p>Scalp recording is not configured for this account. Only saved results can appear.</p>}
  {!background&&status.data&&!status.isError&&horizon!=='All'&&horizon!=='Intraday'&&horizon!=='Scalp'&&!approved.length&&<p>No approved {horizon} scan for this account. Only saved results can appear.</p>}
  {(error||jobs.isError)&&<p role="alert">{error||'Signal feed unavailable.'}</p>}
  {horizon==='Scalp'&&(!background||status.data?.scalp_configured)&&<><PcrScalpProgress key={account+':progress'} account={account} enabled={scalpReady} compact/>
   <details className="pcr-feed-controls"><summary>Capture controls</summary><PcrDurableStream key={account} account={account} onSaved={()=>setArchiveRevision(v=>v+1)} canStart={scalpReady&&job?.state!=='running'} canRepeat={status.data?.scalp_repeat_configured===true} autoReconnect/></details></>}
  {horizon!=='Scalp'&&visible.length>0&&<div className="pcr-card-grid">{visible.map(c=><SignalCard key={JSON.stringify([account,c.exchange,c.expiry,c.symbol,c.mode,c.signal_ms])} card={c} now={clock}/>)}</div>}
  {horizon!=='BTST'&&!background&&!daily&&status.data&&!status.isError&&horizon!=='Scalp'&&(studio?<details className="pcr-history-note"><summary>Saved history</summary><p className="pcr-intel-note">Approved plan history: {status.data.automatic_history_configured===true?'Configured':'Not configured'} · Universe history: {status.data.universe_history_configured===true?'Configured':'Not configured'}. {status.data.automatic_history_configured!==true&&status.data.universe_history_configured!==true?'Automatic scans remain transient; no original saved decisions from those scans.':'Retention also requires valid session, capacity and actual completed evaluations.'}</p></details>:<p className="pcr-intel-note">Approved plan history: {status.data.automatic_history_configured===true?'Configured':'Not configured'} · Universe history: {status.data.universe_history_configured===true?'Configured':'Not configured'}. {status.data.automatic_history_configured!==true&&status.data.universe_history_configured!==true?'Automatic scans remain transient; no original saved decisions from those scans.':'Retention also requires valid session, capacity and actual completed evaluations.'}</p>)}
  {daily&&horizon!=='All'?<details><summary>Other saved research</summary>{otherHistory}</details>:otherHistory}
  {horizon!=='Scalp'&&job?.history_retention_enabled!==true&&cards.some(c=>!fresh.includes(c)&&(horizon==='All'||category(c.mode)===horizon))&&<details onToggle={e=>setHistory(e.currentTarget.open)}><summary>Earlier in this scan</summary>{history&&<><p>Previous scan candidates · not current entry prices</p>{cards.filter(c=>!fresh.includes(c)&&(horizon==='All'||category(c.mode)===horizon)).map(c=><SignalCard key={JSON.stringify([c.exchange,c.symbol,c.mode,c.signal_ms])} card={c} now={clock} historical/>)}
</>}</details>}
  {reference&&reference.members===50&&reference.clearance===false&&
    <details className="pcr-feed-controls"><summary>Event calendar</summary>
      <p>NIFTY members as of {reference.members_asof} · India API, sourced from NSE Indices Limited.</p>
      <p>{reference.events_asof?'Board meetings and ex-dates as of '+new Date(reference.events_asof).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST':'Event list unavailable'}
      {reference.next_event?' · Next listed date '+reference.next_event:''}</p>
      {reference.upcoming?.map(e=><div key={e.date+e.symbol+e.kind}>{e.date} · {e.symbol} · {e.kind==='board'?'Board meeting':'Ex-date'}</div>)}
      {reference.sensex&&<section>
        <p>SENSEX · Dated list effective {reference.sensex.effective} · AMFI disclosure and BSE reconstitution</p>
        <details><summary>{reference.sensex.members.length} constituents</summary>{reference.sensex.members.join(', ')}</details>
        {reference.events_asof&&!reference.sensex.upcoming.length&&<p>No SENSEX member dates listed in this snapshot.</p>}
        {reference.sensex.upcoming.map(e=><div key={e.date+e.symbol+e.kind}>{e.date} · {e.symbol} · {e.kind==='board'?'Board meeting':'Ex-date'}</div>)}
      </section>}
      <small>Source: ekdost-nse-data. Public updates cannot confirm overnight clearance.</small>
    </details>}
 </section>;
}
