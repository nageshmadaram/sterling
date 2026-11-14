import {describe,expect,it} from 'vitest';
import {effectiveResearchVersion} from './versionRouting';
import type {FeatureVersions} from '../../store/useExperienceOptions';

describe('independent research view selection',()=>{
  const versions:FeatureVersions={pcr:'enhanced',chain:'kite',fno:'enhanced'};
  it('Enhanced PCR remains enhanced even while KITE OI is selected',()=>{
    expect(effectiveResearchVersion('pcr',versions)).toBe('enhanced');
    expect(effectiveResearchVersion('chain-oi',versions)).toBe('kite');
    expect(effectiveResearchVersion('instrument-oi',versions)).toBe('kite');
  });
  it('KITE PCR remains KITE even while the chain uses Enhanced',()=>{
    const alternative:FeatureVersions={pcr:'kite',chain:'enhanced',fno:'kite'};
    expect(effectiveResearchVersion('pcr',alternative)).toBe('kite');
    expect(effectiveResearchVersion('chain-oi',alternative)).toBe('enhanced');
    expect(effectiveResearchVersion('instrument-oi',alternative)).toBe('enhanced');
  });
});
