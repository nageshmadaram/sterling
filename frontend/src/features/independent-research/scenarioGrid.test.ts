import {describe,expect,it} from 'vitest';
import {evaluateExpiryScenarioGrid,parseScenarioPrices} from './scenarioGrid';
import type {PayoffLeg} from './expiryPayoff';

const l=(id:string,side:'long'|'short',strike:number,premium:number):PayoffLeg=>({
  id,side,right:'call',strike,premiumPerUnit:premium,contracts:1,
  unitsPerContract:1,entryFeeInr:0,
});
describe('Sterling independent, explicitly entered expiry stress scenarios',()=>{
  const vertical=[l('a','long',100,12),l('b','short',110,5)];
  it('evaluates only the entered prices and attributes each leg correctly',()=>{
    const outcome=evaluateExpiryScenarioGrid(vertical,[80,100,105,110,120]);
    expect(outcome.ok).toBe(true);
    if(!outcome.ok)return;
    expect(outcome.rows.map(x=>x.expiryPrice)).toEqual([80,100,105,110,120]);
    expect(outcome.rows.map(x=>x.portfolioPnlInr)).toEqual([-7,-7,-2,3,3]);
    expect(outcome.rows[2].legPnlInr).toEqual([-7,5]);
    for(const row of outcome.rows)
      expect(row.legPnlInr.reduce((a,b)=>a+b,0)).toBe(row.portfolioPnlInr);
  });
  it('does not invent a scenario grid when the operator has entered nothing',()=>{
    expect(parseScenarioPrices('')).toBeNull();
    expect(parseScenarioPrices('  ,100')).toBeNull();
    expect(parseScenarioPrices('100, 110, 120')).toEqual([100,110,120]);
    expect(parseScenarioPrices('-10')).toBeNull();
    expect(parseScenarioPrices('Infinity')).toBeNull();
    expect(parseScenarioPrices('100;110')).toBeNull();
  });
  it('rejects unrepresentable manual scenario precision rather than rounding',()=>{
    expect(parseScenarioPrices('100.000000001')).toBeNull();
    expect(parseScenarioPrices('0.00000001,100.00000001')).toEqual([0.00000001,100.00000001]);
    expect(evaluateExpiryScenarioGrid(vertical,[0.000000001]).ok).toBe(false);
    expect(parseScenarioPrices('100.000000000000001')).toBeNull();
    expect(parseScenarioPrices('99999999.99999998')).toBeNull();
  });
  it('rejects repeated, missing, nonnumeric and out-of-range prices',()=>{
    for(const prices of [[],[100,100],[NaN],[Infinity],[-1],[1e9],
      Array.from({length:25},(_,i)=>i)]){
      const response=evaluateExpiryScenarioGrid(vertical,prices);
      expect(response.ok).toBe(false);
    }
  });
  it('refuses a scenario when input legs themselves are invalid',()=>{
    const response=evaluateExpiryScenarioGrid([{...vertical[0],contracts:0}],[100]);
    expect(response.ok).toBe(false);
  });
});
