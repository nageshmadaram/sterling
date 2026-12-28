import {useState} from 'react';
import {StudioDisclosure} from '../../studio/StudioDisclosure';
import type {PcrSourceSnapshot} from './pcrDataContract';
import type {PcrObservation} from './pcrResearchModel';
import type {summarizeHistory} from './pcrPositioningHistory';
import {pcrCoverage} from './pcrDataCoverage';

export function PcrDataCoverage({snapshot,baseline,now,timeline}:{snapshot?:PcrSourceSnapshot;baseline?:PcrObservation|null;now?:number;timeline?:ReturnType<typeof summarizeHistory>}){
  const [filter,setFilter]=useState<'all'|'gaps'>('all');
  const rows=pcrCoverage(snapshot,baseline,now,timeline);
  const good=rows.filter(x=>x.status==='Received'||x.status==='Calculated').length;
  return <section aria-label="PCR data coverage" className="pcr-coverage">
    <h3>Data coverage</h3>
    <p>Active source: Zerodha Kite · REST research snapshot · No broker data merging.</p>
    {snapshot&&<p>{snapshot.underlying} · {snapshot.venue} · {snapshot.expiry} · Oldest option quote {new Date(snapshot.sourceTime).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
    <p role="status">{snapshot?good+' of '+rows.length+' requirements received or calculated for this returned snapshot.':'No admitted snapshot. Received fields are not verified.'} This is not a trading-readiness or subscription score.</p>
    <StudioDisclosure currentContents label="Adapter notes"><p>FYERS, Dhan, Upstox and TrueData: future PCR adapters; not active. Existing broker and TrueData settings are unchanged.</p></StudioDisclosure>
    <nav aria-label="Data coverage filter"><button type="button" aria-pressed={filter==='all'} onClick={()=>setFilter('all')}>All fields</button><button type="button" aria-pressed={filter==='gaps'} onClick={()=>setFilter('gaps')}>Gaps only</button></nav>
    <div className="pcr-coverage-scroll" role="region" aria-label="Coverage requirements" tabIndex={0}><table><caption>Required field, origin, observed status and evidence</caption><thead><tr><th scope="col">Required data</th><th scope="col">Origin</th><th scope="col">Status</th><th scope="col">Evidence / limitation</th></tr></thead><tbody>
      {rows.filter(x=>filter==='all'||!['Received','Calculated'].includes(x.status)).map(x=><tr key={x.field}><th scope="row">{x.field}</th><td>{x.origin}</td><td data-coverage-status={x.status}>{x.status}</td><td>{x.detail}</td></tr>)}
    </tbody></table></div>
    <StudioDisclosure currentContents label="Admission notes"><p>Provider credentials or a configured subscription alone do not establish live delivery. Future streaming admission must verify selected account, exchange, segment, source clock and continuity.</p></StudioDisclosure>
  </section>;
}
