/** Sterling-original manual European-option research. No broker/engine imports.
 * Constant volatility, continuously compounded rate and continuous yield;
 * remaining calendar days /365 (ACT/365 fixed). Outputs are model derivatives,
 * never provider observations or evidence for execution/admission.
 */
export type EuropeanInputs={
  right:'call'|'put';spot:number;strike:number;days:number;
  /** Annual decimal rates (0.05 = 5%), explicitly supplied, including zero. */
  rate:number;yieldRate:number;
};
export type EuropeanValuation={
  model:'european-bsm-continuous-yield-act365f-v1';
  provenance:'manual-model-unverified';annualVolatility:number;
  priceInr:number;delta:number;gamma:number;
  vegaInrPerVolPoint:number;thetaInrPerCalendarDay:number;rhoInrPerRatePoint:number;
  numericalPriceToleranceInr:number;
};
export type ModelResult<T>={ok:true;value:T}|{ok:false;error:string};
export type ImpliedValuation=EuropeanValuation&{
  residualInr:number;iterations:number;numericalIvUncertainty:number;
};
const MIN_VOL=0.0001,MAX_VOL=5;
const finite=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n);
const within=(n:unknown,low:number,high:number)=>finite(n)&&n>=low&&n<=high;
/** Plain manual decimals only; compare scaled source text to the actual
 * representable value before accepting it. No exponent/tick/locale inference.
 */
export function parseModelDecimal(raw:string):number|null{
  if(typeof raw!=='string'||raw.length>64||! /^-?\d+(?:\.\d{1,8})?$/.test(raw.trim()))return null;
  const text=raw.trim(),value=Number(text);
  if(!Number.isFinite(value)||Math.abs(value)>=1e21)return null;
  const units=(s:string)=>{
    const [whole,fraction='']=s.replace(/^-/,'').split('.');
    return(s.startsWith('-')?-1n:1n)*(BigInt(whole)*100_000_000n+BigInt(fraction.padEnd(8,'0')));
  };
  return units(text)===units(value.toFixed(8))?(value===0?0:value):null;
}
function baseError(input:EuropeanInputs):string|null{
  if(!input||!['call','put'].includes(input.right))return 'Choose an explicit call or put.';
  if(!within(input.spot,0.01,1e8)||!within(input.strike,0.01,1e8))
    return 'Spot and strike must be finite values from ₹0.01 through ₹100,000,000.';
  if(!within(input.days,1e-6,3650))
    return 'Remaining calendar days must be between 0.000001 and 3650; expiry itself is outside this valuation model.';
  if(!within(input.rate,-1,1)||!within(input.yieldRate,-1,1))
    return 'Enter both annual rate and continuous yield between −100% and +100%, including explicit zero where intended.';
  return null;
}

// Compute 64 Gauss-Legendre nodes/weights from the defining recurrence; no
// third-party approximation coefficients or implementation are copied.
function legendre(x:number):{p:number;derivative:number}{
  let previous=1,current=x;
  for(let degree=2;degree<=64;degree++){
    const next=((2*degree-1)*x*current-(degree-1)*previous)/degree;
    previous=current;current=next;
  }
  return{p:current,derivative:64*(x*current-previous)/(x*x-1)};
}
const QUADRATURE=Array.from({length:32},(_,i)=>{
  let x=Math.cos(Math.PI*(i+0.75)/64.5);
  for(let step=0;step<30;step++){
    const {p,derivative}=legendre(x),change=p/derivative;x-=change;
    if(Math.abs(change)<2e-16)break;
  }
  const {derivative}=legendre(x);
  const weight=2/((1-x*x)*derivative*derivative);
  return [{x:-x,weight},{x,weight}];
}).flat();
const normalPdf=(x:number)=>Math.exp(-x*x/2)/Math.sqrt(2*Math.PI);
/** Integrate the positive tail directly; avoid subtracting a near-one CDF
 * when calculating an OTM option. Beyond12 sigma the omitted probability is
 * <2e-33; model domains keep its price effect far below our stated tolerance.
 */
