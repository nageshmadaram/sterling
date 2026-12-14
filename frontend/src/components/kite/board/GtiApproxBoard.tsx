import {useState} from 'react';
import {useMutation,useQuery} from '@tanstack/react-query';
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
type Catalog = {captured_at:string;count:number;catalog_sha256:string};
type OptionRow = {signal_at:string;zone:string;status:string;reason?:string;
  contract?:{symbol:string;strike:number;side:string;expiry:string;lot_size:number};
  result?:{entry_premium:number;premium_stop:number;exit_premium:number;exit_reason:string;gross_pnl:number;net_pnl:number;quantity:number}|null};
type OptionSnapshot = Snapshot & {option_research:{rows:OptionRow[];modeled_count:number;unavailable_count:number;
  complete_net_pnl:number|null;modeled_subset_net_pnl:number|null}};
type StressScenario={scenario:string;fees_per_round_trip:number;slippage_points_each_side:number;matched_base_cohort:boolean;complete_sessions:number;by_volume_basis:Record<string,{trades:number;net_pnl:number;net_expectancy:number|null}>};
type Performance = {cost_sensitivity?:{all_scenarios_comparable:boolean;scenarios:StressScenario[]};expected_sessions:number;complete_sessions:number;missing_sessions:number;complete_range:boolean;
  by_volume_basis:Record<string,{trades:number;net_pnl:number;win_rate:number|null;profit_factor:number|null;net_expectancy:number|null;closed_trade_drawdown:number;premium_stop_count:number}>;
  sessions:{date:string;status:string;reason?:string}[]};
