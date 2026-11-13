import {create} from 'zustand';
import type {StellarNavGroup} from './stellarNavigation';

const KEY = 'sterling.stellar.workspace.v1';
export const WORKBENCH_VIEWS = ['overview', 'watchlist', 'signals', 'terminal', 'replay'] as const;
export type WorkbenchView = typeof WORKBENCH_VIEWS[number];
type Preferences = {
  collapsed: boolean;
  controlGroups: Record<string,boolean>;
  expandedGroups: Record<StellarNavGroup,boolean>;
  density: 'compact' | 'comfortable';
  research: boolean;
  researchTab: 'watchlist' | 'signals';
  terminal: boolean;
  view: WorkbenchView;
};
const defaults: Preferences = {controlGroups:{Trading:true,Research:true,'Work & Delivery':false},collapsed: false, expandedGroups:{Trading:true,Research:true,System:false}, density: 'comfortable', research: true, researchTab: 'signals', terminal: false, view: 'overview'};
function read(): Preferences {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '{}');
    return {
      collapsed: raw.collapsed === true,
      // Derived migration keeps the original Stellar preference untouched and is idempotent.
      controlGroups: Object.fromEntries(['Home','Trading','Research','Echo','Space','Work & Delivery','Administration'].map(group=>[group,
        typeof raw.controlGroups?.[group]==='boolean'?raw.controlGroups[group]:group==='Work & Delivery'?raw.expandedGroups?.System!==false:raw.expandedGroups?.[group]!==false])),
      expandedGroups: {
        Trading: typeof raw.expandedGroups?.Trading === 'boolean' ? raw.expandedGroups.Trading : true,
        Research: typeof raw.expandedGroups?.Research === 'boolean' ? raw.expandedGroups.Research : true,
        System: typeof raw.expandedGroups?.System === 'boolean' ? raw.expandedGroups.System : false,
      },
      density: raw.density === 'compact' ? 'compact' : 'comfortable',
      research: typeof raw.research === 'boolean' ? raw.research : true,
      researchTab: raw.researchTab === 'watchlist' ? 'watchlist' : 'signals',
      terminal: raw.terminal === true,
      // A worklist is transient navigation; a reload starts on the saved KITE module.
      view: 'overview',
    };
  } catch { return {...defaults}; }
}
export const useStellarPreferences = create<Preferences & {update: (patch: Partial<Preferences>) => void}>(set => ({
  ...read(),
  update: patch => set(previous => {
    const next = {...previous, ...patch};
    try {
      const {collapsed, controlGroups, expandedGroups, density, research, researchTab, terminal} = next;
      localStorage.setItem(KEY, JSON.stringify({collapsed, controlGroups, expandedGroups, density, research, researchTab, terminal}));
    } catch { /* A blocked preference store must not prevent navigation. */ }
    return next;
  }),
}));
