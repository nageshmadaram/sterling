import {
  INR_SCALE,formatExpiryScenarioPrice,parseManualInrAmount,toScaledInr,
  validExpiryScenarioPrice,
} from './expiryPayoff';

export type PercentageStressResult=
  |{ok:true;prices:number[];pricesText:string}
  |{ok:false;error:string};

/** Sterling-original, deterministic S = reference × (1 + change / 100).
 * Both inputs are explicit manual assumptions. No prices/shocks, probabilities,
 * model valuations, broker observations, tick sizes or rounding are inferred.
 * Four decimal places in percent are one millionth of the reference price.
 */
export function buildPercentageStress(referenceRaw:string,changesRaw:string):PercentageStressResult{
  const reference=parseManualInrAmount(referenceRaw);
  if(reference===null||!validExpiryScenarioPrice(reference)||reference===0)
    return{ok:false,error:'Enter a positive reference price up to ₹100,000,000, exactly representable with at most eight decimal places.'};
  if(typeof changesRaw!=='string'||changesRaw.length>1024||!changesRaw.trim())
    return{ok:false,error:'Enter between 1 and 24 explicit percentage changes.'};
  const tokens=changesRaw.split(',');
  if(tokens.length>24)return{ok:false,error:'Enter no more than 24 percentage changes.'};
  const prices:number[]=[];
  const seen=new Set<bigint>();
  const referenceScaled=toScaledInr(reference)!;
  const divisor=1_000_000n;
  for(const token of tokens){
    const text=token.trim();
    if(text.length>32||!/^[-+]?\d+(?:\.\d{1,4})?$/.test(text))
      return{ok:false,error:'Use numeric percentage changes with at most four decimal places, separated by commas.'};
    const [whole,fraction='']=text.replace(/^[-+]/,'').split('.');
    const magnitude=BigInt(whole)*10_000n+BigInt(fraction.padEnd(4,'0'));
    const change=text.startsWith('-')?-magnitude:magnitude;
    if(change< -1_000_000n||change>10_000_000n)
      return{ok:false,error:'Every percentage change must be between −100% and +1000%.'};
    if(seen.has(change))return{ok:false,error:'Percentage changes must be distinct.'};
    seen.add(change);
    const numerator=referenceScaled*(divisor+change);
    if(numerator%divisor!==0n)
      return{ok:false,error:'A generated price needs more than eight decimal places. Change the reference price or percentage changes; no rounding is applied.'};
    const scaled=numerator/divisor;
    if(scaled>100_000_000n*INR_SCALE)
      return{ok:false,error:'A generated price exceeds ₹100,000,000. Change the reference price or percentage changes.'};
    // Convert the decimal spelling once; converting the scaled integer to a
    // Number first could lose a unit above Number.MAX_SAFE_INTEGER.
    const price=Number((scaled/INR_SCALE).toString()+'.'+
      (scaled%INR_SCALE).toString().padStart(8,'0'));
    if(!validExpiryScenarioPrice(price)||toScaledInr(price)!==scaled)
      return{ok:false,error:'A generated price cannot be represented exactly within the research calculation limits.'};
    prices.push(price);
  }
  return{ok:true,prices,pricesText:prices.map(price=>formatExpiryScenarioPrice(price)!).join(',')};
}
