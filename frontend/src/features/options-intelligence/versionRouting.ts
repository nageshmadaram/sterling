import type {FeatureVersions,ResearchVersion} from '../../store/useExperienceOptions';

/**
 * One explicitly selected version per surface.
 * PCR is independent from chain/OI: selecting Enhanced PCR must never be
 * overridden by a KITE chain preference.
 *
 * The order-capable KITE option-chain ticket does not use this router. Trading
 * features and controls are never swapped through a research view preference.
 */
export type ResearchSurface = 'pcr'|'chain-oi'|'instrument-oi';
export function effectiveResearchVersion(surface:ResearchSurface, versions:FeatureVersions):ResearchVersion {
  if(surface==='pcr') return versions.pcr;
  return versions.chain;
}
