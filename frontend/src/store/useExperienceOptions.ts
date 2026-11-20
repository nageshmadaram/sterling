import { create } from 'zustand';

export const EXPERIENCE_KEY = 'sterling.experience.options.v1';
export const NAV_OPTIONS = [
  ['dashboard','Dashboard'], ['astro','Astrology'], ['pcr','PCR'],
  ['orders','Orders'], ['holdings','Holdings'], ['positions','Positions'],
  ['more','Markets'], ['data','Data'],
  ['backtest','Backtest'], ['options-intelligence','Options Intelligence'], ['connect','Settings'], ['help','Help'], ['changelog','Release notes'], ['todo','To-do'], ['pr-report','Releases'], ['release-tracker','Release Tracker'],
] as const;
/** Mobile bottom-bar navigation, independent of the desktop Activity Rail. */
export const MOBILE_BAR_ITEMS = [
  ['dashboard','Home'],['signals','Signals'],['watchlist','Watchlist'],
  ['terminal','Terminal'],['replay','Replay'],['orders','Orders'],
  ['positions','Positions'],['holdings','Holdings'],['pcr','PCR'],['options-intelligence','Options'],
  ['backtest','Backtest'],['data','Data'],['more','More'],['astro','Astrology'],
  ['connect','Settings'],['help','Help'],
] as const;
export type MobileBarId = typeof MOBILE_BAR_ITEMS[number][0];
/** Independent of mobileBarOrder, navOrder and navHidden. */
export const DEFAULT_DESKTOP_BOOKMARKS: readonly string[] = ['positions','dashboard','pcr','orders','holdings'];
/** Left-drawer pinned shortcuts: separate from desktop bookmarks and mobile footer. */
export const DEFAULT_PINNED_NAVIGATION: readonly string[] = ['positions','dashboard','pcr','orders','holdings'];
export const DEFAULT_MOBILE_BAR_VISIBLE: readonly MobileBarId[] = ['dashboard','signals','watchlist'];

/** Original Sterling-KITE and independently developed research implementations.
 * Exactly one version is active per feature; data-source and execution authority
 * never change as a consequence of this display-only preference.
 */
export type ResearchVersion = 'kite'|'enhanced';
export type ResearchFeature = 'pcr'|'fno'|'chain';
export type FeatureVersions = Record<ResearchFeature,ResearchVersion>;
export const DEFAULT_FEATURE_VERSIONS: FeatureVersions = {
  pcr:'kite', // historical PcrPane stays the default
  fno:'enhanced', // All F&O has no functionally equivalent historical KITE roster
  chain:'kite', // preserve historical KITE instrument OI by default; Enhanced is opt-in
};
export function normalizeFeatureVersions(input:unknown):FeatureVersions {
  const raw = input && typeof input==='object' && !Array.isArray(input) ?
    input as Record<string,unknown> : {};
  return {
    pcr:raw.pcr==='enhanced'?'enhanced':'kite',
    fno:raw.fno==='kite'?'kite':'enhanced',
    chain:raw.chain==='enhanced'?'enhanced':'kite',
  };
}
export type TickerContent = 'graph'|'pcr'|'both'|'badge'|'detail'|'price';
export type SpectrumProduct = 'kite'|'simulation'|'tv'|'radio';
export type SpectrumLayout = 'cycle'|'separate';
export type SpectrumHome = SpectrumProduct;
export type SpectrumVisible = Record<SpectrumProduct, boolean>;
export const SPECTRUM_ORDER: readonly SpectrumProduct[] = ['kite','simulation','tv','radio'];
export type ExperienceOptions = {
  navOrder: string[];
  navHidden: string[];
  /** Ordered shortcuts in the existing desktop horizontal icon-and-label row. */
  desktopBookmarks: string[];
  pinnedNavigation: string[];
  mobileBarOrder: MobileBarId[];
  mobileBarHidden: MobileBarId[];
  /** Right-anchored Live P&L readout, independent of navigation ordering. */
  mobilePnlVisible: boolean;
  tickerLayout: 'classic'|'mobile';
  tickerContent: TickerContent;
  pcrMetric: 'oi'|'volume'|'changeOi';
  pcrTimestamp: boolean;
  pcrRatio: boolean;
  featureVersions: FeatureVersions;
  /** Opt-in additive research layer; false preserves existing Sterling UI and flows. */
  extendedVersionEnabled: boolean;
  /** Intended commercial-use mode restricts licence-ineligible components; never a licence grant. */
  commercialUseEnabled: boolean;
  /** cycle = one toggle through enabled destinations; separate = side-by-side buttons. */
  spectrumLayout: SpectrumLayout;
  spectrumVisible: SpectrumVisible;
  spectrumOrder: SpectrumProduct[];
  /** Target used on startup and for either Home control. */
  spectrumHome: SpectrumHome;
  tvLabel: string;
  radioLabel: string;
};

