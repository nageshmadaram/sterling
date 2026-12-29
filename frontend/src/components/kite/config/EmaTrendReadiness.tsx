import React from 'react';
import { api } from '../../../utils/api';
import type { EmaTrendMode } from '../../../types/emaTrend';
import {useEditionStore} from '../../../studio/editionStore';

interface Report {
  id: string; status: string; symbol: string; mode: string; completed_ms: number;
  checks: { name: string; status: string; detail: unknown }[];
}
const caption=(value:unknown)=>{
  if(typeof value!=='string'||!value.trim())return '—';
  const text=value.replace(/_/g,' ');
  return text===text.toUpperCase()?text.charAt(0)+text.slice(1).toLowerCase():text.charAt(0).toUpperCase()+text.slice(1);
};

export function EmaTrendReadiness({ symbols, modes, revision }: { symbols: string[]; modes: EmaTrendMode[]; revision: number }) {
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const [symbol, setSymbol] = React.useState('');
  const [mode, setMode] = React.useState('');
  const [report, setReport] = React.useState<Report | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState('');
  const [expanded,setExpanded]=React.useState<Record<string,boolean>>({});
  const selectedSymbol = symbols.includes(symbol) ? symbol : symbols[0] || '';
  const selectedMode = modes.includes(mode as EmaTrendMode) ? mode : modes[0] || '';
  const scope=React.useRef({revision,symbol:selectedSymbol,mode:selectedMode});
  scope.current={revision,symbol:selectedSymbol,mode:selectedMode};
  React.useEffect(() => { setReport(null); setError(''); setExpanded({}); }, [revision, selectedSymbol, selectedMode]);
  return <div className="su-ema-readiness" role={studio?'region':undefined} aria-label={studio?'EMA instrument readiness':undefined} style={{ fontSize: 12 }}>
    {studio&&<h3>Instrument readiness</h3>}
    <p>{studio?'Check one instrument and profile. Reads data only; no orders.':'Test one name and mode against your account. Reads data only; places no orders.'}</p>
    <div className="su-ema-readiness-controls" style={{display:'contents'}}>
    <label>{studio?'Instrument':'Acceptance instrument'} <select aria-label={studio?'Readiness instrument':'Acceptance instrument'} value={selectedSymbol} disabled={busy} onChange={event => setSymbol(event.target.value)}>
      {symbols.map(value => <option key={value}>{value}</option>)}
    </select></label>{' '}
    <label>{studio?'Profile':'Acceptance profile'} <select aria-label={studio?'Readiness profile':'Acceptance profile'} value={selectedMode} disabled={busy} onChange={event => setMode(event.target.value)}>
      {modes.map(value => <option key={value} value={value}>{studio?caption(value):value}</option>)}
    </select></label>{' '}
    <button type="button" className="sb-tool" aria-busy={busy} disabled={busy || !selectedSymbol || !selectedMode} onClick={async () => {
      const requested=scope.current;
      const current=()=>scope.current.revision===requested.revision&&scope.current.symbol===requested.symbol&&scope.current.mode===requested.mode;
      setBusy(true); setError(''); setReport(null); setExpanded({});
      try {
        const observed=await api.post<Report>('/api/v1/ema-trend/readiness/check', {
          symbol: requested.symbol, mode: requested.mode, expected_config_revision: requested.revision,
        });
        if(current())setReport(observed);
      } catch (failure) { if(current())setError((failure as Error).message); }
      finally { setBusy(false); }
    }}>{busy ? studio?'Checking…':'Checking broker connection…' : studio?'Check readiness':'Check connected readiness'}</button>
    </div>
    {studio&&(!selectedSymbol||!selectedMode)&&<p role="status">{!selectedSymbol?'Add an instrument to the scan universe.':'No profile available.'}</p>}
    {error && <p role="alert">Readiness check failed: {error}</p>}
    {report && <div role="status" className="su-ema-readiness-report">
      <p><strong>{studio?'Readiness':'Live readiness'}: {studio?caption(report.status):report.status}</strong> · {report.symbol} · {studio?caption(report.mode):report.mode} · Observation {new Date(report.completed_ms).toLocaleString()}</p>
      {studio?<dl className="su-readiness-checks">{Array.isArray(report.checks)?report.checks.map((check,index)=><div key={`${check.name}-${index}`}><dt>{caption(check.name)}</dt><dd><span data-state={check.status} title={check.status}>{caption(check.status)}</span>{typeof check.detail==='string'?<p>{check.detail}</p>:<details open={expanded[`${check.name}-${index}`]??false} onToggle={event=>{const open=event.currentTarget.open,key=`${check.name}-${index}`;setExpanded(previous=>previous[key]===open?previous:{...previous,[key]:open});}}><summary>Details</summary><pre>{JSON.stringify(check.detail,null,2)}</pre></details>}</dd></div>):<div><dt>Check details</dt><dd role="alert">Unavailable</dd></div>}</dl>:<ul>{Array.isArray(report.checks)?report.checks.map((check, index) => <li key={`${check.name}-${index}`}><strong>{check.name.replace(/_/g, ' ')}: {check.status}</strong> — {typeof check.detail === 'string' ? check.detail : JSON.stringify(check.detail)}</li>):<li role="alert">Check details unavailable.</li>}</ul>}
      <p>Report: {report.id}. Each check is an observation, not execution authorisation.</p>
    </div>}
  </div>;
}
