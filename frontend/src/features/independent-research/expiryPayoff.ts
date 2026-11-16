/**
 * Sterling-owned expiry-payoff mathematics. No network, broker, third-party
 * strategy code, order submission, or market-data source.
 *
 * This model is descriptive, not a margin/exercise/assignment, probability,
 * strategy recommendation or live-order calculation.
 */
export type OptionRight='call'|'put';
export type PositionSide='long'|'short';
export type PayoffLeg={
  id:string;
  right:OptionRight;
  side:PositionSide;
  strike:number;
  /** Paid/received premium in INR per underlying unit. */
  premiumPerUnit:number;
  /** Positive integer lots/contracts, NOT signed quantity. */
  contracts:number;
  /** Authoritatively entered positive integer units per contract. */
  unitsPerContract:number;
  /** Total explicit INR entry fees for this leg; no assumed taxes/slippage. */
  entryFeeInr:number;
};
export type PayoffRange={from:number;to:number|null};
export type PayoffResult={
  legs:PayoffLeg[];
  breakEvenPrices:number[];
  flatZeroRanges:PayoffRange[];
  /** Null means +infinity (max) or -infinity (min), respectively. */
  bestPnlInr:number|null;
  worstPnlInr:number|null;
  unlimitedProfit:boolean;
  unlimitedLoss:boolean;
  rightTailSlopeInrPerUnit:number;
  totalEntryFeesInr:number;
  evaluatedStrikes:number[];
  pnlAtZeroInr:number;
};
export type PayoffAnalysis=
  |{ok:true;result:PayoffResult}
  |{ok:false;errors:string[]};

const MAX_LEGS=16;
// Do not classify a real (possibly sub-paise) P&L as a zero-profit
// interval merely because it is inside an arbitrary absolute epsilon.
const zero=(n:number)=>n===0;
function uniqueSorted(values:readonly number[]):number[]{
  return [...new Set(values)].sort((a,b)=>a-b);
}
function validAmount(value:number,min:number,max:number):boolean{
  return typeof value==='number'&&Number.isFinite(value)&&value>=min&&value<=max;
}
/**
 * Exact fixed-point arithmetic for manual INR research inputs. A number
 * entered as 0.1 is parsed as decimal 0.1 (not binary floating-point
 * 0.10000000000000000555...), with precision capped at 8 decimal places.
 *
 * Values requiring >8 fractional digits fail closed instead of being silently
 * rounded to an assumed tick size. No BigInt escapes into JSON/API objects.
 */
export const INR_SCALE=100_000_000n;
const MAX_SAFE_INR_SCALED=BigInt(Number.MAX_SAFE_INTEGER)*INR_SCALE;
function decimalToScaledInr(text:string):bigint|null{
  const parts=text.match(/^(-?)(\d+)(?:\.(\d+))?(?:e([+-]?\d+))?$/i);
  if(!parts)return null;
  const digits=BigInt(parts[2]+(parts[3]??''));
  const exponent=Number(parts[4]??'0');
  const shift=8+exponent-(parts[3]?.length??0);
  if(!Number.isSafeInteger(shift)||Math.abs(shift)>64)return null;
  const sign=parts[1]==='-'?-1n:1n;
  if(shift>=0)return sign*digits*(10n**BigInt(shift));
  const divisor=10n**BigInt(-shift);
  return digits%divisor===0n?sign*(digits/divisor):null;
}
export function toScaledInr(value:number):bigint|null{
  if(typeof value!=='number'||!Number.isFinite(value))return null;
  return decimalToScaledInr(value.toString());
}
/** Reject precision loss BEFORE accepting a manually entered decimal as a number.
 * The payoff model interprets a number's decimal spelling, so that spelling must
 * describe exactly the entered fixed-point amount. No assumed tick rounding.
 */
