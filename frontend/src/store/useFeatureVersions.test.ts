import {describe,expect,it} from 'vitest';
import {
 DEFAULT_FEATURE_VERSIONS,normalizeExperienceOptions,
 normalizeFeatureVersions,orderedNavigation,canOpenKiteNavigation,
} from './useExperienceOptions';
import {effectiveLicensedResearchVersion} from './licensePolicy';

describe('per-feature KITE / Sterling Enhanced choice normalization',()=>{
  it('preserves the existing KITE PCR default while the two new research views remain enhanced',()=>{
    expect(normalizeFeatureVersions(undefined)).toEqual(DEFAULT_FEATURE_VERSIONS);
    expect(normalizeExperienceOptions({}).featureVersions).toEqual({
      pcr:'kite',chain:'kite',fno:'enhanced'
    });
  });
  it('allows independent feature choices, including restoring original KITE without modifying other features',()=>{
    const selected=normalizeExperienceOptions({
      featureVersions:{pcr:'enhanced',chain:'kite',fno:'kite'},
    });
    expect(selected.featureVersions).toEqual({pcr:'enhanced',chain:'kite',fno:'kite'});
    const next=normalizeExperienceOptions({...selected,featureVersions:{...selected.featureVersions,pcr:'kite'}});
    expect(next.featureVersions).toEqual({pcr:'kite',chain:'kite',fno:'kite'});
  });
  it('keeps Extended OFF by default while retaining stored commercial and version preferences',()=>{
    const classic=normalizeExperienceOptions({commercialUseEnabled:true,
      featureVersions:{pcr:'enhanced',chain:'enhanced',fno:'enhanced'}});
    expect(classic.extendedVersionEnabled).toBe(false);
    expect(classic.commercialUseEnabled).toBe(true);
    expect(effectiveLicensedResearchVersion('pcr',classic.featureVersions.pcr,true,classic.extendedVersionEnabled)).toBe('kite');
    expect(effectiveLicensedResearchVersion('chain',classic.featureVersions.chain,true,classic.extendedVersionEnabled)).toBe('kite');
    expect(effectiveLicensedResearchVersion('fno',classic.featureVersions.fno,true,classic.extendedVersionEnabled)).toBe('kite');
    expect(canOpenKiteNavigation('options-intelligence',classic)).toBe(false);
    expect(orderedNavigation([{id:'dashboard'},{id:'options-intelligence'},{id:'connect'}],classic))
      .toEqual([{id:'dashboard'},{id:'connect'}]);
    const extended=normalizeExperienceOptions({...classic,extendedVersionEnabled:true});
    expect(extended.commercialUseEnabled).toBe(true);
    expect(extended.featureVersions).toEqual(classic.featureVersions);
    expect(canOpenKiteNavigation('options-intelligence',extended)).toBe(true);
    expect(effectiveLicensedResearchVersion('pcr',extended.featureVersions.pcr,true,extended.extendedVersionEnabled)).toBe('enhanced');
  });
  it('rejects unrecognized providers and prototype-shaped saved values',()=>{
    expect(normalizeFeatureVersions({pcr:'repo',chain:'Dhan',fno:'unauthorized'})).toEqual(DEFAULT_FEATURE_VERSIONS);
    expect(normalizeFeatureVersions(['kite','enhanced'])).toEqual(DEFAULT_FEATURE_VERSIONS);
    expect(normalizeFeatureVersions(null)).toEqual(DEFAULT_FEATURE_VERSIONS);
    expect(normalizeFeatureVersions({pcr:0,chain:{},fno:true})).toEqual(DEFAULT_FEATURE_VERSIONS);
  });
  it('does not alter navigation, broker, or unrelated appearance settings',()=>{
    const updated=normalizeExperienceOptions({
      navHidden:['astro'],pcrMetric:'volume',
      featureVersions:{pcr:'enhanced'},
    });
    expect(updated.navHidden).toContain('astro');
    expect(updated.pcrMetric).toBe('volume');
    expect(updated.featureVersions.chain).toBe('kite');
  });
});
