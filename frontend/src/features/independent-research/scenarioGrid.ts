import {analyzeExpiryPayoff,expiryPayoffAt,parseManualInrAmount,validExpiryScenarioPrice,type PayoffLeg} from './expiryPayoff';

export type ScenarioItem={
  expiryPrice:number;
  portfolioPnlInr:number;
  legPnlInr:number[];
};
export type ScenarioGridResult=
  |{ok:true;rows:ScenarioItem[]}
  |{ok:false;error:string};

/** Scenario prices are always explicit user inputs, not distributions,
 * forecasts or inferred markets. An explicit manual stress builder may supply
 * derived prices only after the user chooses to use them.
 */
export function evaluateExpiryScenarioGrid(
  legs:readonly PayoffLeg[],prices:readonly number[],
):ScenarioGridResult{
  if(!analyzeExpiryPayoff(legs).ok)
    return{ok:false,error:'A valid, explicit option-leg configuration is required.'};
  if(!Array.isArray(prices)||prices.length===0||prices.length>24)
    return{ok:false,error:'Enter between 1 and 24 explicit expiry prices.'};
  const seen=new Set<number>();
  const rows:ScenarioItem[]=[];
  for(const price of prices){
    if(!validExpiryScenarioPrice(price))
      return{ok:false,error:'Every scenario price must be finite, nonnegative, within the research range, and have at most eight decimal places.'};
    if(seen.has(price))
      return{ok:false,error:'Scenario expiry prices must be distinct.'};
    seen.add(price);
    const component=legs.map(leg=>expiryPayoffAt([leg],price));
    const combined=expiryPayoffAt(legs,price);
    if(combined===null||component.some(item=>item===null))
      return{ok:false,error:'This scenario exceeds safe payoff arithmetic limits.'};
    rows.push({expiryPrice:price,portfolioPnlInr:combined,legPnlInr:component as number[]});
  }
  return{ok:true,rows};
}
/** Parse manual comma-separated currency prices. No implicit defaults. */
export function parseScenarioPrices(raw:string):number[]|null{
  if(typeof raw!=='string'||!raw.trim())return null;
  const tokens=raw.split(',');
  if(tokens.length===0||tokens.length>24)return null;
  const result:number[]=[];
  for(const token of tokens){
    const trimmed=token.trim();
    if(!/^(?:\d+)(?:\.\d+)?$/.test(trimmed))return null;
    const price=parseManualInrAmount(trimmed);
    if(price===null||!validExpiryScenarioPrice(price))return null;
    result.push(price);
  }
  return result;
}
