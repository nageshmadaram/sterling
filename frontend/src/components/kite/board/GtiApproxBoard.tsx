import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';

type Signal = {signal:string; side:'CE'|'PE'; zone:string; entry:number; stop:number; target:number;
  index_risk:number; signal_at:string; status:string; exit_reason?:string; exit_price?:number; index_r?:number};
type Snapshot = {volume_source:string; volume_basis:string; as_of:string; session:{
  date:string; atr:number|null; compression_count:number; fake_breakout_risk:boolean; bias:number;
  no_trade:boolean; zones:Record<string,[number,number]|null>; signals:Signal[];
  reference:[number,number,number]|null; skipped:number;
}};
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const fmt=(n:number|null|undefined)=>n==null?'—':n.toFixed(2);
export function GtiApproxBoard(){
  const [date,setDate]=useState(today);
  const [interval,setInterval]=useState(5);
  const broker=useKiteStatus();
  const simulation=useIsSimulation();
  const account=(broker.data as {account_id?:string}|undefined)?.account_id;
  const enabled=!!account && broker.data?.connected===true && !simulation && !!date;
  const query=useQuery<Snapshot>({queryKey:['gti-approx',account,date,interval],enabled,
    retry:false,gcTime:0,staleTime:60000,refetchOnWindowFocus:false,
    refetchInterval:date===today()?300000:false,
    queryFn:({signal})=>{
      if(!enabled||!account)throw new Error('Active Kite account required');
      const qs=new URLSearchParams({account_id:account,session_date:date,interval:String(interval)});
      return api.get<Snapshot>('/api/v1/gti-approx/signals?'+qs,{signal});
    }});
  const data=enabled&&!query.isError?query.data:undefined;
  const s=data?.session;
  return <section aria-label="GTI-Approx research signals" style={{height:'100%',overflow:'auto',padding:12,display:'flex',flexDirection:'column',gap:12}}>
    <header><strong>GTI-Approx</strong> <small>Unofficial · research only</small></header>
    <div style={{display:'flex',alignItems:'center',gap:8,flexWrap:'wrap'}}>
      <label>Date <input type="date" value={date} max={today()} onChange={e=>setDate(e.target.value)}/></label>
      <label>Timeframe <select value={interval} onChange={e=>setInterval(Number(e.target.value))}><option value={3}>3m</option><option value={5}>5m</option></select></label>
      <button type="button" disabled={!enabled||query.isFetching} onClick={()=>void query.refetch()}>Refresh</button>
    </div>
    <small>Index levels only. CE/PE direction candidates, not verified option trades. No live execution.</small>
    {!enabled&&<p>Connect a real Kite account to load confirmed candles.</p>}
    {enabled&&query.isFetching&&<p role="status">Loading confirmed market data…</p>}
    {enabled&&query.isError&&<p role="alert">Research data unavailable: {query.error instanceof Error?query.error.message:'Broker history incomplete'}</p>}
    {s&&data&&<>
      <div><strong>{s.no_trade?'NO TRADE':'COMPRESSION D'+s.compression_count}</strong> · {s.bias===1?'BUY bias':s.bias===-1?'SELL bias':'Neutral'}
      {s.fake_breakout_risk?' · Fake-breakout risk':''} · ATR {fmt(s.atr)}</div>
      <small>Volume: {data.volume_source} (single futures contract proxy; not continuous) · As of {data.as_of}</small>
      <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:8}}>
        {Object.entries(s.zones).map(([name,z])=><div key={name}><small>{name.replaceAll('_',' ')}</small><div>{z?fmt(z[0])+' – '+fmt(z[1]):'Unavailable'}</div></div>)}
      </div>
      <div>Reference: {s.reference?fmt(s.reference[2])+' – '+fmt(s.reference[1]):'Waiting'} · Skipped {s.skipped}</div>
      {s.signals.length===0&&<p>No qualifying index signals on this session.</p>}
      {s.signals.map(x=><details key={x.signal_at+'-'+x.zone} style={{border:'1px solid var(--k-border)',borderRadius:8,padding:10}}>
        <summary><strong>NIFTY · {x.side}</strong> · {x.signal} · {x.status} · {fmt(x.entry)}</summary>
        <small>{x.signal_at} · {x.zone}</small>
        <div style={{display:'grid',gridTemplateColumns:'repeat(3,minmax(0,1fr))',gap:8,marginTop:8}}>
          <div>Index entry<strong style={{display:'block'}}>{fmt(x.entry)}</strong></div>
          <div>Index SL<strong style={{display:'block'}}>{fmt(x.stop)}</strong></div>
          <div>Index target<strong style={{display:'block'}}>{fmt(x.target)}</strong></div>
        </div>
        {x.exit_reason&&<p>{x.exit_reason} · {fmt(x.exit_price)} · {fmt(x.index_r)}R (index only)</p>}
      </details>)}
    </>}
  </section>;
}
