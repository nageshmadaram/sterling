import React, {useEffect,useRef} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {k} from '../../../styles/kiteUI';

type Signal = {symbol:string;token:number;underlying:string;side:'CE'|'PE';lot_size:number;entry:string;target:string;stop:string;velocity:string;spread:string;timestamp_ms:number;sequence:number};
type ScanData = {signals:Signal[];recent_signals:Signal[];generated:number;frames:number;rejected:number;contracts:number;stocks:number};
type ScanStatus = {reference_stocks?:number|null;fresh_reference_stocks?:number|null;account_scope:string|null;session_date:string;market_phase:string;phase:string;reason:string|null;capture:{connected?:boolean;token_count?:number;sequence?:number;dropped?:number}|null;data:ScanData|null;mode:'SIGNALS';live_execution:false};
const base='/api/v1/apex/signals';
const reasons:Record<string,string>={
  CONNECT_MARKET_DATA_ACCOUNT:'Connect your active Zerodha market-data account.',
  ACCOUNT_TRANSITION:'Previous account scanner is shutting down.',
  ACCOUNT_CHANGED:'The selected account changed during scanner startup.',
  EXISTING_APEX_CAPTURE:'An existing Apex capture is active. Stop it before starting the signal scanner.',
  CAPTURE_ENDED_OR_ACCOUNT_CHANGED:'Market-data capture ended or the selected account changed.',
  MARKET_DATA_OR_DISCOVERY_UNAVAILABLE:'Market data or instrument discovery is unavailable. Check your broker session and retry.',
  CAPTURE_CLEANUP_REQUIRED:'Market-data capture cleanup requires operator attention.',
  closed:'Market closed.',calendar_unknown:'Exchange calendar unavailable.',
};
const stamp=(ms:number)=>new Date(ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false});
const forbidden=(e:unknown)=>[401,403].includes((e as {status?:number}|null)?.status??0);
export function ApexBoard(){
  const qc=useQueryClient();
  const attempted=useRef<string|null>(null);
  const paused=useRef<string|null>(null);
  const status=useQuery({queryKey:['apex-live-signals'],queryFn:({signal})=>api.get<ScanStatus>(base+'/status',{signal}),refetchInterval:q=>forbidden(q.state.error)?false:2000,retry:false,gcTime:0,refetchOnMount:'always'});
  const action=useMutation({mutationFn:(verb:'start'|'stop')=>api.post<ScanStatus>(base+'/'+verb,{}),onSettled:()=>{void qc.invalidateQueries({queryKey:['apex-live-signals']});}});
  const s=status.isSuccess&&status.isFetchedAfterMount&&!status.isError?status.data:undefined;
  const scope=s?.account_scope&&s?.session_date?s.account_scope+':'+s.session_date:null;
  const ready=s?.phase==='READY'&&s.market_phase==='continuous';
  const pending=action.isPending;
  const mutate=action.mutate;
  useEffect(()=>{
    if(scope&&ready&&!pending&&attempted.current!==scope&&paused.current!==scope){
      attempted.current=scope;
      mutate('start');
    }
  },[scope,ready,pending,mutate]);
  const d=s?.data;
  const panel:React.CSSProperties={border:'1px solid '+k.border,borderRadius:10,padding:12,marginBottom:12,minWidth:0};
  const btn:React.CSSProperties={border:'1px solid '+k.border,borderRadius:8,padding:10,minHeight:44,background:k.bg,color:k.text,font:'inherit',fontWeight:600};
  const active=s?.phase==='RUNNING'&&s.market_phase==='continuous'&&s.capture?.connected===true;
  const signals=active?d?.signals??[]:[];
  const canStart=!!s&&s.market_phase==='continuous'&&!!s.account_scope&&(['READY','STOPPED','UNAVAILABLE'].includes(s.phase)||(s.phase==='BLOCKED'&&s.reason==='EXISTING_APEX_CAPTURE'))&&!pending;
  const canStop=!!s&&['RUNNING','STARTING'].includes(s.phase)&&!pending;
  const renderSignal=(row:Signal)=><article key={row.token+':'+row.sequence} style={{...panel,marginBottom:8}}>
    <div style={{display:'flex',justifyContent:'space-between',gap:8,flexWrap:'wrap'}}><strong>{row.symbol}</strong><span>{row.side} · {row.lot_size} qty</span></div>
    <div style={{display:'grid',gridTemplateColumns:'repeat(3,minmax(0,1fr))',gap:8,marginTop:8}}>
      {[['Entry',row.entry],['Target',row.target],['Stop',row.stop]].map(([label,value])=><div key={label}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong>{value}</strong></div>)}
    </div><p style={{color:k.dim,marginBottom:0}}>Observed {stamp(row.timestamp_ms)} IST · Velocity {Number(row.velocity).toFixed(2)} pts/s · Spread {row.spread}</p>
  </article>;
  return <section aria-label="Sterling Apex real-time signals" style={{height:'100%',overflow:'auto',minWidth:0,padding:12,boxSizing:'border-box',color:k.text,background:k.bg,fontSize:13,lineHeight:1.5}}>
    <header style={{display:'flex',justifyContent:'space-between',flexWrap:'wrap',gap:8,alignItems:'center'}}><h2 style={{fontSize:19,margin:0}}>Sterling Apex</h2><span style={{border:'1px solid '+k.border,borderRadius:20,padding:'4px 10px',fontWeight:600}}>LIVE SIGNALS</span></header>
    <p style={{color:k.dim}}>Stock-option momentum · 1-point target · minimum lot 1,000</p>
    <div style={panel}>
      <p role="status" style={{marginTop:0}}>Scanner: {status.isError?'Unavailable':s?.phase?.replaceAll('_',' ')??'Loading'} · Feed: {s?.capture?.connected?'Connected':s?.capture?'Disconnected':'Not active'}</p>
      <p>Market: {s?.market_phase?.replaceAll('_',' ')??'Unknown'} · Session: {s?.session_date??'—'}</p>
      {s?.reason&&<p role="alert">{reasons[s.reason]??s.reason.replaceAll('_',' ')}</p>}
      {status.isError&&<p role="alert">{forbidden(status.error)?'Sign in again to access your live signals.':'Signal scanner status is unavailable.'}</p>}
      {action.isError&&<p role="alert">Scanner request failed. Refresh before retrying.</p>}
      <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:8}}>
        <button type="button" style={btn} disabled={!canStart} onClick={()=>{paused.current=null;attempted.current=scope;mutate('start');}}>Start scanner</button>
        <button type="button" style={btn} disabled={!canStop} onClick={()=>{paused.current=scope;mutate('stop');}}>Stop scanner</button>
        <button type="button" style={btn} onClick={()=>{action.reset();void status.refetch();}}>Refresh</button>
      </div>
    </div>
    <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:8}}>
      {[['Active signals',active?signals.length:'—'],['Generated this session',d?.generated??'—'],['Stocks monitored',d?.stocks??'—'],['Option contracts',d?.contracts??'—'],['Observed frames',d?.frames??'—'],['Rejected observations',d?.rejected??'—']].map(([label,value])=><div key={label} style={panel}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong style={{fontSize:18}}>{value}</strong></div>)}
    </div>
    {s?.reference_stocks!=null&&<p style={{color:k.dim}}>Fresh reference quotes: {s.fresh_reference_stocks??'—'} / {s.reference_stocks} eligible stocks.</p>}
    <section aria-label="Current live signals"><h3>Current signals</h3>{signals.length?signals.map(renderSignal):<p style={{color:k.dim}}>{active?'No qualifying fresh signals at this time.':'Waiting for an active scanner and fresh quotes.'}</p>}</section>
    <section aria-label="Recent signal history"><h3>Recent signals · current session</h3>{d?.recent_signals?.length?d.recent_signals.map(renderSignal):<p style={{color:k.dim}}>No session signals recorded.</p>}</section>
    <p style={{color:k.dim,fontSize:11}}>Quote-derived opportunities, not executed orders. Coverage is limited to discovered eligible contracts. Recent signals are in-memory session observations, not persistent trading records. Thresholds are uncalibrated; a one-point target is not a guaranteed outcome.</p>
  </section>;
}
