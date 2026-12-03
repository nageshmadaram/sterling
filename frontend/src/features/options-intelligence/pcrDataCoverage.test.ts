import {describe,it,expect} from 'vitest';
import {pcrCoverage} from './pcrDataCoverage';
import type {PcrSourceSnapshot} from './pcrDataContract';
const snapshot:PcrSourceSnapshot={provider:'kite',account:'a',venue:'NFO',underlying:'NIFTY',expiry:'2026-12-08',sourceTime:1000,spot:100,transport:'rest-snapshot',ivOrigin:'calculated',
  rows:[{strike:100,call:{symbol:'C',oi:10,ltp:4,volume:0,iv:0,bid:3,ask:4,quote_timestamp_ms:1000},put:{symbol:'P',oi:20,ltp:5,volume:5,iv:0,bid:6,ask:5,quote_timestamp_ms:1000}}]};
const status=(s:PcrSourceSnapshot|undefined,name:string)=>pcrCoverage(s).find(r=>r.field===name)?.status;
describe('PCR data coverage',()=>{
 it('reports missing observations without pretending capability is actual data',()=>{
  expect(status(undefined,'Underlying price')).toBe('Not checked');expect(status(undefined,'Option LTP')).toBe('Not checked');
 });
 it('counts zero volume but rejects zero IV and crossed quotes',()=>{
  expect(status(snapshot,'Session volume')).toBe('Received');
  expect(status(snapshot,'Implied volatility (IV)')).toBe('Missing');
  expect(status(snapshot,'Best bid / ask')).toBe('Partial');
  expect(status(snapshot,'Total OI PCR')).toBe('Calculated');
  expect(status(snapshot,'Volume PCR')).toBe('Missing');
 });
 it('does not claim a live subscription or validated signals from REST data',()=>{
  expect(status(snapshot,'Live stream / subscription entitlement')).toBe('Not checked');
  expect(status(snapshot,'Net expectancy / target probability')).toBe('Not implemented');
 });
 it('counts absent legs as gaps',()=>{
  const partial={...snapshot,rows:[{...snapshot.rows[0],put:null}]};
  expect(status(partial,'Open interest (OI)')).toBe('Partial');
  expect(status(partial,'Total OI PCR')).toBe('Missing');
 });
});

it('computes volume PCR only on complete identified contracts',()=>{
 const s={...snapshot,rows:[{...snapshot.rows[0],call:{...snapshot.rows[0].call,volume:10}}]};
 expect(pcrCoverage(s).find(r=>r.field==='Volume PCR')?.detail).toContain('0.500');
});
it('does not crash on malformed rows',()=>{
 const s={...snapshot,rows:[null]} as unknown as PcrSourceSnapshot;
 expect(status(s,'Total OI PCR')).toBe('Missing');
 expect(status(s,'Option LTP')).toBe('Missing');
});

it('requires actual depth quantities, master metadata and valid book ordering',()=>{
 const c={...snapshot.rows[0].call,lot_size:50,tick_size:.05,bid:3,ask:4,
  depth:{buy:[{price:3,quantity:50,orders:1}],sell:[{price:4,quantity:20,orders:1}]}};
 const s={...snapshot,rows:[{...snapshot.rows[0],call:c}]};
 expect(status(s,'Market depth (up to five levels)')).toBe('Partial');
 expect(status(s,'Lot size / tick size')).toBe('Partial');
 const bad={...s,rows:[{...s.rows[0],call:{...c,depth:{...c.depth,buy:[{price:3,quantity:0,orders:1}]}}}]};
 expect(status(bad,'Market depth (up to five levels)')).toBe('Missing');
});
