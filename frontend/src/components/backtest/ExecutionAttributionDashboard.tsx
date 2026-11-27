import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { useView } from '../../store/useViewStore';
import { useReplayActive, useReplayIsHistorical } from '../../hooks/useReplayStore';

const BASE = '/api/v1/lanes';
const GROUPS = [
  ['supertrend','SuperTrend'], ['gamma_unwind','Gamma-Unwind'], ['snapback','Snapback'],
  ['ema_trend','EMA Trend'], ['other','Other origins (excluded from strategy evaluation)'],
  ['unattributed','Unattributed'],
] as const;
type Counts = Record<string, number>;
type Amounts = Record<string, string>;
type AccountList = {accounts: string[]; tenant_kind: string};
type StrategyRow = {intent_count:number; fill_increment_count:number; exactly_linked_fill_increments:number;
  fill_increments_without_fee_source:number; recorded_order_fees_inr:string; observed_turnover_inr:string;
  reconciliation_required_intents:number; projection_pending_intents:number; intent_states:Counts};
type Fill = {increment_id:number; order_id:string; symbol:string; side:string; signed_quantity:number;
  strategy_group:string; day_iso:string; price:string; recorded_fees_inr:string; fee_evidence_class?:string;
  fee_source:string|null; link_status:string; signal_id:string|null};
type Attempt = {attempt_id:string; strategy_id:string; symbol:string; outcome:string; reason_category:string; intent_key:string};
type Attribution = {account_id:string; tenant_kind:string; start_day:string; end_day:string; observed_data:boolean;
  intent_count:number; fill_increment_count:number; strategies:Record<string,StrategyRow>;
  fill_link_status_counts:Counts; fill_trace:Fill[]; ledger_recorded_realized_delta_inr:string;
  fee_evidence:{increment_counts_by_class:Counts; recorded_fees_inr_by_class:Amounts; contract_note_reconciliation:string};
  submission_attempts:{count:number; coverage:string; reason_counts:Counts; outcome_counts:Counts; trace:Attempt[]};
  separate_recorded_pnl_events:{count:number;recorded_pnl_inr:string}; unscoped_legacy_pnl_event_count:number;
  limitations:string[]};
type Holding = {symbol:string; status:string; strategy_group:string|null; reasons:string[];
  recomputed_net_quantity:number|null; exclusive_open_cost_basis_inr:string|null;
  exclusive_recorded_gross_realized_inr:string|null; exclusive_recorded_net_realized_inr:string|null;
  recorded_fee_sources:string[]; recorded_cost_coverage_complete:boolean};
type Inventory = {account_id:string; tenant_kind:string; holdings:Holding[]; holding_status_counts:Counts;
  report_observed_ms:number; owner_scoped_reservations:{intent_count:number; recorded_held_capital_inr:string;
  by_order_origin:Amounts; reservation_evidence_status_counts:Counts};
  separate_or_unscoped_pnl_event_count:number; limitations:string[]};
