import type {FeatureVersions,ResearchVersion} from '../../store/useExperienceOptions';
import {effectiveLicensedResearchVersion} from '../../store/licensePolicy';

/**
 * One explicitly selected version per surface.
 * PCR is independent from chain/OI: selecting Enhanced PCR must never be
 * overridden by a KITE chain preference.
 *
 * The order-capable KITE option-chain ticket does not use this router. Trading
 * features and controls are never swapped through a research view preference.
 */
export type ResearchSurface = 'pcr'|'chain-oi'|'instrument-oi';
export function effectiveResearchVersion(
  surface:ResearchSurface, versions:FeatureVersions, commercialUse=false, extendedVersionEnabled=true,
):ResearchVersion|null {
  if(surface==='pcr')return effectiveLicensedResearchVersion('pcr',versions.pcr,commercialUse,extendedVersionEnabled);
  return effectiveLicensedResearchVersion('chain',versions.chain,commercialUse,extendedVersionEnabled);
}