export function parseManualInrAmount(raw:string):number|null{
  if(typeof raw!=='string'||raw.length>64||!raw.trim())return null;
  const exact=decimalToScaledInr(raw.trim());
  const value=Number(raw);
  return exact!==null&&toScaledInr(value)===exact?value:null;
}
/** Plain decimal text for the existing editable scenario field (no exponent). */
export function formatExpiryScenarioPrice(price:number):string|null{
  if(!validExpiryScenarioPrice(price))return null;
  const scaled=toScaledInr(price)!;
  const fraction=(scaled%INR_SCALE).toString().padStart(8,'0').replace(/0+$/,'');
  return (scaled/INR_SCALE).toString()+(fraction?'.'+fraction:'');
}
function signedMagnitude(value:bigint):bigint{return value<0n?-value:value;}
/** Permitted manually specified underlying expiry price; no rounding. */
export function validExpiryScenarioPrice(price:number):boolean{
  return validAmount(price,0,1e8)&&toScaledInr(price)!==null;
}
function exactPayoffScaled(legs:readonly PayoffLeg[],price:number):bigint|null{
  const spot=toScaledInr(price);
  if(spot===null)return null;
  let total=0n;
  for(const leg of legs){
    const strike=toScaledInr(leg.strike);
    const premium=toScaledInr(leg.premiumPerUnit);
    const fee=toScaledInr(leg.entryFeeInr);
    if(strike===null||premium===null||fee===null)return null;
    const intrinsic=leg.right==='call'
      ?(spot>strike?spot-strike:0n)
      :(strike>spot?strike-spot:0n);
    const quantity=BigInt(leg.contracts)*BigInt(leg.unitsPerContract);
    const direction=leg.side==='long'?1n:-1n;
    total+=direction*(intrinsic-premium)*quantity-fee;
  }
  return signedMagnitude(total)<=MAX_SAFE_INR_SCALED?total:null;
}

function validated(legs:readonly PayoffLeg[]):string[]{
  const errors:string[]=[];
  if(!Array.isArray(legs)||legs.length===0||legs.length>MAX_LEGS)
    return ['Enter between 1 and 16 explicit option legs.'];
  const ids=new Set<string>();
  let aggregateUnits=0;
  for(let i=0;i<legs.length;i++){
    const leg=legs[i];
    const label='Leg '+(i+1)+': ';
    if(!leg||typeof leg!=='object'){
      errors.push(label+'invalid option leg.');continue;
    }
    if(typeof leg.id!=='string'||!leg.id.trim()||ids.has(leg.id))
      errors.push(label+'unique nonempty identifier required.');
    else ids.add(leg.id);
    if(leg.right!=='call'&&leg.right!=='put')
      errors.push(label+'right must be call or put.');
    if(leg.side!=='long'&&leg.side!=='short')
      errors.push(label+'side must be long or short.');
    if(!validAmount(leg.strike,0.01,1e8)||toScaledInr(leg.strike)===null)
      errors.push(label+'positive finite strike with at most 8 decimal places required.');
    if(!validAmount(leg.premiumPerUnit,0,1e7)||toScaledInr(leg.premiumPerUnit)===null)
      errors.push(label+'nonnegative finite premium with at most 8 decimal places required.');
    if(!Number.isSafeInteger(leg.contracts)||leg.contracts<1||leg.contracts>1000)
      errors.push(label+'contracts must be an integer between 1 and 1000.');
    if(!Number.isSafeInteger(leg.unitsPerContract)||leg.unitsPerContract<1||
      leg.unitsPerContract>100_000)
      errors.push(label+'units per contract must be an integer between 1 and 100000.');
    if(!validAmount(leg.entryFeeInr,0,1e8)||toScaledInr(leg.entryFeeInr)===null)
      errors.push(label+'explicit entry fees must be finite, nonnegative and have at most 8 decimal places.');
    if(Number.isSafeInteger(leg.contracts)&&Number.isSafeInteger(leg.unitsPerContract)){
      aggregateUnits+=leg.contracts*leg.unitsPerContract;
    }
  }
  if(aggregateUnits>1e6)errors.push('Aggregate contract units exceed the conservative research calculation limit.');
  return errors;
}
export function expiryPayoffAt(legs:readonly PayoffLeg[],price:number):number|null{
  if(validated(legs).length||!validExpiryScenarioPrice(price))return null;
  const scaled=exactPayoffScaled(legs,price);
  return scaled===null?null:Number(scaled)/Number(INR_SCALE);
}

/** Analytical extrema and all zero crossings over physical expiry prices
 * S>=0, including the unbounded [highest strike, infinity) interval.
 *
 * A finite chart window cannot establish bounded financial risk; the affine
 * right-tail slope determines whether profit or loss is truly unlimited.
 */
