import {DEFAULT_DESKTOP_BOOKMARKS} from '../../store/useExperienceOptions';

/** Reuse the existing icon-and-label rendering; this function selects only the
 * ordered destinations, without changing how their buttons are styled or routed.
 * The saved desktop list is deliberately independent of mobile bottom-bar state.
 */
export function groupPrimaryNavigation<T extends {id: string}>(
  items: readonly T[],
  bookmarkIds: readonly string[]=DEFAULT_DESKTOP_BOOKMARKS,
): {primary:T[];overflow:T[]} {
  const byId=new Map<string,T>(items.map(item=>[item.id,item] as const));
  const primary=bookmarkIds
    .map(id=>byId.get(id))
    .filter((item):item is T=>item!==undefined);
  const selected=new Set(primary.map(item=>item.id));
  return {primary,overflow:items.filter(item=>!selected.has(item.id))};
}
