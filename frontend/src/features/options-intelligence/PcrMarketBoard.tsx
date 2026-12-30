import {useEffect,useRef,useState,type ReactNode} from 'react';
import {api} from '../../utils/api';
import {validDecisionCard,type Card} from './PcrAutomaticScan';

type Venue='NFO'|'BFO';
type Asset='index'|'stock';
type Identity={exchange:Venue;underlying:string;instrument_class:Asset;reason:string|null};
type Row=Identity&{mode:'continuation';expiry:string;state:'candidate'|'wait'|'incomplete'|'collecting';card:Card|null;evaluated_ms:number};
type Batch={account_id:string;cycle:number;monitor_id:string;universe_id:string;rows:Row[];
 excluded:Identity[];qualified:false;live_entry_authorized:false;retention:'transient_memory_only';evaluated_ms:number};
const base='/api/v1/kite/research-workspace/pcr/';
const key=(r:Identity)=>r.exchange+':'+r.underlying;
export function validBatch(x:Batch,account:string,venues:Venue[],previous:Batch|null,now:number){
 if(!x||x.account_id!==account||x.qualified!==false||x.live_entry_authorized!==false||
   x.retention!=='transient_memory_only'||!Number.isSafeInteger(x.evaluated_ms)||Math.abs(now-x.evaluated_ms)>30000||
   !/^[a-f0-9]{32}$/.test(x.monitor_id)||!/^[a-f0-9]{64}$/.test(x.universe_id)||
   x.cycle!==(previous?.cycle??0)+1||x.cycle>3||!Array.isArray(x.rows)||!x.rows.length||
   !Array.isArray(x.excluded)||x.excluded.length+x.rows.length>1024||
   (previous&&(x.universe_id!==previous.universe_id||x.monitor_id!==previous.monitor_id||
     x.rows.length!==previous.rows.length||x.evaluated_ms<=previous.evaluated_ms)))return false;
 const all=[...x.rows,...x.excluded];
 return all.every(r=>r&&venues.includes(r.exchange)&&typeof r.underlying==='string'&&r.underlying.length>0&&
  (r.reason===null||typeof r.reason==='string'))&&new Set(all.map(key)).size===all.length&&
  x.rows.every((r,i)=>['index','stock'].includes(r.instrument_class)&&r.mode==='continuation'&&
  /^\d{4}-\d{2}-\d{2}$/.test(r.expiry)&&r.evaluated_ms===x.evaluated_ms&&
  (!previous||(key(r)===key(previous.rows[i])&&r.expiry===previous.rows[i].expiry&&r.instrument_class===previous.rows[i].instrument_class))&&
  (r.state==='candidate'?x.cycle===3&&validDecisionCard(r.card,r)&&r.evaluated_ms-r.card!.quote_ms<=30000:
   r.card===null&&(r.state==='incomplete'||(x.cycle===3?r.state==='wait':r.state==='collecting'))));
}

type Props={account:string;venues:Venue[];configured:boolean;open:boolean;occupied:boolean;now:number;
 renderCard:(card:Card,expired:boolean)=>ReactNode;onRunning:(active:boolean)=>void};
