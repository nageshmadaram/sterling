import {summarizeArchive,type ArchiveObservation,type Horizon} from './pcrArchiveSummary';

export function PcrArchiveOutcomeSummary({rows,truncated,selected}:{rows:ArchiveObservation[];truncated:boolean;selected:'All'|Horizon}){
 const totals=summarizeArchive(rows).filter(s=>selected==='All'||s.horizon===selected);
 return <details className="pcr-coverage">
  <summary>Historical outcome summary</summary>
  <p>Counts of loaded, validated records for the selected instrument filter, including WAIT regardless of card display settings. {truncated?'More records available; this summary covers loaded records only.':'Summary covers the loaded records only.'} Records can contain overlapping windows or different hypotheses; this is not a representative backtest.</p>
  <div style={{overflowX:'auto'}}>
   <table><thead><tr><th>Horizon</th><th>Records</th><th>WAIT</th><th>Candidate</th><th>Decision only</th><th>Missed</th><th>Incomplete</th><th>Closed sample</th><th>Positive / negative / flat</th></tr></thead>
   <tbody>{totals.map(s=><tr key={s.horizon}><th scope="row">{s.horizon}</th><td>{s.loaded}</td><td>{s.wait}</td><td>{s.candidates}</td><td>{s.decisionOnly}</td><td>{s.missed}</td><td>{s.incomplete}</td><td>{s.completed}</td><td>{s.completed?s.positive+' / '+s.negative+' / '+s.flat:'—'}</td></tr>)}</tbody></table>
  </div>
  <p>Only completed sampled outcomes contribute to positive, negative and flat counts. No aggregate P&amp;L, actual fills, retention target, or performance qualification is inferred.</p>
 </details>;
}