export function standardNormalCdf(x:number):number|null{
  if(!finite(x))return null;
  if(x===0)return 0.5;
  const z=Math.abs(x);
  if(z>=12)return x<0?0:1;
  const half=(12-z)/2,center=(12+z)/2;
  let tail=0;
  for(const node of QUADRATURE)tail+=node.weight*normalPdf(center+half*node.x);
  tail*=half;
  return x<0?tail:1-tail;
}
function discounted(input:EuropeanInputs){
  const years=input.days/365;
  const a=input.spot*Math.exp(-input.yieldRate*years);
  const b=input.strike*Math.exp(-input.rate*years);
  return{years,a,b,tolerance:Math.max(1e-8,64*Number.EPSILON*Math.max(a,b))};
}
export function valueEuropeanOption(input:EuropeanInputs,annualVolatility:number):ModelResult<EuropeanValuation>{
  const error=baseError(input);
  if(error)return{ok:false,error};
  if(!within(annualVolatility,MIN_VOL,MAX_VOL))
    return{ok:false,error:'Enter annual volatility between 0.01% and 500%. Missing/zero volatility is not replaced.'};
  const {years,a,b,tolerance}=discounted(input),rootTime=Math.sqrt(years);
  const d1=(Math.log(input.spot/input.strike)+
    (input.rate-input.yieldRate+annualVolatility*annualVolatility/2)*years)/(annualVolatility*rootTime);
  const d2=d1-annualVolatility*rootTime;
  const cdf1=standardNormalCdf(d1)!,cdf2=standardNormalCdf(d2)!;
  const negative1=standardNormalCdf(-d1)!,negative2=standardNormalCdf(-d2)!;
  // Value the OTM side first and use parity for the ITM side, avoiding
  // subtraction of two large, almost equal present values where possible.
  const otm=a<=b?a*cdf1-b*cdf2:b*negative2-a*negative1;
  const call=a<=b?otm:otm+(a-b),put=a<=b?otm+(b-a):otm;
  const priceInr=input.right==='call'?call:put;
  const discountYield=Math.exp(-input.yieldRate*years),density=normalPdf(d1);
  const thetaDiffusion=-a*density*annualVolatility/(2*rootTime);
  const value:EuropeanValuation={
    model:'european-bsm-continuous-yield-act365f-v1',provenance:'manual-model-unverified',annualVolatility,priceInr,
    delta:input.right==='call'?discountYield*cdf1:-discountYield*negative1,
    gamma:discountYield*density/(input.spot*annualVolatility*rootTime),
    vegaInrPerVolPoint:a*density*rootTime/100,
    thetaInrPerCalendarDay:(input.right==='call'
      ?thetaDiffusion-input.rate*b*cdf2+input.yieldRate*a*cdf1
      :thetaDiffusion+input.rate*b*negative2-input.yieldRate*a*negative1)/365,
    rhoInrPerRatePoint:(input.right==='call'?years*b*cdf2:-years*b*negative2)/100,
    numericalPriceToleranceInr:tolerance,
  };
  const numbers=Object.values(value).filter(v=>typeof v==='number');
  if(numbers.some(v=>!Number.isFinite(v))||priceInr<0||priceInr>(input.right==='call'?a:b)+tolerance)
    return{ok:false,error:'The model cannot resolve this input safely within numerical precision.'};
  return{ok:true,value};
}

/** A bounded, bracketed inverse. No heuristic fallback IV or Greeks on failure.
 * Numerical uncertainty is solver/roundoff resolution, NOT market confidence.
 */
export function estimateEuropeanIv(input:EuropeanInputs,premiumInr:number):ModelResult<ImpliedValuation>{
  const error=baseError(input);
  if(error)return{ok:false,error};
  if(!finite(premiumInr)||premiumInr<0)return{ok:false,error:'Enter a finite nonnegative manual premium per unit.'};
  const {a,b,tolerance}=discounted(input);
  const lower=Math.max(input.right==='call'?a-b:b-a,0),upper=input.right==='call'?a:b;
  if(premiumInr<lower||premiumInr>upper)
    return{ok:false,error:'Premium is outside the European model no-arbitrage price bounds.'};
  if(premiumInr-lower<=tolerance||upper-premiumInr<=tolerance)
    return{ok:false,error:'Premium is at or too close to a model bound to identify a finite IV. No IV or Greeks returned.'};
  const lowValue=valueEuropeanOption(input,MIN_VOL),highValue=valueEuropeanOption(input,MAX_VOL);
  if(!lowValue.ok||!highValue.ok)return{ok:false,error:'A safe volatility bracket could not be evaluated.'};
  if(premiumInr<lowValue.value.priceInr-tolerance||premiumInr>highValue.value.priceInr+tolerance)
    return{ok:false,error:'Premium requires volatility outside the supported 0.01%–500% interval.'};
  let low=MIN_VOL,high=MAX_VOL;
  for(let iterations=1;iterations<=100;iterations++){
    const volatility=(low+high)/2,result=valueEuropeanOption(input,volatility);
    if(!result.ok)return result;
    const value=result.value,residualInr=value.priceInr-premiumInr;
    if(high-low<=1e-9&&Math.abs(residualInr)<=tolerance){
      const vegaPerUnit=value.vegaInrPerVolPoint*100;
      const numericalIvUncertainty=vegaPerUnit>0?tolerance/vegaPerUnit+(high-low)/2:Infinity;
      if(!Number.isFinite(numericalIvUncertainty)||numericalIvUncertainty>1e-5)
        return{ok:false,error:'Premium has insufficient volatility sensitivity for a reliable numerical IV. No IV or Greeks returned.'};
      return{ok:true,value:{...value,residualInr,iterations,numericalIvUncertainty}};
    }
    if(residualInr<0)low=volatility;else high=volatility;
  }
  return{ok:false,error:'IV did not converge within the bounded solver; no IV or Greeks returned.'};
}
