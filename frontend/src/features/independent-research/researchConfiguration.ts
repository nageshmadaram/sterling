import {analyzeExpiryPayoff,parseManualInrAmount,validExpiryScenarioPrice,type PayoffLeg} from './expiryPayoff';

/** Portable user-owned assumptions. No browser persistence, account credentials,
 * broker observations, model outputs or executable fields are accepted. */
export type ResearchConfiguration={
  schema:'sterling-expiry-research';version:1;provenance:'manual-unverified';
  underlying:string;expiry:string;legs:PayoffLeg[];scenarioPrices:number[];
};
type Admission={ok:true;value:ResearchConfiguration}|{ok:false;error:string};
const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const exactKeys=(v:Record<string,unknown>,keys:string[])=>
  Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function parseResearchConfiguration(text:string):Admission {
  if(text.length>65_536)return{ok:false,error:'Configuration exceeds the 64 KiB character limit.'};
  let raw:unknown;
  try{raw=JSON.parse(text);}catch{return{ok:false,error:'Configuration must be valid JSON.'};}
  // JSON.parse has already checked syntax. Scan whole string literals OR
  // numeric literals so digits inside escaped identifiers are never inspected.
  // All numeric fields in this schema are integers or eight-decimal amounts.
  // Inspect their source spelling before accepting JSON.parse's rounded number.
  const literals=text.match(/"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g)??[];
  if(literals.some(token=>!token.startsWith('"')&&parseManualInrAmount(token)===null))
    return{ok:false,error:'Configuration numbers must preserve their exact entered value within eight decimal places.'};
  if(!record(raw)||!exactKeys(raw,['schema','version','provenance','underlying','expiry','legs','scenarioPrices'])||
    raw.schema!=='sterling-expiry-research'||raw.version!==1||raw.provenance!=='manual-unverified')
    return{ok:false,error:'Unsupported configuration schema or provenance. Only manual assumptions are accepted.'};
  if(typeof raw.underlying!=='string'||!/^(?=.*[A-Z0-9])[A-Z0-9 .&_/-]{1,50}$/.test(raw.underlying)||
    typeof raw.expiry!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(raw.expiry)||
    !Number.isFinite(Date.parse(raw.expiry+'T00:00:00Z'))||
    new Date(raw.expiry+'T00:00:00Z').toISOString().slice(0,10)!==raw.expiry)
    return{ok:false,error:'A valid common underlying and calendar expiry are required.'};
  if(!Array.isArray(raw.legs)||raw.legs.length<1||raw.legs.length>16||raw.legs.some(leg=>
    !record(leg)||!exactKeys(leg,['id','right','side','strike','premiumPerUnit','contracts','unitsPerContract','entryFeeInr'])||
    typeof leg.id!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(leg.id)))
    return{ok:false,error:'Enter 1 to 16 explicit option legs with supported fields and identifiers.'};
  const legs=raw.legs as PayoffLeg[];
  const analysis=analyzeExpiryPayoff(legs);
  if(!analysis.ok)return{ok:false,error:analysis.errors.join(' ')};
  if(!Array.isArray(raw.scenarioPrices)||raw.scenarioPrices.length>24||
    raw.scenarioPrices.some(price=>!validExpiryScenarioPrice(price))||
    new Set(raw.scenarioPrices).size!==raw.scenarioPrices.length)
    return{ok:false,error:'Enter at most 24 distinct valid manual expiry prices.'};
  return {ok:true,value:{schema:'sterling-expiry-research',version:1,provenance:'manual-unverified',
    underlying:raw.underlying,expiry:raw.expiry,legs:legs.map(leg=>({...leg})),scenarioPrices:[...raw.scenarioPrices]}};
}
export function exportResearchConfiguration(value:ResearchConfiguration):string|null {
  const text=JSON.stringify(value,null,2);
  return parseResearchConfiguration(text).ok?text:null;
}
