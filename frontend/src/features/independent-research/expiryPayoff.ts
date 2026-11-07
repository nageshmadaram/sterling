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
    if(!validAmount(leg.strike,0.01,1e8))
      errors.push(label+'positive finite strike required.');
    if(!validAmount(leg.premiumPerUnit,0,1e7))
      errors.push(label+'nonnegative finite premium per unit required.');
    if(!Number.isSafeInteger(leg.contracts)||leg.contracts<1||leg.contracts>1000)
      errors.push(label+'contracts must be an integer between 1 and 1000.');
    if(!Number.isSafeInteger(leg.unitsPerContract)||leg.unitsPerContract<1||
      leg.unitsPerContract>100_000)
      errors.push(label+'units per contract must be an integer between 1 and 100000.');
    if(!validAmount(leg.entryFeeInr,0,1e8))
      errors.push(label+'explicit entry fees must be finite and nonnegative.');
    if(Number.isSafeInteger(leg.contracts)&&Number.isSafeInteger(leg.unitsPerContract)){
      aggregateUnits+=leg.contracts*leg.unitsPerContract;
    }
  }
  if(aggregateUnits>1e6)errors.push('Aggregate contract units exceed the conservative research calculation limit.');
  return errors;
}
export function expiryPayoffAt(legs:readonly PayoffLeg[],price:number):number|null{
  if(validated(legs).length||!validAmount(price,0,1e8))return null;
  let pnl=0;
  for(const leg of legs){
    const intrinsic=leg.right==='call'?
      Math.max(price-leg.strike,0):Math.max(leg.strike-price,0);
    const sign=leg.side==='long'?1:-1;
    pnl+=sign*(intrinsic-leg.premiumPerUnit)*
      leg.contracts*leg.unitsPerContract-leg.entryFeeInr;
  }
  return Number.isFinite(pnl)&&Math.abs(pnl)<=Number.MAX_SAFE_INTEGER?pnl:null;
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
  const totalEntryFeesInr=positions.reduce((n,leg)=>n+leg.entryFeeInr,0);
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
     !Number.isSafeInteger(steps)||steps<2||steps>400)return[];
  const sampled=[];
  for(let i=0;i<=steps;i++){
    const price=maxUnderlyingPrice*i/steps;
    const pnlInr=expiryPayoffAt(legs,price);
    if(pnlInr===null)return[];
    sampled.push({price,pnlInr});
  }
  return sampled;
}
