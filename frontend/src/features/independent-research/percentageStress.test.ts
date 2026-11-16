import {describe,expect,it} from 'vitest';
import {buildPercentageStress} from './percentageStress';
import {formatExpiryScenarioPrice,parseManualInrAmount} from './expiryPayoff';
import {parseScenarioPrices} from './scenarioGrid';

describe('explicit manual percentage stress assumptions',()=>{
  it('uses only entered changes, in entered order, without adding a base scenario',()=>{
    expect(buildPercentageStress('100','+10,-20,0,-100,1000')).toEqual({
      ok:true,prices:[110,80,100,0,1100],pricesText:'110,80,100,0,1100',
    });
    expect(buildPercentageStress('100','-10')).toEqual({ok:true,prices:[90],pricesText:'90'});
  });
  it('computes decimal references and percentages with exact integer arithmetic',()=>{
    expect(buildPercentageStress('0.1','0,0.0001,-0.0001')).toEqual({
      ok:true,prices:[0.1,0.1000001,0.0999999],pricesText:'0.1,0.1000001,0.0999999',
    });
    expect(buildPercentageStress('0.00000001','0,-100')).toEqual({
      ok:true,prices:[0.00000001,0],pricesText:'0.00000001,0',
    });
    expect(buildPercentageStress('99999999.99999999','0').ok).toBe(true);
  });
  it.each([
    ['', '0'],['0','0'],['-1','0'],['Infinity','0'],['100000001','0'],
    ['100.000000000000001','0'],['99999999.99999998','0'],['1e999','0'],
    ['100',''],['100','0,'],['100',',0'],['100','0,0.0000'],['100','-0,+0'],
    ['100','-100.0001'],['100','1000.0001'],['100','1.00001'],['100','1e2'],
    ['100','Infinity'],['100','NaN'],['100','0x10'],['100','1;2'],
    ['100',Array.from({length:25},(_,i)=>String(i)).join(',')],
    ['100','0'.repeat(1025)],['0.00000001','0.0001'],['100000000','1'],
  ])('rejects invalid or unrepresentable input %s / %s without a partial grid',(reference,changes)=>{
    expect(buildPercentageStress(reference,changes).ok).toBe(false);
  });
  it('bounds valid grids at 24 and preserves the existing scenario field contract',()=>{
    const result=buildPercentageStress('100',Array.from({length:24},(_,i)=>String(i-12)).join(','));
    if(!result.ok)throw new Error(result.error);
    expect(result.prices).toHaveLength(24);
    expect(parseScenarioPrices(result.pricesText)).toEqual(result.prices);
  });
  it('matches independently calculated rational prices for signed basis-point shocks',()=>{
    for(const reference of [1,10,12345,99999])for(const basisPoints of [-10000,-9999,-25,0,1,25,10000,100000]){
      const result=buildPercentageStress(String(reference),String(basisPoints/100));
      if(!result.ok)throw new Error(result.error);
      const hundredths=BigInt(reference)*(10000n+BigInt(basisPoints));
      const expected=Number(hundredths)/10000;
      expect(result.prices).toEqual([expected]);
    }
  });
});

describe('manual decimal admission before numeric coercion',()=>{
  it.each(['100.000000000000001','1.00000000000000000001','9007199254740993','0x64','NaN','Infinity','', '1e-9'])
    ('rejects rounded, non-decimal or unsupported input %s',raw=>{
      expect(parseManualInrAmount(raw)).toBeNull();
    });
  it('permits exact decimal notation and harmless trailing zeros',()=>{
    expect(parseManualInrAmount('100.000000000')).toBe(100);
    expect(parseManualInrAmount('1e-8')).toBe(0.00000001);
    expect(parseManualInrAmount('100.00000001')).toBe(100.00000001);
    expect(parseManualInrAmount('-0.1')).toBe(-0.1);
    expect(formatExpiryScenarioPrice(0.00000001)).toBe('0.00000001');
    expect(formatExpiryScenarioPrice(100000000)).toBe('100000000');
    expect(formatExpiryScenarioPrice(-1)).toBeNull();
  });
});
