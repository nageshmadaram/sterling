import {describe,expect,it} from 'vitest';
import {projectFlowQuadrants} from './quadrantModel';

describe('Sterling-original futures positioning quadrant projection',()=>{
  const sample=[
    {key:'NFO:A',name:'A',pricePct:2,oiPct:8,state:'long build-up'},
    {key:'NFO:B',name:'B',pricePct:-3,oiPct:6,state:'short build-up'},
    {key:'NFO:C',name:'C',pricePct:4,oiPct:-4,state:'short covering'},
    {key:'NFO:D',name:'D',pricePct:-2,oiPct:-8,state:'long unwinding'},
  ];
  it('preserves direction and maps values to four quadrants',()=>{
    const projected=projectFlowQuadrants(sample);
    expect(projected.points).toHaveLength(4);
    const [a,b,c,d]=projected.points;
    expect(a.x).toBeGreaterThan(320);expect(a.y).toBeLessThan(170);
    expect(b.x).toBeLessThan(320);expect(b.y).toBeLessThan(170);
    expect(c.x).toBeGreaterThan(320);expect(c.y).toBeGreaterThan(170);
    expect(d.x).toBeLessThan(320);expect(d.y).toBeGreaterThan(170);
    expect(projected.priceScale).toBe(4);
    expect(projected.oiScale).toBe(8);
  });
  it('excludes records without finite OI changes rather than plotting placeholders',()=>{
    const got=projectFlowQuadrants([
      {key:'NFO:MISSING',name:'Missing',pricePct:10,oiPct:null,state:'indeterminate'},
      {key:'NFO:BAD',name:'Bad',pricePct:Infinity,oiPct:2,state:'indeterminate'},
      {key:'NFO:VALID',name:'Valid',pricePct:0,oiPct:0,state:'indeterminate'},
    ]);
    expect(got.points.map(item=>item.key)).toEqual(['NFO:VALID']);
    expect(got.points[0]).toMatchObject({x:320,y:170,pricePct:0,oiPct:0});
    expect(got.priceScale).toBe(0.1);
    expect(got.oiScale).toBe(0.1);
  });
  it('never mutates observed snapshots',()=>{
    const original=sample.map(row=>({...row}));
    projectFlowQuadrants(sample);
    expect(sample).toEqual(original);
  });
});
