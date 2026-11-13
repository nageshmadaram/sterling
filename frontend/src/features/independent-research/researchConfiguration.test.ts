import {expect,it} from 'vitest';
import {exportResearchConfiguration,parseResearchConfiguration,type ResearchConfiguration} from './researchConfiguration';
const sample:ResearchConfiguration={schema:'sterling-expiry-research',version:1,provenance:'manual-unverified',
  underlying:'NIFTY',expiry:'2026-12-31',legs:[{id:'leg-1',right:'call',side:'long',strike:100,
    premiumPerUnit:0.00000001,contracts:1,unitsPerContract:1,entryFeeInr:0}],scenarioPrices:[0,100,110]};
it('round trips all explicit assumptions including sub-paise premium and zero-price scenarios',()=>{
  const text=exportResearchConfiguration(sample)!;
  expect(text).toBeTruthy();
  expect(parseResearchConfiguration(text)).toEqual({ok:true,value:sample});
});
it('refuses unsupported source claims, extra fields, credentials and prototype payloads',()=>{
  for(const change of [{provenance:'broker-verified'},{version:2},{schema:'other'},{access_token:'forbidden'},
    {legs:[{...sample.legs[0],delta:0.5}]}]){
    expect(parseResearchConfiguration(JSON.stringify({...sample,...change})).ok).toBe(false);
  }
  expect(parseResearchConfiguration(JSON.stringify(sample).replace('"version":1','"version":1,"__proto__":{"polluted":true}')).ok).toBe(false);
  expect(({} as Record<string,unknown>).polluted).toBeUndefined();
});
it('rejects malformed and oversized input without throwing',()=>{
  for(const text of ['{','null','[]','a'.repeat(65_537)])expect(parseResearchConfiguration(text).ok).toBe(false);
});
it('admits only valid identity, calendar dates, numerical models and bounded scenario lists',()=>{
  for(const change of [{underlying:'   '},{expiry:'2026-02-30'},{expiry:'invalid'},
    {legs:[]},{legs:[{...sample.legs[0],contracts:0}]},{legs:[{...sample.legs[0],strike:'100'}]},
    {scenarioPrices:[1e-9]},{scenarioPrices:Array(25).fill(1)}, {scenarioPrices:['1']}]){
    expect(parseResearchConfiguration(JSON.stringify({...sample,...change})).ok).toBe(false);
  }
});
it('detaches admitted inputs from later editing',()=>{
  const first=parseResearchConfiguration(exportResearchConfiguration(sample)!);
  if(!first.ok)throw new Error(first.error);
  first.value.legs[0].strike=999;
  expect(sample.legs[0].strike).toBe(100);
});
