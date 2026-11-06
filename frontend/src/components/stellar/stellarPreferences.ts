import {create} from 'zustand';

const KEY = 'sterling.stellar.workspace.v1';
export const WORKBENCH_VIEWS = ['overview', 'watchlist', 'signals', 'terminal', 'replay'] as const;
export type WorkbenchView = typeof WORKBENCH_VIEWS[number];
type Preferences = {
  collapsed: boolean;
  density: 'compact' | 'comfortable';
  research: boolean;
  researchTab: 'watchlist' | 'signals';
  terminal: boolean;
  view: WorkbenchView;
};
const defaults: Preferences = {collapsed: false, density: 'comfortable', research: true, researchTab: 'signals', terminal: false, view: 'overview'};
function read(): Preferences {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '{}');
    return {
      collapsed: raw.collapsed === true,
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
      const {collapsed, density, research, researchTab, terminal} = next;
      localStorage.setItem(KEY, JSON.stringify({collapsed, density, research, researchTab, terminal}));
    } catch { /* A blocked preference store must not prevent navigation. */ }
    return next;
  }),
}));
