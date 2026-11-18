import {describe,expect,it} from 'vitest';
import reference from './fixtures/europeanReference.json';
import {estimateEuropeanIv,parseModelDecimal,standardNormalCdf,valueEuropeanOption,type EuropeanInputs} from './europeanOptionModel';
const base:EuropeanInputs={right:'call',spot:100,strike:105,days:180,rate:.03,yieldRate:.02};
const price=(input:EuropeanInputs,volatility=.3)=>{
  const result=valueEuropeanOption(input,volatility);
  if(!result.ok)throw new Error(result.error);
  return result.value.priceInr;
};
describe('original European manual model vs independent SciPy reference',()=>{
  it('retains the complete deterministic independent benchmark set',()=>{
    expect(reference.fixtures).toHaveLength(104);
    expect(reference.normal).toHaveLength(17);
    expect(reference.fixtures.filter(row=>row.ivIdentifiable).length).toBeGreaterThanOrEqual(50);
  });
  it.each(reference.normal)('normal CDF at$x matches the independent reference',(row)=>{
    const got=standardNormalCdf(row.x)!;
    const tolerance=row.x<0?Math.max(2e-33,Math.min(2e-15,row.cdf*3e-12)):2e-15;
    expect(Math.abs(got-row.cdf)).toBeLessThanOrEqual(tolerance);
  });
  it.each(reference.fixtures)('price and scaled Greeks match $input.right S=$input.spot K=$input.strike days=$input.days vol=$volatility',row=>{
    const result=valueEuropeanOption(row.input as EuropeanInputs,row.volatility);
    if(!result.ok)throw new Error(result.error);
    for(const key of Object.keys(row.expected) as (keyof typeof row.expected)[]){
      const expected=row.expected[key],actual=result.value[key];
      const tolerance=key==='priceInr'?2*result.value.numericalPriceToleranceInr:
        Math.max(2e-8,Math.abs(expected)*2e-11);
      expect(Math.abs(actual-expected)).toBeLessThanOrEqual(tolerance);
    }
    expect(result.value.provenance).toBe('manual-model-unverified');
  });
  it('rejects non-finite CDF inputs rather than giving a heuristic value',()=>{
    for(const value of [NaN,Infinity,-Infinity])expect(standardNormalCdf(value)).toBeNull();
  });
});
describe('model identities and numerical derivatives',()=>{
  it('obeys discounted put-call parity and right-specific delta/rho, including negative rates/yields',()=>{
    for(const rate of [-.1,0,.05])for(const yieldRate of [-.1,0,.08]){
      const input={...base,rate,yieldRate};
      const call=valueEuropeanOption(input,.3),put=valueEuropeanOption({...input,right:'put'},.3);
      if(!call.ok||!put.ok)throw new Error('valid model refused');
      const t=input.days/365;
      expect(call.value.priceInr-put.value.priceInr).toBeCloseTo(input.spot*Math.exp(-yieldRate*t)-input.strike*Math.exp(-rate*t),10);
      expect(call.value.delta-put.value.delta).toBeCloseTo(Math.exp(-yieldRate*t),12);
      expect(call.value.gamma).toBe(put.value.gamma);
      expect(call.value.vegaInrPerVolPoint).toBe(put.value.vegaInrPerVolPoint);
      expect(call.value.rhoInrPerRatePoint).toBeGreaterThanOrEqual(0);
      expect(put.value.rhoInrPerRatePoint).toBeLessThanOrEqual(0);
    }
  });
  it.each(['call','put'] as const)('matches independent finite differences for %s, with documented units',right=>{
    const input={...base,right},result=valueEuropeanOption(input,.3);
    if(!result.ok)throw new Error(result.error);
    const v=result.value,h=.001;
    const up=price({...input,spot:input.spot+h}),down=price({...input,spot:input.spot-h}),center=price(input);
    expect(v.delta).toBeCloseTo((up-down)/(2*h),7);
    expect(v.gamma).toBeCloseTo((up-2*center+down)/(h*h),6);
    expect(v.vegaInrPerVolPoint).toBeCloseTo((price(input,.30001)-price(input,.29999))/(.00002*100),7);
    expect(v.thetaInrPerCalendarDay).toBeCloseTo((price({...input,days:input.days-h})-price({...input,days:input.days+h}))/(2*h),7);
    expect(v.rhoInrPerRatePoint).toBeCloseTo((price({...input,rate:input.rate+.00001})-price({...input,rate:input.rate-.00001}))/(.00002*100),7);
  });
});
describe('bounded, fail-closed IV estimation',()=>{
  it.each([.01,.1,.2,.5,1,3])('recovers independent call/put premiums at volatility %s',vol=>{
    for(const right of ['call','put'] as const){
      const input={...base,right,strike:100,spot:100,days:365,rate:0,yieldRate:0};
      const premium=price(input,vol),result=estimateEuropeanIv(input,premium);
      if(!result.ok)throw new Error(result.error);
      expect(result.value.annualVolatility).toBeCloseTo(vol,6);
      expect(Math.abs(result.value.residualInr)).toBeLessThanOrEqual(result.value.numericalPriceToleranceInr);
      expect(result.value.numericalIvUncertainty).toBeLessThanOrEqual(1e-5);
      expect(result.value.iterations).toBeLessThanOrEqual(100);
    }
  });
  it.each(reference.fixtures.filter(row=>row.ivIdentifiable))
    ('recovers an IV from independent SciPy premium $input.right days=$input.days vol=$volatility',row=>{
      const result=estimateEuropeanIv(row.input as EuropeanInputs,row.expected.priceInr);
      if(!result.ok)throw new Error(result.error);
      expect(result.value.annualVolatility).toBeCloseTo(row.volatility,5);
    });
  it('refuses model bounds, impossible prices, and degenerate sensitivity without returning Greeks',()=>{
    for(const input of [base,{...base,right:'put' as const}]){
      const t=input.days/365,a=input.spot*Math.exp(-input.yieldRate*t),b=input.strike*Math.exp(-input.rate*t);
      const lower=Math.max(input.right==='call'?a-b:b-a,0),upper=input.right==='call'?a:b;
      for(const premium of [-1,NaN,Infinity,lower,lower-1,upper,upper+1]){
        const result=estimateEuropeanIv(input,premium);expect(result.ok).toBe(false);
        expect(result).not.toHaveProperty('value');
      }
    }
    expect(estimateEuropeanIv({...base,spot:1,strike:1e8,days:1},0).ok).toBe(false);
  });
  it('refuses a premium requiring volatility above the supported range',()=>{
    const result=estimateEuropeanIv({...base,days:365,rate:0,yieldRate:0,strike:100},99.99);
    expect(result.ok).toBe(false);
  });
  it('withholds an IV whose premium is too insensitive relative to numerical price resolution',()=>{
    const result=estimateEuropeanIv({...base,spot:100,strike:200,days:365,rate:0,yieldRate:0},1e-7);
    expect(result.ok).toBe(false);
    if(!result.ok)expect(result.error).toMatch(/sensitivity/);
  });
});
it('refuses missing, non-finite, expired and unsupported assumptions before producing any result',()=>{
  for(const patch of [{spot:0},{spot:NaN},{strike:Infinity},{days:0},{days:-1},{days:3651},
    {rate:NaN},{yieldRate:undefined},{rate:1.1},{right:'future'}]){
    const input={...base,...patch} as EuropeanInputs;
    expect(valueEuropeanOption(input,.2).ok).toBe(false);
    expect(estimateEuropeanIv(input,10).ok).toBe(false);
  }
  for(const vol of [undefined,NaN,Infinity,0,-1,5.1])expect(valueEuropeanOption(base,vol as number).ok).toBe(false);
});
it('parses explicit decimal source text without defaults or hidden loss of precision',()=>{
  for(const text of ['', ' ', '0x64','1e2','Infinity','NaN','100.000000000000001','99999999.99999998','1'.repeat(65)])
    expect(parseModelDecimal(text)).toBeNull();
  for(const [text,expected]of [['0',0],['-0.00000000',0],['000.01',.01],['0.00000001',1e-8],['99999999.99999999',99999999.99999999]] as const)
    expect(parseModelDecimal(text)).toBe(expected);
});
