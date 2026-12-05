import {describe,it,expect} from 'vitest';
import {quoteLot,quotePair,readBook} from './pcrQuoteEconomics';
import type {PcrSourceSnapshot,PcrInputLeg} from './pcrDataContract';
const leg=(symbol:string):PcrInputLeg=>({symbol,lot_size:50,tick_size:.05,quote_timestamp_ms:1000,bid:9,ask:10,
 depth:{buy:[{price:9,quantity:50,orders:1}],sell:[{price:10,quantity:20,orders:1},{price:11,quantity:30,orders:2}]}});
const snap:PcrSourceSnapshot={provider:'kite',account:'A',venue:'NFO',underlying:'NIFTY',expiry:'2026-12-08',sourceTime:1000,spot:100,
 transport:'rest-snapshot',ivOrigin:'unknown',rows:[{strike:100,call:leg('C'),put:leg('P')}]};
describe('PCR displayed-book economics',()=>{
 it('walks quantity across depth rather than assuming best ask fills a lot',()=>{
  const q=quoteLot(leg('C'),1500)!;
  expect(q.entry).toBeCloseTo(10.6);expect(q.exit).toBe(9);expect(q.spreadCost).toBeCloseTo(80);
  const pair=quotePair(snap,100,1500)!;
  expect(pair.entry).toBeCloseTo(21.2);expect(pair.debit).toBeCloseTo(1060);expect(pair.spreadCost).toBeCloseTo(160);
 });
 it('rejects insufficient size, stale/future quotes, mismatched lots and timestamps',()=>{
  expect(quoteLot({...leg('C'),lot_size:51},1500)).toBeNull();
  expect(quoteLot(leg('C'),31001)).toBeNull();
  expect(quoteLot(leg('C'),999)).toBeNull();
  expect(quotePair({...snap,rows:[{strike:100,call:leg('C'),put:{...leg('P'),lot_size:20}}]},100,1500)).toBeNull();
  expect(quotePair({...snap,rows:[{strike:100,call:leg('C'),put:{...leg('P'),quote_timestamp_ms:3001}}]},100,4000)).toBeNull();
 });
 it('rejects crossed, inconsistent, malformed or duplicate books and contracts',()=>{
  expect(readBook({...leg('C'),bid:8})).toBeNull();
  expect(readBook({...leg('C'),depth:{buy:[{price:12,quantity:50,orders:1}],sell:[{price:10,quantity:50,orders:1}]}})).toBeNull();
  expect(quotePair({...snap,rows:[snap.rows[0],snap.rows[0]]},100,1500)).toBeNull();
 });
});