type Selection = {account:string; start:string; end:string; revision:number};
const fmt = (value: string | null | undefined) => value == null ? 'Not established' : `₹${value}`;
const readable = (value:string) => value.replaceAll('_',' ').toLowerCase();
const label = (key:string) => GROUPS.find(([id])=>id===key)?.[1] ?? key;
function istDay() {
  const parts = new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts();
  const part = (type:string) => parts.find(p=>p.type===type)?.value ?? '';
  return `${part('year')}-${part('month')}-${part('day')}`;
}
const tableStyle = {borderCollapse:'collapse' as const,width:'100%',fontSize:12};
const cell = {padding:'8px 10px',textAlign:'left' as const,borderBottom:'1px solid var(--k-border, #7774)',verticalAlign:'top' as const};
const panel = {padding:12,border:'1px solid var(--k-border, #7774)',borderRadius:8,minWidth:0};
function EvidenceTable({headers,rows}:{headers:string[]; rows:{id:string;cells:(string|number)[]}[]}) {
  if (!rows.length) return <p>No records in this evidence scope.</p>;
  return <div style={{overflowX:'auto'}}><table style={tableStyle}><thead><tr>{headers.map(h=><th key={h} scope="col" style={cell}>{h}</th>)}</tr></thead>
    <tbody>{rows.map(row=><tr key={row.id}>{row.cells.map((v,i)=><td key={i} style={cell}>{v}</td>)}</tr>)}</tbody></table></div>;
}
function CountsView({counts}:{counts:Counts}) {
  return <EvidenceTable headers={['Evidence category','Count']} rows={Object.entries(counts).map(([key,count])=>({id:key,cells:[readable(key),count]}))}/>;
}
function AttributionReport({report}:{report:Attribution}) {
  return <>
    <section style={panel} aria-label="Execution coverage">
      <h3>Execution coverage · {report.start_day} – {report.end_day} (IST)</h3>
      {!report.observed_data && <p role="status">No recorded evidence in this date range. This does not establish zero losses, zero risk or inactivity.</p>}
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',gap:8}}>
        <div style={panel}>Journal intents<br/><strong>{report.intent_count}</strong></div>
        <div style={panel}>Fill increments<br/><strong>{report.fill_increment_count}</strong></div>
        <div style={panel}>Returned canonical calls<br/><strong>{report.submission_attempts.count}</strong></div>
        <div style={panel}>Recorded account ledger delta<br/><strong>{fmt(report.ledger_recorded_realized_delta_inr)}</strong></div>
      </div>
      <p>Intents are grouped by creation date; increments by ledger date. Neither count is a count of completed trades.</p>
      <EvidenceTable headers={['Order origin','Intents','Increments','Exact links','Missing fee source','Recorded fees','Turnover','Recon. / projection pending']}
        rows={GROUPS.flatMap(([key,name])=>{const row=report.strategies[key];return row?[{id:key,cells:[name,row.intent_count,row.fill_increment_count,
          row.exactly_linked_fill_increments,row.fill_increments_without_fee_source,fmt(row.recorded_order_fees_inr),
          fmt(row.observed_turnover_inr),`${row.reconciliation_required_intents} / ${row.projection_pending_intents}`]}]:[];})}/>
      <details><summary>Order linkage status</summary><CountsView counts={report.fill_link_status_counts}/></details>
      <details><summary>Intent states by origin</summary>{GROUPS.map(([key,name])=>report.strategies[key]&&<div key={key}><h4>{name}</h4><CountsView counts={report.strategies[key].intent_states}/></div>)}</details>
    </section>
    <section style={panel} aria-label="Fee provenance">
      <h3>Fee provenance</h3><p>Broker calculations are not contract notes or cash debits. Contract-note reconciliation: not established.</p>
      {report.fee_evidence ? <EvidenceTable headers={['Recorded fee evidence','Increments','Recorded amount']}
        rows={Object.entries(report.fee_evidence.increment_counts_by_class).map(([key,count])=>({id:key,cells:[readable(key),count,fmt(report.fee_evidence.recorded_fees_inr_by_class[key])]}))}/>
        : <p>Fee-class breakdown unavailable from this backend version.</p>}
      <p>Separate P&amp;L events: {report.separate_recorded_pnl_events.count} · {fmt(report.separate_recorded_pnl_events.recorded_pnl_inr)} (not added to the shared ledger delta). Unscoped legacy events: {report.unscoped_legacy_pnl_event_count}.</p>
    </section>
    <section style={panel} aria-label="Submission outcomes">
      <h3>Submission outcomes</h3><p>{readable(report.submission_attempts.coverage)}. Missing observations are not proof that no order was attempted.</p>
      <CountsView counts={report.submission_attempts.reason_counts}/>
      <details><summary>Returned calls · first {Math.min(100,report.submission_attempts.trace.length)} of {report.submission_attempts.trace.length}</summary>
        <EvidenceTable headers={['Origin','Symbol','Outcome','Reason','Intent key']} rows={report.submission_attempts.trace.slice(0,100).map(row=>({id:row.attempt_id,cells:[row.strategy_id,row.symbol,readable(row.outcome),readable(row.reason_category),row.intent_key||'Not returned']}))}/>
      </details>
      <details><summary>Fill trace · first {Math.min(100,report.fill_trace.length)} of {report.fill_trace.length}</summary>
        <EvidenceTable headers={['Order','Symbol','Side / units','Origin','Link','Price','Fee evidence','Signal']} rows={report.fill_trace.slice(0,100).map(row=>({id:String(row.increment_id),
          cells:[row.order_id,row.symbol,`${row.side} / ${row.signed_quantity}`,label(row.strategy_group),readable(row.link_status),fmt(row.price),readable(row.fee_evidence_class||row.fee_source||'MISSING'),row.signal_id||'Unlinked']}))}/>
      </details>
    </section>
    <details style={panel}><summary>Attribution limitations</summary>{report.limitations.map(text=><p key={text}>{text}</p>)}</details>
  </>;
}
function InventoryReport({report}:{report:Inventory}) {
  const held=report.owner_scoped_reservations;
  return <section style={panel} aria-label="Inventory and reservations">
    <h3>Inventory and capital commitments · entire retained history</h3>
    <p>Independent snapshot, not restricted to the selected execution dates. Recorded cost basis is not current broker buying power.</p>
    <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',gap:8}}>
      <div style={panel}>Recorded held commitments<br/><strong>{fmt(held.recorded_held_capital_inr)}</strong></div>
      <div style={panel}>Held intents<br/><strong>{held.intent_count}</strong></div>
      <div style={panel}>Broker available margin<br/><strong>Not established</strong></div>
      <div style={panel}>Broker-reconciled free capital<br/><strong>Not established</strong></div>
    </div>
    <EvidenceTable headers={['Reservation origin','Recorded commitment']} rows={Object.entries(held.by_order_origin).map(([key,value])=>({id:key,cells:[label(key),fmt(value)]}))}/>
    <details><summary>Reservation evidence freshness</summary><CountsView counts={held.reservation_evidence_status_counts}/></details>
    <CountsView counts={report.holding_status_counts}/>
    <EvidenceTable headers={['Symbol','Recorded owner','Status / blockers','Net units','Open cost basis','Recorded gross delta','Recorded net delta']}
      rows={report.holdings.slice(0,100).map(row=>({id:row.symbol,cells:[row.symbol,row.strategy_group?label(row.strategy_group):'Unallocated',
        [readable(row.status),...row.reasons.map(readable)].join(' · '),row.recomputed_net_quantity??'Unknown',fmt(row.exclusive_open_cost_basis_inr),
        fmt(row.exclusive_recorded_gross_realized_inr),fmt(row.exclusive_recorded_net_realized_inr)]}))}/>
    {report.holdings.length>100&&<p>Showing first 100 of {report.holdings.length} holding records.</p>}
    <p>Amounts are diagnostic ledger subsets only. Separate or unscoped P&amp;L events: {report.separate_or_unscoped_pnl_event_count}. Strategy-wide profitability is not established.</p>
    <details><summary>Inventory limitations</summary>{report.limitations.map(text=><p key={text}>{text}</p>)}</details>
  </section>;
}
type BrokerComparison = {
  tenant_kind:string; account_id:string; read_started_ms:number; read_finished_ms:number;
  margin_observed_ms:number; comparison_status:string;
  margin:{equity_net_inr:string|null;equity_live_balance_inr:string|null;equity_debits_inr:string|null};
  owner_scoped_recorded_reservations_inr:string;
  positions:{exchange:string;symbol:string;product:string;broker_quantity:number;exclusive_recorded_quantity:number|null;recorded_strategy:string|null;status:string}[];
  unallocated_local_symbols:string[];excluded_non_derivative_position_rows:number;limitations:string[];
};
function BrokerEvidence({account}:{account:string}) {
  const [revision,setRevision]=useState(0);
  const evidence=useQuery<BrokerComparison>({
    queryKey:['arc-evidence','broker',account,revision],enabled:revision>0,
    queryFn:({signal})=>api.get(`${BASE}/broker-reconciliation?account_id=${encodeURIComponent(account)}`,{signal}),
    retry:false,gcTime:0,refetchOnWindowFocus:false,refetchOnReconnect:false,staleTime:Infinity
  });
  const data=evidence.data?.tenant_kind==='LIVE_TENANT'&&evidence.data.account_id===account?evidence.data:null;
  return <section style={panel} aria-label="Broker observation and derivative comparison">
    <h3>Broker observation and derivative comparison</h3>
    <p>Requires a current Kite login for this real account. Explicit read only; no order, credential refresh or permission change.</p>
    <button type="button" className="sb-tool" disabled={evidence.isFetching}
      onClick={()=>setRevision(n=>n+1)}>Read broker positions and margin</button>
    {revision>0&&evidence.isFetching&&<p role="status">Checking broker identity and stable position observations…</p>}
    {revision>0&&evidence.isError&&<p role="alert">Broker evidence unavailable: {evidence.error.message}</p>}
    {revision>0&&evidence.isSuccess&&!data&&<p role="alert">Broker evidence identity mismatch.</p>}
    {revision>0&&!evidence.isFetching&&!evidence.isError&&data&&<>
      <p>Observed at {new Date(data.margin_observed_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST. Historical snapshot, not a continuous quote.</p>
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',gap:8}}>
        <div style={panel}>Broker equity net<br/><strong>{fmt(data.margin.equity_net_inr)}</strong></div>
        <div style={panel}>Broker live balance<br/><strong>{fmt(data.margin.equity_live_balance_inr)}</strong></div>
        <div style={panel}>Broker reported debits<br/><strong>{fmt(data.margin.equity_debits_inr)}</strong></div>
        <div style={panel}>Owner-scoped recorded commitments<br/><strong>{fmt(data.owner_scoped_recorded_reservations_inr)}</strong></div>
      </div>
      <p>Reconciled free capital: not established. These values cannot be added or subtracted without proving reservation overlap.</p>
      <EvidenceTable headers={['Venue','Symbol','Product','Broker units','Exclusive recorded units','Recorded origin','Comparison']}
        rows={data.positions.slice(0,100).map(row=>({id:`${row.exchange}:${row.symbol}:${row.product}`,
          cells:[row.exchange,row.symbol,row.product,row.broker_quantity,row.exclusive_recorded_quantity??'Unknown',
                 row.recorded_strategy?label(row.recorded_strategy):'Unallocated',readable(row.status)]}))}/>
      {data.positions.length>100&&<p>Showing first 100 of {data.positions.length} comparisons.</p>}
      <p>Unallocated local symbols: {data.unallocated_local_symbols.length}. Excluded non-derivative position rows: {data.excluded_non_derivative_position_rows}.</p>
      {data.unallocated_local_symbols.length>0&&<details><summary>Unallocated symbol identities (first 100)</summary><p>{data.unallocated_local_symbols.slice(0,100).join(', ')}</p></details>}
      <details><summary>Comparison limitations</summary>{data.limitations.map(value=><p key={value}>{value}</p>)}</details>
    </>}
  </section>;
}
function ScopedDashboard({view}:{view:'live'|'simulation'}) {
  const [account,setAccount]=useState('');
  const [start,setStart]=useState(istDay);
  const [end,setEnd]=useState(istDay);
  const [selection,setSelection]=useState<Selection|null>(null);
  const accounts=useQuery<AccountList>({queryKey:['arc-evidence','accounts',view],queryFn:({signal})=>api.get(`${BASE}/attribution/accounts`,{signal}),retry:false,staleTime:0,gcTime:0});
  const expected=view==='simulation'?'SIMULATION':'LIVE_TENANT';
  const choices=!accounts.isFetching&&!accounts.isError&&accounts.data?.tenant_kind===expected?accounts.data.accounts:[];
  const selected=choices.includes(account)?account:choices[0]||'';
  const valid=Boolean(selected&&start&&end&&end>=start&&(Date.parse(end)-Date.parse(start))/86400000<=30);
  const active=!accounts.isError&&selection&&selection.account===selected&&selection.start===start&&selection.end===end?selection:null;
  const params=active?new URLSearchParams({account_id:active.account,start_day:active.start,end_day:active.end}).toString():'';
  const attribution=useQuery<Attribution>({queryKey:['arc-evidence','attribution',view,active],enabled:Boolean(active),
    queryFn:({signal})=>api.get(`${BASE}/attribution?${params}`,{signal}),retry:false,gcTime:0,refetchOnWindowFocus:false,refetchOnReconnect:false});
  const inventory=useQuery<Inventory>({queryKey:['arc-evidence','inventory',view,active],enabled:Boolean(active),
    queryFn:({signal})=>api.get(`${BASE}/inventory-reconciliation?account_id=${encodeURIComponent(active!.account)}`,{signal}),
    retry:false,gcTime:0,refetchOnWindowFocus:false,refetchOnReconnect:false});
  function load(event:FormEvent) {event.preventDefault();if(valid)setSelection({account:selected,start,end,revision:(selection?.revision??0)+1});}
  const a=active&&attribution.data?.tenant_kind===expected&&attribution.data.account_id===selected&&attribution.data.start_day===start&&attribution.data.end_day===end?attribution.data:null;
  const i=active&&inventory.data?.tenant_kind===expected&&inventory.data.account_id===selected?inventory.data:null;
  return <section aria-label="Execution evidence dashboard" style={{display:'grid',gap:12,padding:12,minWidth:0}}>
    <header><h2>Execution evidence &amp; capital reconciliation</h2><p>{view==='simulation'?'Simulation tenant · virtual money':'Live tenant · recorded evidence only'} · read-only · economic acceptance inconclusive</p></header>
    <form onSubmit={load} style={{...panel,display:'flex',gap:10,flexWrap:'wrap',alignItems:'end'}}>
      <label>Evidence account<br/><select aria-label="Evidence account" value={selected} onChange={e=>setAccount(e.target.value)}>
        {!choices.length&&<option value="">No evidence account</option>}{choices.map(value=><option key={value} value={value}>{value}</option>)}</select></label>
      <label>Start day (IST)<br/><input type="date" value={start} onChange={e=>setStart(e.target.value)} required/></label>
      <label>End day (IST)<br/><input type="date" value={end} onChange={e=>setEnd(e.target.value)} required/></label>
      <button type="submit" className="sb-tool" disabled={!valid||accounts.isError||accounts.isFetching}>Load evidence</button>
      <button type="button" className="sb-tool" onClick={()=>void accounts.refetch()}>Refresh accounts</button>
    </form>
    {accounts.isFetching&&<p role="status">Reading evidence accounts…</p>}
    {accounts.isError&&<p role="alert">Evidence accounts unavailable: {accounts.error.message}</p>}
    {!accounts.isFetching&&!accounts.isError&&!choices.length&&<p>No retained account evidence found for this tenant.</p>}
    {!valid&&choices.length>0&&<p>Select an account and a valid date range of at most 31 inclusive days.</p>}
    {view==='live'&&selected&&!accounts.isError&&<BrokerEvidence key={selected} account={selected}/>}

    {active&&(attribution.isFetching||inventory.isFetching)&&<p role="status">Reading recorded evidence…</p>}
    {active&&attribution.isError&&<p role="alert">Execution report unavailable: {attribution.error.message}</p>}
    {active&&inventory.isError&&<p role="alert">Inventory report unavailable: {inventory.error.message}</p>}
    {active&&!attribution.isError&&!attribution.isFetching&&a&&<AttributionReport report={a}/>}
    {active&&!inventory.isError&&!inventory.isFetching&&i&&<InventoryReport report={i}/>}
    {active&&((attribution.isSuccess&&!a)||(inventory.isSuccess&&!i))&&<p role="alert">Report identity did not match the requested evidence scope.</p>}
  </section>;
}
export function ExecutionAttributionDashboard() {
  const view=useView();
  const replay=useReplayActive();
  const historical=useReplayIsHistorical();
  if(replay||historical)return <section style={panel}><h2>Execution evidence</h2><p>Exit the historical replay view to inspect the current account’s retained execution ledger. Replay results are never substituted for live or simulation evidence.</p></section>;
  return <ScopedDashboard key={view} view={view}/>;
}
