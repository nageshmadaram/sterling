import type {PcrInputLeg,PcrSourceSnapshot} from './pcrDataContract';

type Level={price:number;quantity:number;orders:number};
type Book={buy:Level[];sell:Level[]};
const positive=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>0;
const quantity=(x:unknown):x is number=>positive(x)&&Number.isSafeInteger(x);

// Conservative research-display limits, not calibrated trading parameters.
export const PCR_QUOTE_MAX_AGE_MS=30_000;
export const PCR_PAIR_MAX_SKEW_MS=2_000;

export function readBook(leg:PcrInputLeg):Book|null {
  if(!leg||!leg.depth||typeof leg.depth!=='object'||Array.isArray(leg.depth))return null;
  const raw=leg.depth as Record<string,unknown>;
  const result:Book={buy:[],sell:[]};
  for(const side of ['buy','sell'] as const){
    const levels=raw[side];
    if(!Array.isArray(levels)||!levels.length||levels.length>5)return null;
    for(const level of levels){
      if(!level||!positive(level.price)||!quantity(level.quantity)||!quantity(level.orders))return null;
      const prior=result[side][result[side].length-1];
      if(prior&&(side==='buy'?level.price>=prior.price:level.price<=prior.price))return null;
      result[side].push({price:level.price,quantity:level.quantity,orders:level.orders});
    }
  }
  return result.buy[0].price<=result.sell[0].price&&result.buy[0].price===leg.bid&&
    result.sell[0].price===leg.ask?result:null;
}

function sweep(levels:Level[],size:number):number|null {
  let remaining=size,total=0;
  for(const level of levels){
    const take=Math.min(remaining,level.quantity);
    total+=take*level.price;remaining-=take;
    if(remaining===0)return Number.isFinite(total)?total/size:null;
  }
  return null;
}

export function quoteLot(leg:PcrInputLeg|null|undefined,now:number){
  if(!leg||typeof leg.symbol!=='string'||!leg.symbol.trim()||
    !quantity(leg.lot_size)||!positive(leg.tick_size)||!quantity(leg.quote_timestamp_ms)||
    !quantity(now)||now<leg.quote_timestamp_ms||now-leg.quote_timestamp_ms>PCR_QUOTE_MAX_AGE_MS)return null;
  const book=readBook(leg);
  if(!book)return null;
  const entry=sweep(book.sell,leg.lot_size),exit=sweep(book.buy,leg.lot_size);
  if(entry===null||exit===null||entry<exit)return null;
  return {quantity:leg.lot_size,quoteTime:leg.quote_timestamp_ms,entry,exit,spreadCost:(entry-exit)*leg.lot_size};
}

/** Same-strike, same-expiry pair from a single already admitted provider snapshot.
 * No orders, no estimated fill probability and no assumption of atomic fills.
 */
export function quotePair(snapshot:PcrSourceSnapshot|undefined,strike:number,now:number){
  if(!snapshot||!positive(strike)||!Array.isArray(snapshot.rows))return null;
  const matches=snapshot.rows.filter(row=>row&&row.strike===strike);
  if(matches.length!==1)return null;
  const row=matches[0];
  if(!row.call||!row.put||row.call.symbol===row.put.symbol)return null;
  const call=quoteLot(row.call,now),put=quoteLot(row.put,now);
  if(!call||!put||call.quantity!==put.quantity||
    Math.abs(call.quoteTime-put.quoteTime)>PCR_PAIR_MAX_SKEW_MS)return null;
  const entry=call.entry+put.entry,exit=call.exit+put.exit;
  const debit=entry*call.quantity,spreadCost=(entry-exit)*call.quantity;
  if(![entry,exit,debit,spreadCost].every(Number.isFinite))return null;
  return {call,put,entry,exit,debit,spreadCost,quantity:call.quantity};
}
