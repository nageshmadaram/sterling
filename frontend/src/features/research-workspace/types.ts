export type Strike={call_symbol?:string|null;put_symbol?:string|null;call_units?:number|null;put_units?:number|null;call_token?:number|null;put_token?:number|null;call_price?:number|null;put_price?:number|null;call_volume?:number|null;put_volume?:number|null;call_asof_ms?:number|null;put_asof_ms?:number|null;strike:number;call_oi:number;put_oi:number;call_iv:number|null;put_iv:number|null};
export type Expiry={expiry:string;rows:Strike[];call_oi:number;put_oi:number;pcr:number|null};
export type CurveContract={contract:string;expiry:string;price:number;oi:number;asof_ms:number;calendar_days:number;basis:number|null;basis_pct:number|null;annualized_basis_pct:number|null};
export type Spread={near:string;far:string;near_expiry:string;far_expiry:string;roll_spread:number;roll_pct:number};
export type Candle={asof_ms:number;open:number;high:number;low:number;close:number;volume:number;oi:number};
type Base={provider?:string;id:string;underlying:string;exchange:'NFO'|'BFO';source:string;asof_ms:number;coverage:string};
export type Snapshot=Base&(
  {kind:'chain';spot:number;expiries:Expiry[]}|{kind:'curve';spot:{price:number;asof_ms:number}|null;contracts:CurveContract[];spreads:Spread[]}|{kind:'historical_oi';contract:string;contract_kind?:'future'|'option';contract_expiry?:string;contract_right?:'XX'|'CE'|'PE';contract_strike?:number|null;interval:string;from_date:string;to_date:string;iv:null;candles:Candle[]}
);
export type Workspace={account_id:string;underlying:string;snapshots:Snapshot[];snapshot_count:number;returned_limit:number;coverage:string;cursor?:string;next_cursor?:string|null};
// Identity is checked on cache admission as well as network responses.
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const count=(v:unknown)=>finite(v)&&Number.isSafeInteger(v)&&v>=0;
const nullable=(v:unknown)=>v===null||finite(v);
const iv=(v:unknown)=>v===null||(finite(v)&&v>0&&v<=500);
const optional=(v:unknown,check:(n:unknown)=>boolean)=>v===undefined||v===null||check(v);
const strike=(r:Strike)=>r&&finite(r.strike)&&r.strike>0&&count(r.call_oi)&&count(r.put_oi)&&iv(r.call_iv)&&iv(r.put_iv)&&(['call','put'] as const).every(side=>optional(r[`${side}_price`],v=>finite(v)&&v>0)&&optional(r[`${side}_volume`],count)&&optional(r[`${side}_asof_ms`],v=>count(v)&&Number(v)>0)&&optional(r[`${side}_units`],v=>count(v)&&Number(v)>0)&&optional(r[`${side}_symbol`],v=>typeof v==='string'&&/^[A-Z0-9&._-]{1,100}$/.test(v)));
export function validWorkspace(value:unknown,account:string,underlying:string,cursor='',provider?:string):value is Workspace{
  if(!value||typeof value!=='object')return false;
  const v=value as Workspace;
  if(v.account_id!==account||v.underlying!==underlying||(v.cursor??'')!==cursor||!count(v.snapshot_count)||v.returned_limit!==200||!Array.isArray(v.snapshots)||v.snapshots.length>200)return false;
  return v.snapshots.every(s=>{
    if(!s||typeof s!=='object'||(provider&&s.provider!==provider)||s.underlying!==underlying||!['NFO','BFO'].includes(s.exchange)||!count(s.asof_ms)||s.asof_ms===0||typeof s.id!=='string'||!s.id||s.id.length>64)return false;
    if(s.kind==='chain')return s.source==='authenticated_broker_research_chain'&&finite(s.spot)&&s.spot>0&&Array.isArray(s.expiries)&&s.expiries.length>0&&s.expiries.length<=12&&s.expiries.every(e=>e&&typeof e.expiry==='string'&&count(e.call_oi)&&count(e.put_oi)&&nullable(e.pcr)&&Array.isArray(e.rows)&&e.rows.length>0&&e.rows.length<=1000&&e.rows.every(strike));
    if(s.kind==='curve')return s.source==='authenticated_broker_master_and_quotes'&&Array.isArray(s.contracts)&&s.contracts.length>0&&s.contracts.length<=12&&Array.isArray(s.spreads)&&s.contracts.every(r=>r&&typeof r.contract==='string'&&typeof r.expiry==='string'&&finite(r.price)&&r.price>0&&count(r.oi)&&count(r.asof_ms)&&nullable(r.basis)&&nullable(r.basis_pct)&&nullable(r.annualized_basis_pct))&&s.spreads.every(r=>r&&typeof r.near==='string'&&typeof r.far==='string'&&finite(r.roll_spread)&&finite(r.roll_pct));
    return s.kind==='historical_oi'&&s.source==='authenticated_broker_historical_oi'&&typeof s.contract==='string'&&Array.isArray(s.candles)&&s.candles.length>0&&s.candles.length<=5000&&s.candles.every(c=>c&&count(c.asof_ms)&&finite(c.close)&&c.close>0&&count(c.oi)&&count(c.volume));
  });
}

const researchNumberFormat = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 4});
export const numberLabel=(value:number|null|undefined)=>typeof value==='number'&&Number.isFinite(value)?researchNumberFormat.format(value):'Unavailable';
const researchTimeFormat = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', year: 'numeric', month: 'numeric', day: 'numeric',
  hour: 'numeric', minute: 'numeric', second: 'numeric',
});
export function timeLabel(ms: number): string {
  const date = new Date(ms);
  return (Number.isNaN(date.getTime()) ? date.toString() : researchTimeFormat.format(date)) + ' IST';
}

export type HistoricalSnapshot=Extract<Snapshot,{kind:'historical_oi'}>;
