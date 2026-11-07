import {indiaMarketDate} from './model';

/**
 * Sterling-original futures positioning model. No inference from price-only ticks.
 * A pair is comparable only for the same contract with different broker timestamps.
 */
export type BrokerFutureQuote = {last_price?: unknown;oi?: unknown;timestamp?: unknown;last_trade_time?: unknown};
export type FuturesObservation = {contract: string;price: number;oi: number;asOf: number};
export type FlowState = 'long build-up'|'short build-up'|'short covering'|'long unwinding'|'indeterminate';
export type FlowComparison = {
  state:FlowState; pricePct:number;oiChange:number;oiPct:number|null;
  startedAt:number;endedAt:number;
};
function parseSourceTimestamp(value: unknown): number | null {
  if (typeof value !== 'string') return null;
  // Kite returns exchange-local dates without offset; assign IST explicitly.
  const normalized = /^\d{4}-\d{2}-\d{2} \d\d:\d\d:\d\d$/.test(value)
    ? value.replace(' ','T') + '+05:30' : value;
  // An ISO timestamp without zone is ambiguous across client timezones.
  if (!/^\d{4}-\d{2}-\d{2}T\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(normalized)) return null;
  const timestamp = Date.parse(normalized);
  return Number.isFinite(timestamp) ? timestamp : null;
}
export function parseFutureQuote(contract: string, raw: unknown): FuturesObservation | null {
  if (!raw || typeof raw !== 'object') return null;
  const entry = raw as BrokerFutureQuote;
  if (typeof entry.last_price !== 'number' || typeof entry.oi !== 'number') return null;
  const price = entry.last_price;
  const oi = entry.oi;
  // Last trade time is not the quote/OI observation time. Never substitute it.
  const asOf = parseSourceTimestamp(entry.timestamp);
  if (!contract || !Number.isFinite(price) || price <= 0 || !Number.isSafeInteger(oi) ||
      oi < 0 || asOf === null) return null;
  return {contract,price,oi,asOf};
}
/** A recorded time must belong to the current broker snapshot window. */
export function isFreshFutureQuote(observation: FuturesObservation, now = Date.now(), maxAgeMs = 5 * 60_000): boolean {
  return Number.isFinite(now) && Number.isFinite(maxAgeMs) && maxAgeMs > 0 &&
    observation.asOf <= now + 30_000 && now - observation.asOf <= maxAgeMs;
}
export function compareFutureQuotes(previous: FuturesObservation | undefined, current: FuturesObservation | undefined): FlowComparison | null {
  if (!previous || !current || previous.contract !== current.contract ||
      !Number.isFinite(previous.price) || previous.price <= 0 ||
      !Number.isFinite(current.price) || current.price <= 0 ||
      !Number.isSafeInteger(previous.oi) || previous.oi < 0 ||
      !Number.isSafeInteger(current.oi) || current.oi < 0 ||
      !Number.isFinite(previous.asOf) || !Number.isFinite(current.asOf) ||
      previous.asOf >= current.asOf ||
      current.asOf - previous.asOf > 6.5 * 60 * 60 * 1000 ||
      indiaMarketDate(new Date(previous.asOf)) !== indiaMarketDate(new Date(current.asOf))) return null;
  const pricePct=100*(current.price-previous.price)/previous.price;
  const oiChange=current.oi-previous.oi;
  if (!Number.isFinite(pricePct) || !Number.isSafeInteger(oiChange)) return null;
  let state:FlowState='indeterminate';
  if (pricePct>0 && oiChange>0)state='long build-up';
  else if(pricePct>0 && oiChange<0)state='short covering';
  else if(pricePct<0 && oiChange>0)state='short build-up';
  else if(pricePct<0 && oiChange<0)state='long unwinding';
  return {state,pricePct,oiChange,oiPct:previous.oi>0?100*oiChange/previous.oi:null,startedAt:previous.asOf,endedAt:current.asOf};
}

/** Only present a comparison while the most recent broker observation remains
 * fresh and is exactly the observation used to produce the comparison.
 */
export function isVisibleFlowComparison(
  comparison:FlowComparison|undefined,
  latest:FuturesObservation|undefined,
  now=Date.now(),
):boolean {
  return comparison!==undefined && latest!==undefined &&
    comparison.endedAt===latest.asOf && isFreshFutureQuote(latest,now);
}
