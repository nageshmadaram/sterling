import type {Candle,HistoricalSnapshot} from './types';
const finite=(v:number)=>typeof v==='number'&&Number.isFinite(v);
const count=(v:number)=>finite(v)&&Number.isSafeInteger(v)&&v>=0;
const date=(s:unknown):s is string=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
const day=(stamp:number)=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(stamp));
export function validHistoricalCandles(rows:Candle[]):boolean{
 return Array.isArray(rows)&&rows.length>0&&rows.length<=5000&&rows.every((c,i)=>c&&count(c.asof_ms)&&c.asof_ms>0&&c.asof_ms<=Date.now()&&(!i||rows[i-1].asof_ms<c.asof_ms)&&finite(c.close)&&c.close>0&&count(c.oi)&&count(c.volume));
}
export type CalendarRow={asof_ms:number;nearClose:number;farClose:number;nearOi:number;farOi:number;spread:number;spreadPct:number;deferredOiShare:number|null};
export function compareHistoricalFutures(a:HistoricalSnapshot,b:HistoricalSnapshot){
 if(a.id===b.id||!a.provider||!['upstox','dhan'].includes(a.provider)||a.provider!==b.provider||a.underlying!==b.underlying||a.exchange!==b.exchange||a.source!=='authenticated_broker_historical_oi'||a.source!==b.source||a.interval!==b.interval||!['day','5minute','15minute','60minute'].includes(a.interval)||a.contract===b.contract||a.contract_kind!=='future'||b.contract_kind!=='future'||a.contract_right!=='XX'||b.contract_right!=='XX'||a.contract_strike!==null||b.contract_strike!==null||!date(a.contract_expiry)||!date(b.contract_expiry)||a.contract_expiry===b.contract_expiry||!validHistoricalCandles(a.candles)||!validHistoricalCandles(b.candles))return null;
 const [near,far]=a.contract_expiry<b.contract_expiry?[a,b]:[b,a];
 const byTime=new Map(far.candles.map(c=>[c.asof_ms,c]));const rows:CalendarRow[]=[];
 for(const n of near.candles){const f=byTime.get(n.asof_ms);if(!f||day(n.asof_ms)>near.contract_expiry!||day(n.asof_ms)>far.contract_expiry!)continue;
  const total=n.oi+f.oi;if(!Number.isSafeInteger(total))return null;
  const spread=f.close-n.close,spreadPct=(f.close/n.close-1)*100;if(!finite(spread)||!finite(spreadPct))return null;
  rows.push({asof_ms:n.asof_ms,nearClose:n.close,farClose:f.close,nearOi:n.oi,farOi:f.oi,spread,spreadPct,deferredOiShare:total?f.oi/total*100:null});
 }
 return rows.length?{near,far,rows,unmatchedNear:near.candles.length-rows.length,unmatchedFar:far.candles.length-rows.length}:null;
}