const basisName=(basis:string)=>basis==='observed_nearest_expiry_per_session'?'Observed per-session near-expiry futures':'Single listed futures proxy (not continuous)';
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const fmt=(n:number|null|undefined)=>n==null?'—':n.toFixed(2);
export function GtiApproxBoard(){
  const [date,setDate]=useState(today);
  const [interval,setInterval]=useState(5);
  const [rangeStart,setRangeStart]=useState('');
  const [rangeEnd,setRangeEnd]=useState('');
  const [stress,setStress]=useState(false);
  const [fees,setFees]=useState('');
  const [slippage,setSlippage]=useState('');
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
  const capture=useMutation<Catalog,Error,string>({
    mutationFn:(id)=>api.post<Catalog>('/api/v1/gti-approx/catalog?'+new URLSearchParams({account_id:id})),
  });
  const costsValid=fees.trim()!==''&&slippage.trim()!==''&&Number.isFinite(Number(fees))&&Number.isFinite(Number(slippage))
    &&Number(fees)>=0&&Number(fees)<=10000&&Number(slippage)>=0&&Number(slippage)<=100;
  const options=useQuery<OptionSnapshot>({
    queryKey:['gti-approx-options',account,date,interval,fees,slippage],enabled:false,retry:false,gcTime:0,
    queryFn:({signal})=>{
      if(!enabled||!account||!costsValid)throw new Error('Kite account and explicit costs required');
      const qs=new URLSearchParams({account_id:account,session_date:date,interval:String(interval),fees,slippage});
      return api.get<OptionSnapshot>('/api/v1/gti-approx/option-research?'+qs,{signal});
    }
  });
  const rangeValid=!!rangeStart&&!!rangeEnd&&rangeStart<=rangeEnd&&rangeEnd<today();
  const perf=useQuery<Performance>({
    queryKey:['gti-approx-performance',account,rangeStart,rangeEnd,interval,fees,slippage,stress],
    enabled:false,retry:false,gcTime:0,
    queryFn:({signal})=>{
      if(!enabled||!account||!costsValid||!rangeValid)throw new Error('Completed dates and explicit costs required');
      const qs=new URLSearchParams({account_id:account,start:rangeStart,end:rangeEnd,interval:String(interval),fees,slippage,stress:String(stress)});
      return api.get<Performance>('/api/v1/gti-approx/performance?'+qs,{signal});
    }
  });
  const report=enabled&&costsValid&&rangeValid&&!perf.isError&&!perf.isFetching?perf.data:undefined;
  const research=enabled&&costsValid&&!options.isError&&!options.isFetching?options.data?.option_research:undefined;
  const data=enabled&&!query.isError?query.data:undefined;
  const s=data?.session;
  return <section aria-label="GTI-Approx research signals" style={{height:'100%',overflow:'auto',padding:12,display:'flex',flexDirection:'column',gap:12}}>
    <header><strong>GTI-Approx</strong> <small>Unofficial · research only</small></header>
    <div style={{display:'flex',alignItems:'center',gap:8,flexWrap:'wrap'}}>
      <label>Date <input type="date" value={date} max={today()} onChange={e=>setDate(e.target.value)}/></label>
      <label>Timeframe <select value={interval} onChange={e=>setInterval(Number(e.target.value))}><option value={3}>3m</option><option value={5}>5m</option></select></label>
      <button type="button" disabled={!enabled||query.isFetching} onClick={()=>void query.refetch()}>Refresh</button>
    </div>
    <small>Index signals and separately modeled option economics. No executable fills or live execution.</small>
    <div style={{display:'flex',flexWrap:'wrap',gap:8,alignItems:'center'}}>
      <button type="button" disabled={!enabled||date!==today()||capture.isPending} onClick={()=>account&&capture.mutate(account)}>Capture today's contract catalog</button>
      {enabled&&date===today()&&capture.variables===account&&capture.data&&<small>Captured {capture.data.captured_at} · {capture.data.count} contracts</small>}
      {enabled&&date===today()&&capture.variables===account&&capture.isError&&<small role="alert">{capture.error.message}</small>}
    </div>
    <small>Capture before signals (before 11:20 IST). Missing or expired contract evidence blocks option P&amp;L.</small>
    <div style={{display:'flex',flexWrap:'wrap',gap:8,alignItems:'center'}}>
      <label>Fees / round trip (₹) <input type="number" min="0" max="10000" step="0.01" value={fees} onChange={e=>setFees(e.target.value)} style={{width:90}}/></label>
      <label>Slippage / side (pts) <input type="number" min="0" max="100" step="0.05" value={slippage} onChange={e=>setSlippage(e.target.value)} style={{width:85}}/></label>
      <button type="button" disabled={!enabled||!costsValid||options.isFetching} onClick={()=>void options.refetch()}>Evaluate options</button>
    </div>
    {enabled&&options.isFetching&&<p role="status">Evaluating actual option candles…</p>}
    {enabled&&costsValid&&options.isError&&<p role="alert">{options.error.message}</p>}
    {research&&<section aria-label="Modeled option research" style={{display:'flex',flexDirection:'column',gap:8}}>
      <strong>Modeled option P&amp;L · not fills</strong>
      <small>{research.modeled_count} modeled · {research.unavailable_count} unavailable</small>
      <div>Complete session net: {research.complete_net_pnl===null?'Unavailable':'₹'+fmt(research.complete_net_pnl)}</div>
      {research.complete_net_pnl===null&&research.modeled_subset_net_pnl!==null&&<small>Modeled subset only: ₹{fmt(research.modeled_subset_net_pnl)}</small>}
      {research.rows.map(row=><details key={row.signal_at+'-'+row.zone} style={{border:'1px solid var(--k-border)',borderRadius:8,padding:10}}>
        <summary><strong>{row.contract?.symbol??'Contract unavailable'}</strong> · {row.status}</summary>
        <small>{row.signal_at} · {row.contract?.expiry??row.zone}</small>
        {row.result?<div>Entry {fmt(row.result.entry_premium)} · SL {fmt(row.result.premium_stop)} · Exit {fmt(row.result.exit_premium)} · {row.result.exit_reason} · Net ₹{fmt(row.result.net_pnl)} ({row.result.quantity} qty)</div>:<p>{row.reason??'No verified premium data'}</p>}
      </details>)}
    </section>}

    <details style={{border:'1px solid var(--k-border)',borderRadius:8,padding:10}}>
      <summary><strong>Historical performance</strong></summary>
      <div style={{display:'flex',flexWrap:'wrap',gap:8,alignItems:'center',marginTop:8}}>
        <label>From <input type="date" value={rangeStart} max={today()} onChange={e=>setRangeStart(e.target.value)}/></label>
        <label>To <input type="date" value={rangeEnd} max={today()} onChange={e=>setRangeEnd(e.target.value)}/></label>
        <label><input type="checkbox" checked={stress} onChange={e=>setStress(e.target.checked)}/> Cost stress</label>
        <button type="button" disabled={!enabled||!costsValid||!rangeValid||perf.isFetching} onClick={()=>void perf.refetch()}>Evaluate archive</button>
      </div>
      {enabled&&perf.isFetching&&<p role="status">Reading archived sessions…</p>}
      {enabled&&rangeValid&&costsValid&&perf.isError&&<p role="alert">{perf.error.message}</p>}
      {report&&<>
        <p>{report.complete_sessions}/{report.expected_sessions} complete sessions · {report.missing_sessions} unavailable · {report.complete_range?'Complete single-basis range':'Incomplete or mixed-basis range'}</p>
        {Object.entries(report.by_volume_basis).map(([basis,m])=><section key={basis}>
          <strong>{basisName(basis)}</strong>
          <div>{m.trades} trades · Net ₹{fmt(m.net_pnl)} · Win rate {m.win_rate===null?'—':fmt(m.win_rate*100)+'%'}</div>
          <div>Profit factor {fmt(m.profit_factor)} · Expectancy ₹{fmt(m.net_expectancy)} · Closed-trade drawdown ₹{fmt(m.closed_trade_drawdown)} · Premium stops {m.premium_stop_count}</div>
        </section>)}
        {report.sessions.filter(r=>r.status!=='COMPLETE').map(r=><div key={r.date}><small>{r.date}: {r.reason??'Unavailable'}</small></div>)}
        {report.cost_sensitivity&&<section aria-label="Cost sensitivity">
          <strong>Cost sensitivity</strong>
          <small> · matched evidence cohort only</small>
          {!report.cost_sensitivity.all_scenarios_comparable&&<p>Some scenarios lack comparable coverage.</p>}
          {report.cost_sensitivity.scenarios.map(v=><div key={v.scenario} style={{marginTop:8}}>
            <div>{v.scenario.replaceAll('_',' ')} · Fees ₹{fmt(v.fees_per_round_trip)} · Slippage {fmt(v.slippage_points_each_side)} pts/side</div>
            {!v.matched_base_cohort?<small>Not comparable</small>:Object.entries(v.by_volume_basis).map(([b,m])=><div key={b}><small>{basisName(b)} · {m.trades} trades · Net ₹{fmt(m.net_pnl)} · Expectancy ₹{fmt(m.net_expectancy)}</small></div>)}
          </div>)}
        </section>}
        <small>Modeled fills, closed-trade drawdown only, no profitability or execution approval.</small>
      </>}
    </details>
    {!enabled&&<p>Connect a real Kite account to load confirmed candles.</p>}
    {enabled&&query.isFetching&&<p role="status">Loading confirmed market data…</p>}
    {enabled&&query.isError&&<p role="alert">Research data unavailable: {query.error instanceof Error?query.error.message:'Broker history incomplete'}</p>}
    {s&&data&&<>
      <div><strong>{s.no_trade?'NO TRADE':'COMPRESSION D'+s.compression_count}</strong> · {s.bias===1?'BUY bias':s.bias===-1?'SELL bias':'Neutral'}
      {s.fake_breakout_risk?' · Fake-breakout risk':''} · ATR {fmt(s.atr)}</div>
      <small>Volume: {data.volume_source} ({basisName(data.volume_basis)}) · As of {data.as_of}</small>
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