export const DEFAULT_EXPERIENCE_OPTIONS: ExperienceOptions = {
  navOrder: NAV_OPTIONS.map(n => n[0]), navHidden: [],
  desktopBookmarks: [...DEFAULT_DESKTOP_BOOKMARKS],
  pinnedNavigation: [...DEFAULT_PINNED_NAVIGATION],
  mobileBarOrder: MOBILE_BAR_ITEMS.map(([id])=>id),
  mobileBarHidden: MOBILE_BAR_ITEMS.map(([id])=>id).filter(id=>!DEFAULT_MOBILE_BAR_VISIBLE.includes(id)),
  mobilePnlVisible: false,
  tickerLayout: 'classic', tickerContent: 'graph',
  pcrMetric: 'oi', pcrTimestamp: true, pcrRatio: true,
  featureVersions: {...DEFAULT_FEATURE_VERSIONS},
  extendedVersionEnabled: false,
  commercialUseEnabled: false,
  spectrumLayout: 'cycle',
  spectrumVisible: { kite: true, simulation: true, tv: true, radio: true },
  spectrumOrder: [...SPECTRUM_ORDER],
  spectrumHome: 'kite',
  tvLabel: 'TV',
  radioLabel: 'Radio',
};
const has = (value: unknown, values: readonly string[]): value is string =>
  typeof value === 'string' && values.includes(value);
