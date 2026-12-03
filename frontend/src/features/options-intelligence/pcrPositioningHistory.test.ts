import {describe,it,expect} from 'vitest';
import {appendObservation,emptyHistory,summarizeHistory,premiumOiState} from './pcrPositioningHistory';
import {observePcr} from './pcrResearchModel';
import type {PcrSourceSnapshot} from './pcrDataContract';
const t=Date.parse('2026-12-03T10:00:00+05:30');
function frame(at:number,c:number,p:number,v:number){
 const s:PcrSourceSnapshot={provider:'kite',account:'a',venue:'NFO',underlying:'NIFTY',expiry:'2026-12-08',sourceTime:at,spot:100,transport:'rest-snapshot',ivOrigin:'unknown',
 rows:[{strike:100,call:{symbol:'C',oi:c,ltp:4,volume:v,quote_timestamp_ms:at},put:{symbol:'P',oi:p,ltp:3,volume:v*2,quote_timestamp_ms:at}}]};
 return observePcr(s)!;
}
describe('PCR observation history',()=>{
 it('computes time-normalized PCR changes and interval volume',()=>{
  let h=appendObservation(emptyHistory(),frame(t,100,100,10),t);
  h=appendObservation(h,frame(t+60_000,100,150,20),t+60_000);
  h=appendObservation(h,frame(t+120_000,100,250,30),t+120_000);
  const s=summarizeHistory(h)!;expect(s.velocity).toBe(1);expect(s.acceleration).toBe(.5);expect(s.intervalVolumePcr).toBe(2);
 });
 it('does not join provider changes, missing times, stale quotes or volume resets',()=>{
  const h=appendObservation(emptyHistory(),frame(t,100,100,10),t);
  expect(appendObservation(h,{...frame(t+60_000,100,150,20),provider:'dhan'},t+60_000).frames).toHaveLength(1);
  expect(appendObservation(h,frame(t+60_000,100,150,5),t+60_000).frames).toHaveLength(0);
  const bad=frame(t+60_000,100,150,20);bad.rows[0].call.quoteTime=null;
  expect(appendObservation(h,bad,t+60_000).frames).toHaveLength(0);
  expect(appendObservation(h,frame(t,100,100,10),t+181_000).frames).toHaveLength(0);
 });
 it('resets on gaps and ignores duplicate source times',()=>{
  const h=appendObservation(emptyHistory(),frame(t,100,100,10),t);
  expect(appendObservation(h,frame(t,100,100,10),t)).toBe(h);
  expect(appendObservation(h,frame(t+181_000,100,150,20),t+181_000).frames).toHaveLength(1);
 });
 it('reports observations without assigning participant identity',()=>{
  expect(premiumOiState({premium:3,oi:5},{premium:4,oi:4})).toBe('Premium up / OI down');
  expect(premiumOiState({premium:null,oi:5},{premium:4,oi:4})).toBe('Unknown');
 });
});

it('requires advancing aligned spot timestamps for price return',()=>{
 const a={...frame(t,100,100,10),spot:100,spotTime:t};
 const b={...frame(t+60_000,100,150,20),spot:101,spotTime:t+60_000};
 const h=appendObservation(emptyHistory(),a,t);
 expect(summarizeHistory(appendObservation(h,b,t+60_000))?.spotReturn).toBeCloseTo(1);
 expect(summarizeHistory(appendObservation(h,{...b,spotTime:null},t+60_000))?.spotReturn).toBeNull();
 expect(summarizeHistory(appendObservation(h,{...b,spotTime:t+61_000},t+60_000))?.spotReturn).toBeNull();
});
