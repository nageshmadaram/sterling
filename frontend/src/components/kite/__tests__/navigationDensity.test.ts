import { describe, expect, it } from 'vitest';
import { groupPrimaryNavigation } from '../navigationDensity';

describe('compact workspace navigation', () => {
  it('preserves the operator-customized order, without hiding destinations', () => {
    const choices = [
      {id:'journal'}, {id:'positions'}, {id:'dashboard'},
      {id:'connect'}, {id:'orders'}, {id:'pcr'}, {id:'help'},
    ];
    const { primary, overflow } = groupPrimaryNavigation(choices);
    expect(primary.map(x=>x.id)).toEqual(['positions','dashboard','pcr','orders']);
    expect(overflow.map(x=>x.id)).toEqual(['journal','connect','help']);
    expect([...primary, ...overflow]).toHaveLength(choices.length);
  });
  it('honors a custom bookmark order without mutating the source navigation', () => {
    const items=[{id:'pcr'},{id:'dashboard'},{id:'orders'},{id:'positions'}];
    const result=groupPrimaryNavigation(items,['orders','pcr']);
    expect(result.primary.map(x=>x.id)).toEqual(['orders','pcr']);
    expect(result.overflow.map(x=>x.id)).toEqual(['dashboard','positions']);
    expect(items[0].id).toBe('pcr');
  });
  it('does not create a second menu for a filtered all-primary navigation', () => {
    expect(groupPrimaryNavigation([{id:'dashboard'}, {id:'orders'}]).overflow).toEqual([]);
  });
});
