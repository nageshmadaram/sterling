import {describe,expect,it} from 'vitest';
import {PAYOFF_TEMPLATES,payoffTemplateLegs} from './payoffTemplates';

describe('Sterling original no-quote leg pattern library',()=>{
  it('offers six distinct descriptions with one to sixteen explicit option legs',()=>{
    const ids=PAYOFF_TEMPLATES.map(item=>item.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toHaveLength(6);
    for(const entry of PAYOFF_TEMPLATES){
      expect(entry.label.length).toBeGreaterThan(0);
      expect(entry.description.length).toBeGreaterThan(0);
      expect(entry.legs.length).toBeGreaterThanOrEqual(2);
      expect(entry.legs.length).toBeLessThanOrEqual(16);
      expect(entry.legs.every(leg=>['call','put'].includes(leg.right))).toBe(true);
      expect(entry.legs.every(leg=>['long','short'].includes(leg.side))).toBe(true);
    }
  });
  it('does not return any invented financial quantities, contract identifiers or prices',()=>{
    for(const {id} of PAYOFF_TEMPLATES){
      const legs=payoffTemplateLegs(id);
      expect(legs).not.toBeNull();
      for(const leg of legs!){
        expect(Object.keys(leg).sort()).toEqual(['right','side']);
        expect('strike' in leg).toBe(false);
        expect('premiumPerUnit' in leg).toBe(false);
        expect('unitsPerContract' in leg).toBe(false);
        expect('entryFeeInr' in leg).toBe(false);
      }
    }
  });
  it('detaches every generated scaffold and rejects unknown patterns',()=>{
    const first=payoffTemplateLegs('long-straddle')!;
    first[0].side='short';
    const second=payoffTemplateLegs('long-straddle')!;
    expect(second[0].side).toBe('long');
    expect(payoffTemplateLegs('not-a-template')).toBeNull();
  });
});
