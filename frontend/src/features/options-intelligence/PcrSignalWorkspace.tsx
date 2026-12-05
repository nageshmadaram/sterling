import {useEffect,useState,useRef} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {validAutomaticJob,type Job,type Card} from './PcrAutomaticScan';
import {PcrSavedOpportunities} from './PcrSavedOpportunities';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import {PcrSignalIntelligence} from './PcrSignalIntelligence';
import './pcrSignalWorkspace.css';

const base='/api/v1/kite/research-workspace/pcr';
type Status={account_id:string;market:'open'|'closed'|'unknown';connected:boolean;scanner_configured:boolean;live_entry_authorized:false};
type Horizon='All'|'Scalp'|'Intraday'|'BTST'|'Expiry'|'Dual';
const horizons:Horizon[]=['All','Scalp','Intraday','BTST','Expiry','Dual'];
const category=(mode:string):Horizon=>mode==='btst'?'BTST':mode==='dual'?'Dual':['directional','hero_zero'].includes(mode)?'Expiry':'Intraday';
const fmt=(x:number|null|undefined)=>x==null?'—':x.toLocaleString('en-IN',{maximumFractionDigits:2});
const isFresh=(c:Card,now:number)=>c.quote_ms<=now&&now-c.quote_ms<=30000;
export function SignalCard({card:c,now,historical=false}:{card:Card;now:number;historical?:boolean}){
 const fresh=!historical&&isFresh(c,now);
 const side=c.side==='call'?'CE':c.side==='put'?'PE':'CE + PE';
 const month=new Date(c.expiry+'T00:00:00Z').toLocaleString('en-GB',{month:'short',timeZone:'UTC'}).toUpperCase();
 const mode=category(c.mode),short=mode==='Intraday'?'IN':mode==='Expiry'?'EX':mode==='Dual'?'DU':mode==='Scalp'?'SC':'BTST';
 const stop=c.planning?.stop_reference,target=c.planning?.target_reference,entry=c.entry_reference;
 const levels=typeof stop==='number'&&typeof target==='number'&&stop<entry&&entry<target;
 const delta=Number((c.ltp-entry).toFixed(2)),price=(v:number)=>v.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
 const position=(v:number)=>levels?Math.min(100,Math.max(0,(v-stop!)/(target!-stop!)*100)):0;
 return <details className="pcr-signal-card">
  <summary>
   <div className="pcr-intel-head pcr-intel-contract-head"><strong title={c.expiry}>{c.underlying} {month} {fmt(c.strike)} <span data-tone={c.side==='call'?'up':c.side==='put'?'down':'neutral'}>{side}</span></strong><span>{short} · <time>{new Date(c.signal_ms).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',second:'2-digit'})}</time></span></div>
   <div className="pcr-intel-head"><div className="pcr-intel-value"><span className="pcr-intel-quote">{price(c.ltp)}</span><span data-tone={delta>0?'up':delta<0?'down':'neutral'} title="Observed premium minus entry reference">{delta>0?'+':delta<0?'−':''}{price(Math.abs(delta))}</span></div><svg className="pcr-intel-chevron" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 7 5 5 5-5" stroke="currentColor" fill="none" strokeWidth="1.65"/></svg></div>
   <small>{fresh?'Research candidate':'Expired candidate'} · not a confirmed trade</small>
  </summary>
  <div className="pcr-intel-levels"><span>SL <span data-tone="down">{stop==null?'—':price(stop)}</span></span><span>Entry <span data-tone="entry">{price(entry)}</span></span><span>Target <span data-tone="up">{target==null?'—':price(target)}</span></span></div>
  {levels&&<div className="pcr-intel-track" role="img" aria-label="Conditional stop, entry and target scale; marker is observed premium"><div className="pcr-intel-bar"><i data-tone="down" style={{width:position(entry)+'%'}}/><i data-tone="up" style={{width:100-position(entry)+'%'}}/></div><span className="pcr-intel-tick" data-tone="entry" style={{left:position(entry)+'%'}}/><span className="pcr-intel-marker" style={{left:position(c.ltp)+'%'}} title={price(c.ltp)}/></div>}
  <PcrSignalIntelligence card={c}/>
  <p className="pcr-intel-foot">Expiry {c.expiry} · Max entry ₹{fmt(c.max_entry)} · Qty {c.quantity} · Full debit risk ₹{fmt(c.full_loss_reference)}. Conditional references, not actual fills or guaranteed stops.</p>
 </details>;
}
export function PcrSignalWorkspace({account,onAnalysis}:{account:string;onAnalysis:()=>void}){
 const [horizon,setHorizon]=useState<Horizon>('All'),[history,setHistory]=useState(false),[clock,setClock]=useState(Date.now);
 const [busy,setBusy]=useState(false),[error,setError]=useState('');const lock=useRef(false),alive=useRef(true);
 const exchanges=useKiteExchanges();
 const both=exchanges.includes('NFO')&&exchanges.includes('BFO');
 useEffect(()=>{alive.current=true;const update=()=>setClock(Date.now());const timer=setInterval(update,1000);window.addEventListener('focus',update);document.addEventListener('visibilitychange',update);return()=>{alive.current=false;clearInterval(timer);window.removeEventListener('focus',update);document.removeEventListener('visibilitychange',update);};},[]);
 const status=useQuery({queryKey:['pcr-signal-status',account],queryFn:async()=>{
  const x=await api.get<Status>(base+'/signal-status?'+new URLSearchParams({account_id:account}));
  if(x.account_id!==account||!['open','closed','unknown'].includes(x.market)||typeof x.connected!=='boolean'||typeof x.scanner_configured!=='boolean'||x.live_entry_authorized!==false)throw Error('Scanner status unavailable');
  return x;
 },refetchInterval:30000,retry:false});
 const jobs=useQuery({queryKey:['pcr-signal-job',account],queryFn:async()=>{
  const x=await api.get<{account_id:string;job:Job|null}>(base+'/automatic-scan?'+new URLSearchParams({account_id:account}));
  if(x.account_id!==account||(x.job!==null&&!validAutomaticJob(x.job,account)))throw Error('Signal feed unavailable');
  return x.job;
 },refetchInterval:5000,retry:false});
 const job=jobs.isError?null:jobs.data;
 const ready=!status.isError&&status.data?.market==='open'&&status.data.connected&&status.data.scanner_configured&&both;
 const cooling=job?.ended_ms!=null&&clock-job.ended_ms<35000;
 const cards=(job?.rows??[]).flatMap(r=>r.card&&exchanges.includes(r.card.exchange as 'NFO'|'BFO')?[r.card]:[]).sort((a,b)=>b.signal_ms-a.signal_ms);
 const fresh=status.data?.market==='open'&&status.data.connected&&!status.isError?cards.filter(c=>isFresh(c,clock)):[]; 
 const visible=fresh.filter(c=>horizon==='All'||category(c.mode)===horizon);
 const evaluated=job?.rows.filter(r=>r.state==='candidate'||r.state==='wait').length??0;
 async function act(stop:boolean){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError('');
  try{
   if(stop&&job){await api.post(base+'/automatic-stop',{account_id:account,job_id:job.job_id});}
   else {if(!ready||jobs.isError||jobs.isPending||job?.state==='running'||cooling)return;const x=await api.post<Job>(base+'/universe-scan',{account_id:account,scan_all:true});if(!validAutomaticJob(x,account))throw Error('Scanner response unavailable');}
   if(alive.current)await jobs.refetch();
  }catch(e){if(alive.current)setError(e instanceof Error?e.message:'Scanner request failed');}
  finally{lock.current=false;if(alive.current)setBusy(false);}
 }
 const message=status.isPending?'Checking market status…':status.isError?'Market status unavailable.':!status.data?.connected?'Connect Zerodha Kite.':status.data.market==='closed'?'Market closed. No fresh signals.':status.data.market==='unknown'?'Market session unavailable.':!status.data.scanner_configured?'Scanner configuration required.':!both?'Enable NFO and BFO for the full scan.':job?.state==='running'?'Scanning eligible instruments…':job?.state==='interrupted'?'Scan interrupted.':job?.state==='completed'?'Scan complete.':'Ready to scan.';
 return <section className="pcr-signal-workspace" aria-label="Extended PCR signals">
  <header className="pcr-signal-line"><div><h2>PCR Signals</h2><small>Zerodha Kite · continuation candidates</small></div><button type="button" onClick={onAnalysis}>Analysis</button></header>
  <div className="pcr-signal-status"><p role="status">{message}</p><div className="pcr-signal-line"><span>{fresh.length} fresh · {evaluated}/{job?.enrolled??0} scanned</span>{job?.state==='running'?<button type="button" disabled={busy} onClick={()=>void act(true)}>Stop scan</button>:<button type="button" disabled={!ready||busy||jobs.isError||jobs.isPending||cooling} onClick={()=>void act(false)}>Start scan</button>}</div></div>
  {(error||jobs.isError)&&<p role="alert">{error||'Signal feed unavailable.'}</p>}
  <nav aria-label="PCR signal horizons">{horizons.map(h=><button type="button" key={h} aria-pressed={horizon===h} onClick={()=>setHorizon(h)}>{h}</button>)}</nav>
  {visible.length?visible.map(c=><SignalCard key={JSON.stringify([c.exchange,c.symbol,c.mode,c.signal_ms])} card={c} now={clock}/>):<div className="pcr-signal-empty">{horizon==='Scalp'?'Scalp feed not connected to this scanner. Saved stock stream results appear in History.':'No current '+(horizon==='All'?'PCR':horizon)+' candidates.'}</div>}
  <details onToggle={e=>setHistory(e.currentTarget.open)}><summary>History</summary>{history&&<><p>Previous scan candidates · not current entry prices</p>{cards.filter(c=>!fresh.includes(c)&&(horizon==='All'||category(c.mode)===horizon)).map(c=><SignalCard key={JSON.stringify([c.exchange,c.symbol,c.mode,c.signal_ms])} card={c} now={clock} historical/>)}
  <PcrSavedOpportunities key={account} account={account} strategy={horizon} autoLoad/></>}</details>
 </section>;
}
