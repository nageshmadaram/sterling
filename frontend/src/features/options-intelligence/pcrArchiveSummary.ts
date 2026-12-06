/** Descriptive counts of validated, loaded archive records. Not a backtest. */
export const horizons=['Scalp','Intraday','BTST','Expiry','Dual'] as const;
export type Horizon=typeof horizons[number];
export type Outcome='wait'|'decision_only'|'missed_entry'|'incomplete'|'completed';
export type ArchiveObservation={id:string;horizon:Horizon;outcome:Outcome;sampledNet:number|null};
export type OutcomeSummary={
 horizon:Horizon;loaded:number;wait:number;candidates:number;decisionOnly:number;missed:number;
 incomplete:number;completed:number;positive:number;negative:number;flat:number;
};
export function summarizeArchive(rows:readonly ArchiveObservation[]):OutcomeSummary[]{
 const result:OutcomeSummary[]=horizons.map(horizon=>({horizon,loaded:0,wait:0,candidates:0,
  decisionOnly:0,missed:0,incomplete:0,completed:0,positive:0,negative:0,flat:0}));
 if(rows.length>4096||new Set(rows.map(r=>r.id)).size!==rows.length)throw Error('Invalid loaded archive coverage');
 for(const row of rows){
  const s=result.find(x=>x.horizon===row.horizon);
  if(!s)throw Error('Unknown research horizon');
  s.loaded++;
  if(row.outcome==='wait'){s.wait++;continue;}
  s.candidates++;
  switch(row.outcome){
   case 'decision_only':s.decisionOnly++;break;
   case 'missed_entry':s.missed++;break;
   case 'incomplete':s.incomplete++;break;
   case 'completed':
    if(typeof row.sampledNet!=='number'||!Number.isFinite(row.sampledNet))throw Error('Completed sample requires finite sampled outcome');
    s.completed++;
    if(row.sampledNet>0)s.positive++;
    else if(row.sampledNet<0)s.negative++;
    else s.flat++;
    break;
   default:throw Error('Unknown archive outcome');
  }
 }
 return result;
}
