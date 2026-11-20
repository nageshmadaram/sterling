/** Portable visual layout only. No account data, drafts, orders or transient navigation. */
export type WorkbenchPreferences = {
 collapsed:boolean;controlGroups:Record<string,boolean>;
 expandedGroups:Record<'Trading'|'Research'|'System',boolean>;
 density:'compact'|'comfortable';research:boolean;researchTab:'watchlist'|'signals';terminal:boolean;
};
export const WORKBENCH_LEGACY_KEY='sterling.stellar.workspace.v1';
export const WORKBENCH_LEGACY_OWNER_KEY='sterling.stellar.workspace.migration-owner.v1';
export function normalizeWorkbenchPreferences(value:unknown):WorkbenchPreferences {
 const r=value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:{};
 const groups=r.expandedGroups&&typeof r.expandedGroups==='object'?r.expandedGroups as Record<string,unknown>:{};
 const control=r.controlGroups&&typeof r.controlGroups==='object'?r.controlGroups as Record<string,unknown>:{};
 const bool=(v:unknown,fallback:boolean)=>typeof v==='boolean'?v:fallback;
 return {
  collapsed:r.collapsed===true,
  controlGroups:Object.fromEntries(['Home','Trading','Research','Echo','Space','Work & Delivery','Administration','Your shortcuts'].map(group=>[group,bool(control[group],group==='Home'?true:group==='Work & Delivery'?bool(groups.System,false):bool(groups[group],false))])),
  expandedGroups:{Trading:bool(groups.Trading,false),Research:bool(groups.Research,false),System:bool(groups.System,false)},
  density:r.density==='compact'?'compact':'comfortable',research:bool(r.research,true),
  researchTab:r.researchTab==='watchlist'?'watchlist':'signals',terminal:r.terminal===true,
 };
}
export function readLegacyWorkbench():WorkbenchPreferences {
 try{return normalizeWorkbenchPreferences(JSON.parse(localStorage.getItem(WORKBENCH_LEGACY_KEY)||'{}'));}
 catch{return normalizeWorkbenchPreferences(null);}
}
