import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';
import {numberLabel as n} from './types';
type Report={provider?:string;id:string;kind:'participants';report_date:string;columns:string[];participants:Record<string,Record<string,number>>;source:string;source_url:string;source_sha256:string};
export function ParticipantPositioning({accountId,apiBase:base='/api/v1/kite/research-workspace',providerId}:{accountId:string;apiBase?:string;providerId?:string}){
  const [date,setDate]=useState(''),[reports,setReports]=useState<Report[]>([]),[selected,setSelected]=useState('');const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const generation=useRef(0);useEffect(()=>()=>{generation.current++;},[]);
  const run=async(fetchReport:boolean)=>{
    if(busy)return;const current=++generation.current;setBusy(true);setError('');
    try{
      if(fetchReport){const r=await api.post<{account_id:string}>(base+'/participants',{account_id:accountId,report_date:date});if(r.account_id!==accountId)throw new Error('Participant response account was not confirmed.');}
      const result=await api.get<{account_id:string;snapshots:Report[]}>(base+'?'+new URLSearchParams({account_id:accountId,underlying:'NSE-PARTICIPANTS'}));
      if(current!==generation.current)return;
      if(result.account_id!==accountId||!Array.isArray(result.snapshots)||result.snapshots.some(r=>r.kind!=='participants'||(providerId&&r.provider!==providerId)||!Array.isArray(r.columns)||(!r.participants||typeof r.participants!=='object')||r.source!=='nse_participant_oi_daily_csv'||!/^https:\/\/nsearchives\.nseindia\.com\/content\/nsccl\/fao_participant_oi_[0-9]{8}\.csv$/.test(r.source_url)))throw new Error('Saved participant provenance was not confirmed.');
      setReports(result.snapshots);setSelected('');
    }catch(cause){if(current===generation.current){setReports([]);setError(cause instanceof Error?cause.message:'Participant source unavailable.');}}
    finally{if(current===generation.current)setBusy(false);}
  };
  const report=reports.find(r=>r.id===selected)??reports.at(-1);
  return <section aria-label="FII and DII participant positioning"><h4>FII / DII participant positioning</h4><p>NSE daily market-wide category OI, in reported contracts. These are end-of-day positions, not intraday institutional flow, cash-market flows or symbol-specific ownership. A missing or unreconciled report stays unavailable.</p>
    <form onSubmit={e=>{e.preventDefault();void run(true);}}><label>Participant report date<input type="date" required value={date} onChange={e=>setDate(e.target.value)}/></label><button disabled={busy}>Fetch official NSE participant report</button><button type="button" disabled={busy} onClick={()=>void run(false)}>Load saved participant reports</button></form>
    {busy&&<p role="status">Reading participant report…</p>}{error&&<p role="alert">{error}</p>}
    {!report?<p>No verified participant report loaded.</p>:<><label>Saved participant report<select value={report.id} onChange={e=>setSelected(e.target.value)}>{reports.map(r=><option key={r.id} value={r.id}>{r.report_date}</option>)}</select></label><p>EOD report {report.report_date} · {report.source} · <a href={report.source_url} target="_blank" rel="noreferrer">Official source CSV</a></p>
      <div className="research-table" role="region" aria-label="Participant positioning table scroll area" tabIndex={0}><table><caption>Participant-wise open interest · reported contracts</caption><thead><tr><th>Category / position</th>{['Client','DII','FII','Pro','TOTAL'].map(name=><th key={name}>{name}</th>)}</tr></thead><tbody>{report.columns.map(column=><tr key={column}><th>{column}</th>{['Client','DII','FII','Pro','TOTAL'].map(name=><td key={name}>{n(report.participants[name]?.[column])}</td>)}</tr>)}</tbody></table></div>
      <p>Source SHA-256 {report.source_sha256}</p>
    </>}
  </section>;
}