export function PcrMarketBoard({account,venues,configured,open,occupied,now,renderCard,onRunning}:Props){
 const [snapshot,setSnapshot]=useState<Batch|null>(null);
 const [running,setRunning]=useState(false);
 const [error,setError]=useState('');
 const token=useRef(0),pending=useRef(false),session=useRef<string|null>(null);
 const timer=useRef<ReturnType<typeof setTimeout>|null>(null);
 const release=(id:string)=>void api.post(base+'foreground-stop',{account_id:account,monitor_id:id}).catch(()=>{});
 function cancel(unmount=false){
   ++token.current;
   if(timer.current)clearTimeout(timer.current);
   if(session.current)release(session.current);
   session.current=null;pending.current=false;onRunning(false);
   if(!unmount)setRunning(false);
 }
 useEffect(()=>()=>cancel(true),[]);
 useEffect(()=>{
   if(!configured)setSnapshot(null);
   if(!configured||!open||occupied)cancel();
 },[configured,open,occupied]);
 const block=!venues.length?'Enable NFO or BFO in Exchange Filters.':!configured?
   'Market-wide access is not configured for this account.':!open?'Market closed or session unverified.':
   occupied?'Close single-symbol research or wait for the other scan to finish.':'';
 function start(){
   if(block||pending.current)return;
   const id=++token.current;
   pending.current=true;setRunning(true);onRunning(true);setSnapshot(null);setError('');
   async function read(previous:Batch|null){
     if(id!==token.current)return;
     try{
       const x=await api.post<Batch>(base+'market-board',{account_id:account,exchanges:venues,monitor_id:previous?.monitor_id??null});
       if(!validBatch(x,account,venues,previous,Date.now())){
         if(x?.account_id===account&&/^[a-f0-9]{32}$/.test(x.monitor_id)&&!previous)release(x.monitor_id);
         throw Error('Kite coverage or response identity could not be verified.');
       }
       if(id!==token.current){if(x.cycle<3)release(x.monitor_id);return;}
       session.current=x.cycle<3?x.monitor_id:null;
       setSnapshot(x);
       if(x.cycle===3)cancel();
       else timer.current=setTimeout(()=>void read(x),35000);
     }catch(e){
       if(id===token.current){cancel();setSnapshot(null);setError(e instanceof Error?e.message:'Scan interrupted.');}
     }
   }
   void read(null);
 }
 return <section className="pcr-market" aria-label="Kite market overview">
  <header><strong>All eligible F&O · Zerodha</strong>
   <button type="button" disabled={!!block&&!running} onClick={()=>running?cancel():start()}>{running?'Stop market scan':'Scan indices & stocks'}</button>
  </header>
  <p role="status">{error||block||(running?'Reading Kite · '+(snapshot?.cycle??0)+'/3 observations complete':
    snapshot?.cycle===3?'Scan complete · '+snapshot.rows.length+' instruments evaluated or checked':snapshot?'Scan stopped.':'Ready for one market scan.')}</p>
  <div className="pcr-market-columns">
   {(['index','stock'] as const).map(asset=>{
     const rows=snapshot?.rows.filter(r=>r.instrument_class===asset)??[];
     const cards=rows.filter(r=>r.card).sort((a,b)=>b.card!.signal_ms-a.card!.signal_ms);
     const other=rows.filter(r=>!r.card);
     const fresh=(c:Card)=>open&&now>=c.quote_ms&&now-c.quote_ms<=30000;
     const count=cards.filter(r=>fresh(r.card!)).length;
     const title=asset==='index'?'Indices':'Stocks';
     return <section key={asset} aria-label={title+' research signals'}>
      <h3>{title} <small>{snapshot?.cycle===3?count+' current · '+rows.length+' checked':snapshot?rows.length+' enrolled':'Awaiting scan'}</small></h3>
      {!cards.length&&<p>{!snapshot?'No scan results yet.':snapshot.cycle<3?'Decision requires three readings.':!rows.length?'No eligible contracts.':'No confirmed signals in this scan.'}</p>}
      {cards.map(r=><div key={key(r)}>{renderCard(r.card!,!fresh(r.card!))}</div>)}
      {!!other.length&&<details><summary>Checks and reasons ({other.length})</summary>
       {other.map(r=><p key={key(r)}><b>{key(r)}</b> · {r.reason||r.state}</p>)}</details>}
     </section>;
   })}
  </div>
  {!!snapshot?.excluded.length&&<details><summary>Excluded instruments ({snapshot.excluded.length})</summary>
   {snapshot.excluded.map(r=><p key={key(r)}>{key(r)} · {r.reason}</p>)}</details>}
  <small>Three Kite readings · up to five paired strikes nearest the initial spot · nearest eligible later expiry · research only. Current quotes expire after 30 seconds.</small>
 </section>;
}
