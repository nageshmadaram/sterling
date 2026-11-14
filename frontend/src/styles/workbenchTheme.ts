import {isStellarPreset, isActiveStellarAppearance} from './stellarTheme';
import {isControlPreset} from './controlTheme';
/** Shared composition with separate, independently selectable visual contracts. */
export const isWorkbenchPreset = (id:string|undefined) => isStellarPreset(id) || isControlPreset(id);
export const isActiveWorkbenchAppearance = (id:string|undefined, base:string) =>
  isActiveStellarAppearance(id,base) || (isControlPreset(id) && (id!.endsWith('-dark') ? base === 'dark' || base === 'grey' : base === 'light'));
