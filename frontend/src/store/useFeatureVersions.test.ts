import {describe,expect,it} from 'vitest';
import {
 DEFAULT_FEATURE_VERSIONS,normalizeExperienceOptions,
 normalizeFeatureVersions,
} from './useExperienceOptions';

describe('per-feature KITE / Sterling Enhanced choice normalization',()=>{
  it('preserves the existing KITE PCR default while the two new research views remain enhanced',()=>{
    expect(normalizeFeatureVersions(undefined)).toEqual(DEFAULT_FEATURE_VERSIONS);
    expect(normalizeExperienceOptions({}).featureVersions).toEqual({
      pcr:'kite',chain:'enhanced',fno:'enhanced'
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
    expect(updated.featureVersions.chain).toBe('enhanced');
  });
});
