import {describe,expect,it} from 'vitest';
import {observedVolatilitySmile,smileLineSegments} from './volatilitySmile';

describe('original Sterling observed volatility strike slice',()=>{
  it('uses only reported finite positive IV; no zero-filling or model synthesis',()=>{
    const data=observedVolatilitySmile([
      {strike:120,call:{iv:15.5},put:{iv:21}},
      {strike:100,call:{iv:0},put:{iv:18}},
      {strike:110,call:null,put:{iv:17}},
      {strike:130,call:{iv:16.5},put:undefined},
    ]);
    expect(data?.rows.map(row=>row.strike)).toEqual([100,110,120,130]);
    expect(data?.callCount).toBe(2);
    expect(data?.putCount).toBe(3);
    expect(data?.rows[0].callIv).toBeNull();
    expect(data?.rows[3].putIv).toBeNull();
    expect(data?.maxIv).toBe(21);
  });

  it('refuses entirely absent or invalid observations',()=>{
    expect(observedVolatilitySmile([])).toBeNull();
    expect(observedVolatilitySmile([{strike:100,call:{iv:0},put:{iv:null}}])).toBeNull();
    expect(observedVolatilitySmile([{strike:100,call:{iv:-1},put:{iv:NaN}}])).toBeNull();
    expect(observedVolatilitySmile([{strike:100,call:{iv:Infinity}}])).toBeNull();
    expect(observedVolatilitySmile([{strike:100,call:{iv:1001}}])).toBeNull();
    expect(observedVolatilitySmile([{strike:0,call:{iv:12}}])).toBeNull();
    expect(observedVolatilitySmile([{strike:100,call:{iv:12}},{strike:100,put:{iv:13}}])).toBeNull();
  });

  it('never draws a line segment across an unknown IV strike',()=>{
    const data=observedVolatilitySmile([
      {strike:100,call:{iv:12}},
      {strike:110,call:{iv:14}},
      {strike:120,put:{iv:18}},
      {strike:130,call:{iv:16}},
      {strike:140,call:{iv:17}},
    ]);
    expect(data).not.toBeNull();
    const path=smileLineSegments(data!.rows,'callIv',strike=>strike,iv=>iv);
    expect(path).toEqual([
      'M100.00 12.00 L110.00 14.00',
      'M130.00 16.00 L140.00 17.00',
    ]);
    expect(path.every(segment=>!segment.includes('120.00'))).toBe(true);
    expect(smileLineSegments(data!.rows,'putIv',strike=>strike,iv=>iv)).toEqual([]);
  });
});
