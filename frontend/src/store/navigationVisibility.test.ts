import {describe, expect, it} from 'vitest';
import {
  NAV_OPTIONS,
  canOpenKiteNavigation,
  normalizeExperienceOptions,
  orderedNavigation,
} from './useExperienceOptions';

describe('navigation shortcut visibility versus destination eligibility', () => {
  it('keeps user-hidden destinations eligible for authorized drawer and deep-link routing', () => {
    const options=normalizeExperienceOptions({navHidden:['pcr','orders']});
    expect(canOpenKiteNavigation('pcr',options)).toBe(true);
    expect(canOpenKiteNavigation('orders',options)).toBe(true);
    expect(canOpenKiteNavigation('does-not-exist',options)).toBe(false);
  });

  it('preserves existing shortcut-rail hiding and the configured order', () => {
    const options=normalizeExperienceOptions({
      navHidden:['pcr','orders'],
      navOrder:['positions','dashboard','pcr','orders','holdings'],
    });
    const shortcuts=orderedNavigation(
      NAV_OPTIONS.map(([id])=>({id})),options,
    ).map(item=>item.id);
    expect(shortcuts).not.toContain('pcr');
    expect(shortcuts).not.toContain('orders');
    expect(shortcuts.indexOf('positions')).toBeLessThan(shortcuts.indexOf('dashboard'));
    expect(shortcuts).toContain('holdings');
  });

  it('does not bypass the Extended Version feature gate', () => {
    const classic=normalizeExperienceOptions({navHidden:['options-intelligence']});
    expect(canOpenKiteNavigation('options-intelligence',classic)).toBe(false);
    const extended=normalizeExperienceOptions({
      navHidden:['options-intelligence'],extendedVersionEnabled:true,
    });
    expect(canOpenKiteNavigation('options-intelligence',extended)).toBe(true);
    expect(orderedNavigation([{id:'options-intelligence'}],extended)).toEqual([]);
  });
});
