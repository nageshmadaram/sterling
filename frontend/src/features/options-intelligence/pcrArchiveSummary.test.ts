import {expect,it} from 'vitest';
import {summarizeArchive,type ArchiveObservation} from './pcrArchiveSummary';
const row=(id:string,outcome:ArchiveObservation['outcome'],sampledNet:number|null=null):ArchiveObservation=>
 ({id,horizon:'Scalp',outcome,sampledNet});
it('retains WAIT and unresolved candidates in the denominator',()=>{
 const s=summarizeArchive([row('a','wait'),row('b','decision_only'),row('c','missed_entry'),
  row('d','incomplete'),row('e','completed',5),row('f','completed',-2),row('g','completed',0)])[0];
 expect(s).toEqual({horizon:'Scalp',loaded:7,wait:1,candidates:6,decisionOnly:1,missed:1,incomplete:1,
  completed:3,positive:1,negative:1,flat:1});
 expect(s.candidates).toBe(s.decisionOnly+s.missed+s.incomplete+s.completed);
});
it('keeps horizons separate and shows empty coverage',()=>{
 const s=summarizeArchive([row('a','wait'),{...row('b','completed',4),horizon:'Dual'}]);
 expect(s).toHaveLength(5);expect(s[0].wait).toBe(1);expect(s[4].positive).toBe(1);
 expect(s[1].loaded).toBe(0);
});
it('rejects duplicate records, excessive coverage and unknown completed outcomes',()=>{
 expect(()=>summarizeArchive([row('a','wait'),row('a','wait')])).toThrow();
 expect(()=>summarizeArchive(Array.from({length:4097},(_,i)=>row(String(i),'wait')))).toThrow();
 expect(()=>summarizeArchive([row('a','completed',null)])).toThrow();
 expect(()=>summarizeArchive([row('a','completed',Infinity)])).toThrow();
});

it('summarizes the expanded archive without losing WAIT coverage',()=>{
 expect(summarizeArchive(Array.from({length:4096},(_,i)=>row(String(i),'wait')))[0].wait).toBe(4096);
});
