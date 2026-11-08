import {isFreshFutureQuote,parseFutureQuote} from './futuresFlow';
import type {FutureUnderlying} from './model';

/**
 * Original Sterling market-wide futures snapshot model. This is a read-only
 * report of observed broker quotes, not traded order flow or inferred intent.
 */
export type MarketQuote = {
  key:string;underlying:string;exchange:string;contract:string;
  asOf:number;price:number;previousClose:number;movePct:number;oi:number;
};
export type MarketBreadth = {
  observed:number;up:number;down:number;flat:number;
  medianPct:number|null;leader:MarketQuote|null;laggard:MarketQuote|null;
};

/** Refuse an absent or bad close rather than using LTP as its own baseline. */
export function parseMarketQuote(
  future:FutureUnderlying, raw:unknown, now=Date.now(),
):MarketQuote|null {
  const key=future.exchange+':'+future.contract;
  if(!raw||typeof raw!=='object')return null;
  const payload=raw as Record<string,unknown>;
  const observation=parseFutureQuote(key,payload);
  if(!observation||!isFreshFutureQuote(observation,now))return null;
  const ohlc=payload.ohlc;
  if(!ohlc||typeof ohlc!=='object')return null;
  const previousClose=(ohlc as Record<string,unknown>).close;
  if(typeof previousClose!=='number'||!Number.isFinite(previousClose)||previousClose<=0)return null;
  const movePct=100*(observation.price-previousClose)/previousClose;
  if(!Number.isFinite(movePct))return null;
  return {key,underlying:future.underlying,exchange:future.exchange,
    contract:future.contract,asOf:observation.asOf,price:observation.price,
    previousClose,movePct,oi:observation.oi};
}
/**
 * Every numerator and median uses only verified current quotes.
 * It never claims a complete-market rank when a symbol is unobserved.
 */
export function marketBreadth(rows:readonly MarketQuote[],now=Date.now()):MarketBreadth {
  const fresh=rows.filter(row=>isFreshFutureQuote(
    {contract:row.key,price:row.price,oi:row.oi,asOf:row.asOf},now)
    && Number.isFinite(row.movePct));
  const sorted=[...fresh].sort((a,b)=>a.movePct-b.movePct||a.key.localeCompare(b.key));
  const n=sorted.length;
  const medianPct=n===0?null:n%2?sorted[(n-1)/2].movePct:
    (sorted[n/2-1].movePct+sorted[n/2].movePct)/2;
  return {
    observed:n,
    up:fresh.filter(row=>row.movePct>0).length,
    down:fresh.filter(row=>row.movePct<0).length,
    flat:fresh.filter(row=>row.movePct===0).length,
    medianPct,
    leader:n?sorted[n-1]:null,laggard:n?sorted[0]:null,
  };
}

/**
 * An attempted futures contract is retryable if no fresh quote remains.
 * Retrying only affected contracts avoids discarding valid earlier observations.
 */
export function retryableFutureKeys(
  futures:readonly FutureUnderlying[],
  attempted:readonly string[],
  quotes:Readonly<Record<string,MarketQuote>>,
  now=Date.now(),
):string[] {
  const attemptedSet=new Set(attempted);
  return futures.map(row=>row.exchange+':'+row.contract).filter(key=>{
    if(!attemptedSet.has(key))return false;
    const quote=quotes[key];
    return !quote||!isFreshFutureQuote({
      contract:key,price:quote.price,oi:quote.oi,asOf:quote.asOf,
    },now);
  });
}


/** Split only the *observed* quote sample by exchange, never infer a sector. */
export function observedExchangeBreadth(
  quotes:readonly MarketQuote[],now=Date.now(),
):Array<{exchange:'NFO'|'BFO';breadth:MarketBreadth}> {
  return (['NFO','BFO'] as const).map(exchange=>({
    exchange,breadth:marketBreadth(quotes.filter(row=>row.exchange===exchange),now),
  })).filter(group=>group.breadth.observed>0);
}
