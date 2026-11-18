import type {ResearchFeature,ResearchVersion} from './useExperienceOptions';

/**
 * Sterling's capability-level licence inventory. This is a runtime restriction,
 * NOT a substitute for a legal, dependency, market-data or backend audit.
 *
 * Never mark a third-party component "approved" merely because a user changed
 * a browser setting. Permission evidence must exist outside this switch.
 */
export type LicenseOrigin='sterling-original'|'third-party';
export type DistributionStatus='implemented'|'reference-only';
export type LicenseCapability={
  title:string;
  origin:LicenseOrigin;
  distribution:DistributionStatus;
  /** Explicit written permission for incorporation in Sterling. */
  personalIntegrationGrant?:string;
  /** Explicit written permission for commercial incorporation, with reference. */
  commercialIntegrationGrant?:string;
};
export const LICENSE_CAPABILITIES={
  'kite-pcr':{title:'KITE PCR desk',origin:'sterling-original',distribution:'implemented'},
  'sterling-pcr':{title:'Sterling Enhanced expiry PCR',origin:'sterling-original',distribution:'implemented'},
  'kite-oi':{title:'KITE Open Interest',origin:'sterling-original',distribution:'implemented'},
  'sterling-oi':{title:'Sterling Enhanced OI',origin:'sterling-original',distribution:'implemented'},
  'kite-search':{title:'KITE instrument search',origin:'sterling-original',distribution:'implemented'},
  'sterling-fno':{title:'Sterling Enhanced All F&O',origin:'sterling-original',distribution:'implemented'},
  'sterling-chain-studies':{title:'Sterling Chain and OI studies',origin:'sterling-original',distribution:'implemented'},
  'sterling-positioning':{title:'Sterling positioning research',origin:'sterling-original',distribution:'implemented'},
  'sterling-flow':{title:'Sterling futures positioning',origin:'sterling-original',distribution:'implemented'},
  'sterling-native-brokers':{title:'Sterling native broker connections',origin:'sterling-original',distribution:'implemented'},
  // These are catalogue references, NOT installed features. No rights are presumed.
  'reference-option-hub':{title:'MrChartist Option Hub source bundle',origin:'third-party',distribution:'reference-only'},
  'reference-order-flow':{title:'MrChartist Order Flow source bundle',origin:'third-party',distribution:'reference-only'},
  'reference-openalgo':{title:'OpenAlgo broker integration reference',origin:'third-party',distribution:'reference-only'},
} as const satisfies Record<string,LicenseCapability>;

export type LicenseCapabilityId=keyof typeof LICENSE_CAPABILITIES;
export const RESEARCH_LICENSE_IDS:Record<ResearchFeature,Record<ResearchVersion,LicenseCapabilityId>>={
  pcr:{kite:'kite-pcr',enhanced:'sterling-pcr'},
  chain:{kite:'kite-oi',enhanced:'sterling-oi'},
  fno:{kite:'kite-search',enhanced:'sterling-fno'},
};

/** Default-deny unknown, unshipped, unverified and unlicensed third-party code. */
export function permittedByLicensePolicy(capability:LicenseCapability|undefined,commercialUse:boolean):boolean {
  if(!capability||capability.distribution!=='implemented')return false;
  if(capability.origin==='sterling-original')return true;
  // Browser preference is NEVER the source of licence approval.
  return commercialUse
    ? Boolean(capability.commercialIntegrationGrant?.trim())
    : Boolean(capability.personalIntegrationGrant?.trim()||capability.commercialIntegrationGrant?.trim());
}
export function capabilityAllowed(id:string,commercialUse:boolean):boolean {
  if(!Object.prototype.hasOwnProperty.call(LICENSE_CAPABILITIES,id))return false;
  return permittedByLicensePolicy(LICENSE_CAPABILITIES[id as LicenseCapabilityId],commercialUse);
}
export function effectiveLicensedResearchVersion(
  feature:ResearchFeature,requested:ResearchVersion,commercialUse:boolean,
  extendedVersionEnabled=true,
):ResearchVersion|null {
  // Classic Sterling never admits an Enhanced research implementation, even
  // if that implementation was selected before Extended Version was disabled.
  if(!extendedVersionEnabled)return capabilityAllowed(RESEARCH_LICENSE_IDS[feature].kite,commercialUse)?'kite':null;
  if(capabilityAllowed(RESEARCH_LICENSE_IDS[feature][requested],commercialUse))return requested;
  const fallback=requested==='kite'?'enhanced':'kite';
  return capabilityAllowed(RESEARCH_LICENSE_IDS[feature][fallback],commercialUse)?fallback:null;
}