const cleanTvLabel = (input: unknown): string => {
  if (typeof input !== 'string') return 'TV';
  // No markup/control/bidi override or invisible-only labels in navigation.
  const label = input.replace(/[<>\\\"'\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, '')
    .replace(/\s+/g, ' ').trim().slice(0, 24).trim();
  return label || 'TV';
};

export function normalizeExperienceOptions(input: unknown): ExperienceOptions {
  const raw: Record<string, unknown> = input && typeof input === 'object' && !Array.isArray(input)
    ? input as Record<string, unknown> : {};
  const ids = NAV_OPTIONS.map(n => n[0]) as string[];
  const navOrder: string[] = [
    ...new Set<string>([
      ...(Array.isArray(raw.navOrder)
        ? raw.navOrder.filter((x: unknown): x is string => has(x, ids)) : []),
      ...ids,
    ]),
  ];
  // Always keep Changelog next to Help, including for older users who have
  // customized or saved their navigation order before this release.
  const changelogIndex=navOrder.indexOf('changelog');
  if(changelogIndex>=0)navOrder.splice(changelogIndex,1);
  navOrder.splice(navOrder.indexOf('help')+1,0,'changelog');
  // To-do sits right after Release notes: what shipped, then what is planned.
  const todoIndex=navOrder.indexOf('todo');
  if(todoIndex>=0)navOrder.splice(todoIndex,1);
  navOrder.splice(navOrder.indexOf('changelog')+1,0,'todo');
  // A saved custom order from an older release must not bury the report.
  const reportIndex=navOrder.indexOf('pr-report');
  if(reportIndex>=0)navOrder.splice(reportIndex,1);
  navOrder.splice(navOrder.indexOf('todo')+1,0,'pr-report');
  const trackerIndex=navOrder.indexOf('release-tracker');
  if(trackerIndex>=0)navOrder.splice(trackerIndex,1);
  navOrder.splice(navOrder.indexOf('pr-report')+1,0,'release-tracker');
  const navHidden: string[] = Array.isArray(raw.navHidden)
    ? [...new Set<string>(raw.navHidden.filter((x: unknown): x is string =>
      has(x, ids) && !['connect','help','changelog','todo','pr-report','release-tracker'].includes(x)))]
    : [];
  // Preserve legacy users' desktop defaults and explicit empty/custom selections.
  // Invalid and duplicate entries never reach rendered route controls.
  const desktopBookmarks: string[]=Array.isArray(raw.desktopBookmarks)
    ? [...new Set<string>(raw.desktopBookmarks.filter((id:unknown):id is string=>has(id,ids)))]
    : [...DEFAULT_DESKTOP_BOOKMARKS];
  const pinnedNavigation: string[]=Array.isArray(raw.pinnedNavigation)
    ? [...new Set<string>(raw.pinnedNavigation.filter((id:unknown):id is string=>has(id,ids)))]
    : [...DEFAULT_PINNED_NAVIGATION];
  const mobileIds=MOBILE_BAR_ITEMS.map(([id])=>id);
  const mobileBarOrder = [
    ...new Set<MobileBarId>([
      ...(Array.isArray(raw.mobileBarOrder)
        ? raw.mobileBarOrder.filter((id:unknown):id is MobileBarId=>has(id,mobileIds)):[]),
      ...mobileIds,
    ]),
  ];
  const mobileBarHidden = Array.isArray(raw.mobileBarHidden)
    ? [...new Set<MobileBarId>(raw.mobileBarHidden.filter((id:unknown):id is MobileBarId=>has(id,mobileIds)))]
    : mobileIds.filter(id=>!DEFAULT_MOBILE_BAR_VISIBLE.includes(id));
  // Never strand a user with an empty bottom bar. The footer toggle stays
  // reachable independently, but Home remains a safe recovery destination.
  if(mobileBarHidden.length===mobileIds.length)mobileBarHidden.splice(mobileBarHidden.indexOf('dashboard'),1);
  const selected = raw.spectrumVisible && typeof raw.spectrumVisible === 'object'
    ? raw.spectrumVisible as Record<string, unknown> : {};
  const spectrumVisible: SpectrumVisible = {
    kite: selected.kite !== false,
    simulation: selected.simulation !== false,
    tv: selected.tv !== false,
    radio: selected.radio !== false,
  };
  // Keep at least one selected destination. Home independently restores KITE
  // even when its Spectrum navigation button is hidden.
  if (!SPECTRUM_ORDER.some(key => spectrumVisible[key])) spectrumVisible.kite = true;
  const order: SpectrumProduct[] = [
    ...new Set<SpectrumProduct>([
      ...(Array.isArray(raw.spectrumOrder)
        ? raw.spectrumOrder.filter((x: unknown): x is SpectrumProduct =>
          has(x, SPECTRUM_ORDER)) : []),
      ...SPECTRUM_ORDER,
    ]),
  ];
  // Default Home must remain one of the enabled Spectrum destinations.
  // Older saved settings can still say KITE after the user hides KITE;
  // migrate them to the first selected destination in their chosen order.
  const requestedHome: SpectrumProduct = has(raw.spectrumHome, SPECTRUM_ORDER)
    ? raw.spectrumHome as SpectrumProduct : 'kite';
  const spectrumHome = spectrumVisible[requestedHome]
    ? requestedHome
    : order.find(product => spectrumVisible[product]) ?? 'kite';
  return {
    navOrder, navHidden, desktopBookmarks, pinnedNavigation, mobileBarOrder, mobileBarHidden,
    mobilePnlVisible: raw.mobilePnlVisible === true,
    tickerLayout: raw.tickerLayout === 'mobile' ? 'mobile' : 'classic',
    tickerContent: has(raw.tickerContent, ['graph','pcr','both','badge','detail','price'])
      ? raw.tickerContent as TickerContent : 'graph',
    pcrMetric: has(raw.pcrMetric, ['oi','volume','changeOi'])
      ? raw.pcrMetric as ExperienceOptions['pcrMetric'] : 'oi',
    pcrTimestamp: raw.pcrTimestamp !== false,
    pcrRatio: raw.pcrRatio !== false,
    featureVersions: normalizeFeatureVersions(raw.featureVersions),
    extendedVersionEnabled: raw.extendedVersionEnabled === true,
    commercialUseEnabled: raw.commercialUseEnabled === true,
    spectrumLayout: raw.spectrumLayout === 'separate' ? 'separate' : 'cycle',
    spectrumVisible, spectrumOrder: order,
    spectrumHome,
    tvLabel: cleanTvLabel(raw.tvLabel),
    radioLabel: raw.radioLabel == null ? 'Radio' : cleanTvLabel(raw.radioLabel).replace(/^TV$/, 'Radio'),
  };
}

export function readExperienceOptions(): ExperienceOptions {
  try {
    return normalizeExperienceOptions(JSON.parse(localStorage.getItem(EXPERIENCE_KEY) ?? '{}'));
  } catch {
    return normalizeExperienceOptions({});
  }
}
export const useExperienceOptions = create<{
  options: ExperienceOptions;
  update: (patch: Partial<ExperienceOptions>) => void;
}>(set => ({
  options: readExperienceOptions(),
  update: patch => set(state => {
    const options = normalizeExperienceOptions({ ...state.options, ...patch });
    try { localStorage.setItem(EXPERIENCE_KEY, JSON.stringify(options)); }
    catch { /* settings still apply this session if browser storage is blocked */ }
    return { options };
  }),
}));
/** Extended-only destinations are not exposed in Classic Sterling.
 * Keep saved ordering and version choices intact so re-enabling restores them.
 * This is a UI gate, not a backend authorization boundary.
 */
export const EXTENDED_NAV_DESTINATIONS:readonly string[]=['options-intelligence'];
/** UI feature eligibility only, not backend authorization. A user-hidden shortcut
 * must remain accessible through an authorized drawer, search or deep link.
 * Presentation surfaces apply navHidden separately when displaying shortcuts.
 */
export function canOpenKiteNavigation(id:string,options:ExperienceOptions):boolean {
  return NAV_OPTIONS.some(([item])=>item===id) &&
    (options.extendedVersionEnabled||!EXTENDED_NAV_DESTINATIONS.includes(id));
}
export function orderedNavigation<T extends {id:string}>(items:T[],options:ExperienceOptions):T[] {
  const ordered=[...items].filter(i => i.id!=='release-tracker' && !options.navHidden.includes(i.id) && canOpenKiteNavigation(i.id,options))
    .sort((a,b) => options.navOrder.indexOf(a.id)-options.navOrder.indexOf(b.id));
  const changelog=ordered.find(item=>item.id==='changelog');
  const report=ordered.find(item=>item.id==='pr-report');
  const tracker=ordered.find(item=>item.id==='release-tracker');
  const help=ordered.findIndex(item=>item.id==='help');
  if(changelog&&help!==-1){
    ordered.splice(ordered.indexOf(changelog),1);
    ordered.splice(ordered.findIndex(item=>item.id==='help')+1,0,changelog);
  }
  const todo=ordered.find(item=>item.id==='todo');
  if(todo&&ordered.some(item=>item.id==='changelog')){
    ordered.splice(ordered.indexOf(todo),1);
    ordered.splice(ordered.findIndex(item=>item.id==='changelog')+1,0,todo);
  }
  if(report&&ordered.some(item=>item.id==='changelog')){
    const after=ordered.some(item=>item.id==='todo')?'todo':'changelog';
    ordered.splice(ordered.indexOf(report),1);
    ordered.splice(ordered.findIndex(item=>item.id===after)+1,0,report);
  }
  if(tracker&&ordered.some(item=>item.id==='pr-report')){
    ordered.splice(ordered.indexOf(tracker),1);
    ordered.splice(ordered.findIndex(item=>item.id==='pr-report')+1,0,tracker);
  }
  return ordered;
}
