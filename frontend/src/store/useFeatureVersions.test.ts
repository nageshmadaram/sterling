import {describe,expect,it} from 'vitest';
import {normalizeExperienceOptions} from './useExperienceOptions';
describe('PCR-only version preference',()=>{
 it('defaults to original PCR and accepts only the explicit extended choice',()=>{
  expect(normalizeExperienceOptions({}).pcrVersion).toBe('default');
  expect(normalizeExperienceOptions({pcrVersion:'extended'}).pcrVersion).toBe('extended');
  expect(normalizeExperienceOptions({pcrVersion:'invalid'}).pcrVersion).toBe('default');
 });
 it('discards obsolete global and per-feature preferences',()=>{
  const result=normalizeExperienceOptions({featureVersions:{pcr:'enhanced',chain:'enhanced'},extendedVersionEnabled:true,commercialUseEnabled:true,pcrVersion:'extended'});
  expect(result.pcrVersion).toBe('extended');
  for(const key of ['featureVersions','extendedVersionEnabled','commercialUseEnabled'])expect(result).not.toHaveProperty(key);
 });
});
