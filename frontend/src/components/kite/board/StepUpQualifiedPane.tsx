import React, {useEffect,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';

type Mode='unified'|'sector';
type Preview={status:string;reason:string;contract:{key:string;expiry:string;strike:number;lot_size:number}|null;bid?:number;ask?:number;quote_time?:string};
type Watch={key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;received_at:string;trigger_time:string|null;option_preview?:Preview};
type Scan={signal_source:string;mode:Mode;market_open:boolean;reason:string|null;watches:Watch[];original_ticker:{expected:number;supported:number;observed:number;unsupported:Record<string,string>;invalid?:Record<string,string>;opening_missing?:number;subscription_issue?:string|null;queue_depth?:number;feed_blocked:boolean;raw_watch_count:number}|null;fresh_count:number;reference_count:number;classification_issue:string|null;live_execution:boolean};
const px=(v:number|undefined)=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'—';

export function StepUpQualifiedPane(){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const enabled=!sim&&!!account&&broker.data?.connected===true;
  const [mode,setMode]=useState<Mode>('unified');
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{const timer=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(timer);},[]);
  const q=useQuery<Scan>({
    queryKey:['stepup-original-scan',account,mode],
    queryFn:({signal})=>api.get<Scan>('/api/v1/stepup/dynamic-scan?'+new URLSearchParams({account_id:account,source:'original',mode}),{signal}),
    enabled,retry:false,refetchInterval:15000,gcTime:0,refetchOnWindowFocus:true
  });
  const data=enabled&&!q.isError&&q.data?.signal_source==='original'&&q.data.mode===mode&&q.data.live_execution===false&&now-q.dataUpdatedAt<=20000?q.data:undefined;
  const coverage=data?.original_ticker;
  const fresh=(r:Watch)=>{const age=now-Date.parse(r.received_at);return Number.isFinite(age)&&age>=0&&age<=10000;};
  const watches=data?.market_open&&coverage&&!coverage.feed_blocked?(data.watches??[]).filter(r=>fresh(r)&&(side==='ALL'||r.watch_side===side)):[];
  const message=!enabled?'Connect a real Kite account.':q.isError?'Scanner unavailable; no cached watches are shown.':!data?'Waiting for fresh broker observations.':!data.market_open?'Market closed. The backend prepares the scanner before the next regular session.':coverage?.feed_blocked?'Ticker evidence incomplete. No qualified watches.':coverage?.opening_missing===coverage?.supported&&!!coverage?.supported?'Opening evidence missing. A complete new session is required.':data.reason??(!watches.length?'No currently qualified watches.':'Original StepUp Next watches; no order execution.');
  return <div className="stepup-panel">
    <div className="stepup-controls" aria-label="StepUp Next qualification">
      <button type="button" className="stepup-btn" aria-pressed={mode==='unified'} onClick={()=>setMode('unified')}>Unified · Top 5</button>
      <button type="button" className="stepup-btn" aria-pressed={mode==='sector'} onClick={()=>setMode('sector')}>Sectoral · Top 2 per sector</button>
      {(['ALL','CE','PE'] as const).map(s=><button key={s} type="button" className="stepup-btn" aria-pressed={side===s} onClick={()=>setSide(s)}>{s}</button>)}
    </div>
    <p className="stepup-next-message" role="status">{message}</p>
    {coverage&&<p className="stepup-next-message">Opening observations {coverage.observed}/{coverage.supported} · Unsupported {Object.keys(coverage.unsupported).length} · Market context {data?.fresh_count}/{data?.reference_count} · Missing opening {coverage.opening_missing??0} · Interrupted/invalid {Object.keys(coverage.invalid??{}).length}</p>}
    {coverage?.subscription_issue&&<p role="status">{coverage.subscription_issue}</p>}
    {data?.classification_issue&&<p role="status">Sector classification unavailable or invalid. Context-dependent watches may be withheld.</p>}
    <div className="stepup-table-wrap"><table className="stepup-table" aria-label="Qualified StepUp Next signals">
      <thead><tr><th>Instrument / sector</th><th>Watch</th><th>Underlying LTP</th><th>Underlying entry</th><th>Stop</th><th>Target</th><th>R/R</th><th>Observed option</th><th>Signal time (IST)</th></tr></thead>
      <tbody>{watches.length?watches.map(r=>{
        const p=r.option_preview, contract=p?.contract;
        const age=p?.quote_time?now-Date.parse(p.quote_time):Infinity;
        const observed=p?.status==='OBSERVED_DEPTH'&&age>=0&&age<=15000;
        return <tr key={r.key}><td><strong>{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.sector??'—'}</span></td>
          <td className={r.watch_side==='CE'?'stepup-cell-buy':'stepup-cell-sell'}>WATCH {r.watch_side}</td>
          <td>{px(r.ltp)}</td><td>{px(r.entry)}</td><td>{px(r.stop)}</td><td>{px(r.target)}</td><td>{px(r.reward_risk)}</td>
          <td>{contract?contract.key:'—'}{contract&&<span className="stepup-sub">{contract.expiry} · {contract.strike} · Lot {contract.lot_size}</span>}
            <span className="stepup-sub">{observed?'Bid '+px(p?.bid)+' · Ask '+px(p?.ask):'Option depth unavailable or stale'}</span></td>
          <td>{r.trigger_time??'—'}</td></tr>;
      }):<tr><td colSpan={9} className="stepup-empty">No current qualified watches.</td></tr>}</tbody>
    </table></div>
  </div>;
}