export function analyzeExpiryPayoff(legs:readonly PayoffLeg[]):PayoffAnalysis{
  const errors=validated(legs);
  if(errors.length)return{ok:false,errors};
  const positions=legs.map(leg=>({...leg}));
  const strikes=uniqueSorted(positions.map(x=>x.strike));
  const knots=[0,...strikes];
  const y=knots.map(price=>expiryPayoffAt(positions,price));
  if(y.some(v=>v===null))return{ok:false,errors:['Payoff magnitude exceeds the safe calculation range.']};
  const values=y as number[];
  let tailSlope=0;
  for(const leg of positions){
    if(leg.right==='call')
      tailSlope+=(leg.side==='long'?1:-1)*leg.contracts*leg.unitsPerContract;
  }
  const breakEvenPrices:number[]=[];
  const zeroSegments:PayoffRange[]=[];
  const addBreakEven=(price:number)=>{
    if(Number.isFinite(price)&&price>=0&&price<=1e8 &&
       !breakEvenPrices.includes(price))breakEvenPrices.push(price);
  };
  // A zero interval is not an isolated break-even. Build/merge flat-zero
  // intervals before considering individual crossing points.
  for(let i=1;i<knots.length;i++){
    if(zero(values[i-1])&&zero(values[i]))
      zeroSegments.push({from:knots[i-1],to:knots[i]});
  }
  if(zero(tailSlope)&&zero(values[values.length-1]))
    zeroSegments.push({from:knots[knots.length-1],to:null});
  const flatZeroRanges:PayoffRange[]=[];
  for(const segment of zeroSegments){
    const previous=flatZeroRanges[flatZeroRanges.length-1];
    if(previous&&previous.to===segment.from)previous.to=segment.to;
    else flatZeroRanges.push({...segment});
  }
  const isFlatZero=(price:number)=>flatZeroRanges.some(range=>
    price>=range.from&&(range.to===null||price<=range.to));
  for(let i=0;i<knots.length;i++){
    if(zero(values[i])&&!isFlatZero(knots[i]))addBreakEven(knots[i]);
    if(i===0)continue;
    const lo=knots[i-1],hi=knots[i],a=values[i-1],b=values[i];
    if((a<0&&b>0)||(a>0&&b<0)){
      const crossing=lo-a*(hi-lo)/(b-a);
      if(crossing>lo&&crossing<hi)addBreakEven(crossing);
    }
  }
  if(!zero(tailSlope)){
    const crossing=knots[knots.length-1]-values[values.length-1]/tailSlope;
    if(!Number.isFinite(crossing))
      return{ok:false,errors:['The analytical right-tail crossing is not finite.']};
    if(crossing>1e8)
      return{ok:false,errors:['Analytical break-even exceeds the supported research price range.']};
    if(crossing>knots[knots.length-1]&&!isFlatZero(crossing))
      addBreakEven(crossing);
  }
  const minimum=Math.min(...values),maximum=Math.max(...values);
  const unlimitedProfit=tailSlope>0;
  const unlimitedLoss=tailSlope<0;
  const totalEntryFeesInr=Number(positions.reduce(
    (sum,leg)=>sum+toScaledInr(leg.entryFeeInr)!,0n,
  ))/Number(INR_SCALE);
  return{ok:true,result:{
    legs:positions,breakEvenPrices:breakEvenPrices.sort((a,b)=>a-b),
    flatZeroRanges,bestPnlInr:unlimitedProfit?null:maximum,
    worstPnlInr:unlimitedLoss?null:minimum,
    unlimitedProfit,unlimitedLoss,rightTailSlopeInrPerUnit:tailSlope,
    totalEntryFeesInr,evaluatedStrikes:strikes,pnlAtZeroInr:values[0],
  }};
}

/** Plot samples cover only an explicitly named, finite expiry-price interval.
 * The analytically computed unlimited-risk labels must be shown separately.
 */
export function expiryPayoffSamples(
  legs:readonly PayoffLeg[],maxUnderlyingPrice:number,steps=120,
):Array<{price:number;pnlInr:number}>{
  if(validated(legs).length||!validAmount(maxUnderlyingPrice,0.01,1e8)||
     !validExpiryScenarioPrice(maxUnderlyingPrice)||
     !Number.isSafeInteger(steps)||steps<2||steps>400)return[];
  // The chart's *internally generated* samples are quantized to the model's
  // one-10^-8-INR coordinate, never rounding the manually entered endpoint.
  // This prevents a valid 8-decimal chart maximum divided by 160 from
  // producing unsupported 11-decimal synthetic sample inputs.
  const extent=toScaledInr(maxUnderlyingPrice)!;
  const parts=BigInt(steps);
  const sampled=[];
  for(let i=0;i<=steps;i++){
    const coordinate=(extent*BigInt(i)+parts/2n)/parts;
    const price=Number(coordinate)/Number(INR_SCALE);
    const pnlInr=expiryPayoffAt(legs,price);
    if(pnlInr===null)return[];
    sampled.push({price,pnlInr});
  }
  return sampled;
}
