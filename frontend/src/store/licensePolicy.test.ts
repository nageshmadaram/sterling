import {describe,expect,it} from 'vitest';
import {
  LICENSE_CAPABILITIES,capabilityAllowed,
  permittedByLicensePolicy,type LicenseCapability,
} from './licensePolicy';

describe('Commercial Use licence eligibility (default deny)',()=>{
  it('keeps independently authored Sterling research in both modes',()=>{
    for(const mode of [false,true]){
      for(const id of ['kite-pcr','sterling-pcr','kite-oi','sterling-oi','kite-search','sterling-fno','sterling-flow']){
        expect(capabilityAllowed(id,mode)).toBe(true);
      }
    }
  });
  it('does not install or unlock the restricted reference repositories',()=>{
    for(const mode of [false,true]){
      expect(capabilityAllowed('reference-option-hub',mode)).toBe(false);
      expect(capabilityAllowed('reference-order-flow',mode)).toBe(false);
      expect(capabilityAllowed('reference-openalgo',mode)).toBe(false);
      expect(capabilityAllowed('sterling-native-brokers',mode)).toBe(true);
      expect(capabilityAllowed('unknown-new-feature',mode)).toBe(false);
      expect(capabilityAllowed('__proto__',mode)).toBe(false);
    }
    expect(LICENSE_CAPABILITIES['reference-option-hub'].distribution).toBe('reference-only');
    expect(LICENSE_CAPABILITIES['reference-order-flow'].distribution).toBe('reference-only');
  });
  it('enforces an explicit integration grant AND commercial authorization',()=>{
    const sample:LicenseCapability={
      title:'Hypothetical approved personal-only integration',
      origin:'third-party',distribution:'implemented',personalIntegrationGrant:'written-personal-grant',
    };
    expect(permittedByLicensePolicy(sample,false)).toBe(true);
    expect(permittedByLicensePolicy(sample,true)).toBe(false);
    expect(permittedByLicensePolicy({...sample,commercialIntegrationGrant:'written-commercial-grant'},true)).toBe(true);
    expect(permittedByLicensePolicy({...sample,personalIntegrationGrant:''},false)).toBe(false);
    expect(permittedByLicensePolicy({...sample,distribution:'reference-only'},false)).toBe(false);
    expect(permittedByLicensePolicy({...sample,distribution:'reference-only',commercialIntegrationGrant:'written-commercial-grant'},true)).toBe(false);
    expect(permittedByLicensePolicy(undefined,true)).toBe(false);
  });

});
