import {describe,expect,it} from 'vitest';
import {analyzeExpiryPayoff,expiryPayoffAt,expiryPayoffSamples,type PayoffLeg} from './expiryPayoff';

let counter=0;
const leg=(right:PayoffLeg['right'],side:PayoffLeg['side'],strike:number,premiumPerUnit:number,
  overrides:Partial<PayoffLeg>={}):PayoffLeg=>({
  id:'test-leg-'+(++counter),right,side,strike,premiumPerUnit,contracts:1,
  unitsPerContract:1,entryFeeInr:0,...overrides,
});
function get(legs:PayoffLeg[]){
  const analysis=analyzeExpiryPayoff(legs);
  if(!analysis.ok)throw new Error(analysis.errors.join(', '));
  return analysis.result;
}

describe('Sterling original deterministic multi-leg expiry payoff',()=>{
  it('long and short naked calls have opposite boundedness and exact premium-inclusive roots',()=>{
    const long=get([leg('call','long',100,10)]);
    expect(long.breakEvenPrices).toEqual([110]);
    expect(long.bestPnlInr).toBeNull();
    expect(long.worstPnlInr).toBe(-10);
    expect(long.unlimitedProfit).toBe(true);
    expect(long.unlimitedLoss).toBe(false);
    expect(long.rightTailSlopeInrPerUnit).toBe(1);
    const short=get([leg('call','short',100,10)]);
    expect(short.breakEvenPrices).toEqual([110]);
    expect(short.bestPnlInr).toBe(10);
    expect(short.worstPnlInr).toBeNull();
    expect(short.unlimitedLoss).toBe(true);
    expect(short.unlimitedProfit).toBe(false);
    expect(short.rightTailSlopeInrPerUnit).toBe(-1);
  });
  it('long put is bounded and has exact zero-price intrinsic payoff',()=>{
    const legs=[leg('put','long',100,8)];
    expect(expiryPayoffAt(legs,0)).toBe(92);
    expect(expiryPayoffAt(legs,100)).toBe(-8);
    expect(expiryPayoffAt(legs,200)).toBe(-8);
    const a=get(legs);
    expect(a.breakEvenPrices).toEqual([92]);
    expect(a.bestPnlInr).toBe(92);
    expect(a.worstPnlInr).toBe(-8);
    expect(a.unlimitedLoss).toBe(false);
    expect(a.unlimitedProfit).toBe(false);
  });
  it('debit and credit verticals invert risk/reward without assuming market depth',()=>{
    const debit=get([leg('call','long',100,12),leg('call','short',110,5)]);
    expect(debit.bestPnlInr).toBe(3);
    expect(debit.worstPnlInr).toBe(-7);
    expect(debit.breakEvenPrices).toEqual([107]);
    expect(debit.rightTailSlopeInrPerUnit).toBe(0);
    const credit=get([leg('call','short',100,12),leg('call','long',110,5)]);
    expect(credit.bestPnlInr).toBe(7);
    expect(credit.worstPnlInr).toBe(-3);
    expect(credit.breakEvenPrices).toEqual([107]);
  });
  it('long straddle has two break-evens and an unbounded right tail',()=>{
    const a=get([leg('call','long',100,6),leg('put','long',100,5)]);
    expect(a.breakEvenPrices).toEqual([89,111]);
    expect(a.worstPnlInr).toBe(-11);
    expect(a.bestPnlInr).toBeNull();
    expect(a.pnlAtZeroInr).toBe(89);
  });
  it('credit iron condor is bounded at both wings with correct break-even points',()=>{
    const a=get([
      leg('put','long',80,1),leg('put','short',90,4),
      leg('call','short',110,4),leg('call','long',120,1),
    ]);
    expect(a.breakEvenPrices).toEqual([84,116]);
    expect(a.bestPnlInr).toBe(6);
    expect(a.worstPnlInr).toBe(-4);
    expect(a.unlimitedLoss).toBe(false);
    expect(a.unlimitedProfit).toBe(false);
    expect(a.rightTailSlopeInrPerUnit).toBe(0);
  });
  it('fee and lot inputs change economic results and are never invented',()=>{
    const l=[leg('call','long',100,12,{contracts:2,unitsPerContract:50,entryFeeInr:25}),
      leg('call','short',110,5,{contracts:2,unitsPerContract:50,entryFeeInr:25})];
    const a=get(l);
    expect(a.totalEntryFeesInr).toBe(50);
    expect(a.worstPnlInr).toBe(-750);
    expect(a.bestPnlInr).toBe(250);
    expect(a.breakEvenPrices).toEqual([107.5]);
    expect(expiryPayoffAt(l,120)).toBe(250);
  });
  it('represents intervals of exactly zero P&L rather than a fake unique root',()=>{
    const a=get([leg('call','long',100,0),leg('call','short',100,0)]);
    expect(a.bestPnlInr).toBe(0);
    expect(a.worstPnlInr).toBe(0);
    expect(a.flatZeroRanges).toEqual([{from:0,to:null}]);
    expect(a.breakEvenPrices).toEqual([]);
    expect(a.unlimitedProfit).toBe(false);
    expect(a.unlimitedLoss).toBe(false);
  });
  it('classifies flat zero intervals separately from isolated roots',()=>{
    const freeLongCall=get([leg('call','long',100,0)]);
    expect(freeLongCall.flatZeroRanges).toEqual([{from:0,to:100}]);
    expect(freeLongCall.breakEvenPrices).toEqual([]);
    expect(freeLongCall.unlimitedProfit).toBe(true);
    const short=get([leg('call','short',100,10)]);
    expect(short.flatZeroRanges).toEqual([]);
    expect(short.breakEvenPrices).toEqual([110]);
  });
  it('never treats a small but nonzero fee or premium as an exactly flat zero',()=>{
    const p=get([leg('call','long',100,0.00000001),leg('call','short',100,0)]);
    expect(p.flatZeroRanges).toEqual([]);
    expect(p.breakEvenPrices).toEqual([]);
    expect(p.bestPnlInr).toBeLessThan(0);
    expect(p.worstPnlInr).toBeLessThan(0);
  });
  it('cancels explicitly entered decimal premiums without floating-point phantom P&L',()=>{
    const result=get([
      leg('call','long',100,0.1),
      leg('call','long',100,0.2),
      leg('call','short',100,0.3),
      leg('call','short',100,0),
    ]);
    expect(result.pnlAtZeroInr).toBe(0);
    expect(result.flatZeroRanges).toEqual([{from:0,to:null}]);
    expect(result.breakEvenPrices).toEqual([]);
    expect(result.bestPnlInr).toBe(0);
    expect(result.worstPnlInr).toBe(0);
  });
  it('rejects sub-1e-8 monetary amounts rather than rounding a real obligation away',()=>{
    const p=leg('call','long',100,0.000000001);
    expect(analyzeExpiryPayoff([p]).ok).toBe(false);
    expect(expiryPayoffAt([leg('call','long',100,0)],0.000000001)).toBeNull();
    expect(analyzeExpiryPayoff([
      leg('call','long',100,0.2,{entryFeeInr:0.000000001}),
    ]).ok).toBe(false);
  });
  it('does not round away a legitimate sub-paise breakeven',()=>{
    const p=get([leg('call','long',100,0.00000001)]);
    expect(p.breakEvenPrices).toEqual([100.00000001]);
    expect(p.flatZeroRanges).toEqual([]);
  });
  it('cross-checks analytical payoff extrema against deterministic adversarial price sweeps',()=>{
    let seed=0x4721;
    const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
    for(let run=0;run<80;run++){
      const legs:Array<PayoffLeg>=Array.from({length:2+Math.floor(rand()*3)},(_,i)=>({
        id:'property-'+run+'-'+i,
        right:rand()<0.5?'put':'call',
        side:rand()<0.5?'short':'long',
        strike:100+Math.floor(rand()*12)*25,
        premiumPerUnit:Math.floor(rand()*2000)/100,
        contracts:1+Math.floor(rand()*3),
        unitsPerContract:1+Math.floor(rand()*9),
        entryFeeInr:Math.floor(rand()*50)/100,
      }));
      const evaluation=analyzeExpiryPayoff(legs);
      expect(evaluation.ok).toBe(true);
      if(!evaluation.ok)continue;
      const summary=evaluation.result;
      for(let sample=0;sample<=70;sample++){
        const spot=sample*10;
        const value=expiryPayoffAt(legs,spot);
        expect(value).not.toBeNull();
        if(summary.bestPnlInr!==null)expect(value!).toBeLessThanOrEqual(summary.bestPnlInr+1e-8);
        if(summary.worstPnlInr!==null)expect(value!).toBeGreaterThanOrEqual(summary.worstPnlInr-1e-8);
      }
      for(const root of summary.breakEvenPrices){
        const price=Math.round(root*1e8)/1e8;
        const residual=expiryPayoffAt(legs,price);
        expect(residual).not.toBeNull();
        expect(Math.abs(residual!)).toBeLessThanOrEqual(0.01);
      }
    }
  });
  it('rejects invalid or dangerous quantity/number inputs and repeated identifiers',()=>{
    const base=leg('call','long',100,5);
    for(const bad of [
      {...base,strike:Infinity},{...base,strike:-100},{...base,premiumPerUnit:NaN},
      {...base,premiumPerUnit:-1},{...base,contracts:1.5},
      {...base,unitsPerContract:0},{...base,entryFeeInr:-1},
      {...base,right:'future' as PayoffLeg['right']},
      {...base,side:'buy' as PayoffLeg['side']},
    ])expect(analyzeExpiryPayoff([bad]).ok).toBe(false);
    expect(analyzeExpiryPayoff([]).ok).toBe(false);
    expect(analyzeExpiryPayoff([base,base]).ok).toBe(false);
    expect(analyzeExpiryPayoff(Array.from({length:17},(_,i)=>({...base,id:'different-'+i}))).ok).toBe(false);
    expect(analyzeExpiryPayoff([leg('call','long',100,1,{contracts:1000,unitsPerContract:100000})]).ok).toBe(false);
  });
  it('keeps all 161 chart samples representable across 400 generated 8dp endpoints',()=>{
    const sampleLeg=[leg('call','long',1,0.01)];
    for(let i=0;i<400;i++){
      const max=Number(10_000_000n+BigInt(i)*137_913_111n)/100_000_000;
      const rows=expiryPayoffSamples(sampleLeg,max,160);
      expect(rows).toHaveLength(161);
      expect(rows[rows.length-1].price).toBe(max);
    }
  });
  it('quantizes only internally generated chart points to the exact 8dp grid',()=>{
    const legs=[leg('call','long',100,0.01)];
    const points=expiryPayoffSamples(legs,123.456789,160);
    expect(points).toHaveLength(161);
    expect(points[0].price).toBe(0);
    expect(points[160].price).toBe(123.456789);
    expect(points.every(row=>row.pnlInr!==null&&Number.isFinite(row.pnlInr))).toBe(true);
    expect(expiryPayoffSamples(legs,123.456789123,160)).toEqual([]);
  });
  it('samples only the requested finite plotting window, preserving analytic unlimited risk separately',()=>{
    const legs=[leg('call','short',100,10)];
    const a=get(legs);
    const rows=expiryPayoffSamples(legs,150,3);
    expect(rows.map(x=>x.price)).toEqual([0,50,100,150]);
    expect(rows.map(x=>x.pnlInr)).toEqual([10,10,10,-40]);
    expect(a.unlimitedLoss).toBe(true);
    expect(expiryPayoffSamples(legs,0)).toEqual([]);
    expect(expiryPayoffSamples(legs,100,1)).toEqual([]);
    expect(expiryPayoffAt(legs,-1)).toBeNull();
  });
});
