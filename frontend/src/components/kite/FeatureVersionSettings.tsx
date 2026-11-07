import {useExperienceOptions, DEFAULT_FEATURE_VERSIONS, type ResearchFeature, type ResearchVersion} from '../../store/useExperienceOptions';
import {usePreferenceSync,flushPreferences} from '../../appearance/preferences';
import './featureVersionSettings.css';

const FEATURES: readonly {id:ResearchFeature;name:string;kite:string;enhanced:string;difference:string;recommended:ResearchVersion}[] = [
  {id:'pcr',name:'PCR / put-call positioning',
    kite:'Existing PCR desk with session time-grid and established workflows',
    enhanced:'Original per-expiry chain totals, visible-strike PCR, OI walls and max-pain analysis',
    difference:'These views use different coverage and time horizons; selecting the new view does not make them numerically equivalent.',recommended:'kite'},
  {id:'chain',name:'Open interest / chain view',
    kite:'Existing KITE open-interest view and contract selection',
    enhanced:'Original research-only OI metrics and dimensional strike chart',
    difference:'Switches the instrument Open Interest research tab and Options Intelligence OI view only. The original order-capable option-chain and OI Change tabs remain KITE. Enhanced OI requires a valid underlying, not an option contract.',recommended:'kite'},
  {id:'fno',name:'F&O instrument discovery',
    kite:'Existing KITE market-data search, quotes and watchlist tools',
    enhanced:'All F&O active-futures discovery from validated NFO/BFO listings',
    difference:'KITE searches individual instruments; Enhanced attempts a broader futures universe. These are not feature-equivalent.',recommended:'enhanced'},
];

export function FeatureVersionSettings(){
  const versions=useExperienceOptions(s=>s.options.featureVersions);
  const sync=usePreferenceSync();
  const update=useExperienceOptions(s=>s.update);
  const change=(id:ResearchFeature,version:ResearchVersion)=>{
    update({featureVersions:{...versions,[id]:version}});
  };
  const reset=()=>update({featureVersions:{...DEFAULT_FEATURE_VERSIONS}});
  return <section className="feature-version-settings" aria-label="Feature versions">
    <header>
      <div>
        <h3>Feature Versions</h3>
        <p>Choose the existing KITE experience or the independently developed Sterling Enhanced research experience, feature by feature. Existing KITE research is the default wherever available. Changes affect presentation only; broker sessions, data permissions, orders, and execution authority are unchanged.</p>
      </div>
      <button type="button" className="feature-version-reset" onClick={reset}>Reset recommended</button>
    </header>
    <div role="status" className="feature-version-sync">{sync.state==='saved'?'Saved to your account database.':sync.state==='pending'?'Changes queued for account synchronization.':sync.state==='error'?sync.error:'Checking account preference synchronization…'}{sync.state==='error'&&<button type="button" onClick={()=>void flushPreferences()}>Retry save</button>}</div>
    <div className="feature-version-grid">
      {FEATURES.map(feature=><fieldset key={feature.id} className="feature-version-card">
        <legend>{feature.name}</legend>
        <div className="feature-version-choices">
          <label data-selected={versions[feature.id]==='kite'}>
            <input type="radio" name={'feature-version-'+feature.id} value="kite" checked={versions[feature.id]==='kite'} onChange={()=>change(feature.id,'kite')}/>
            <span><strong>KITE · existing</strong><small>{feature.kite}</small></span>
          </label>
          <label data-selected={versions[feature.id]==='enhanced'}>
            <input type="radio" name={'feature-version-'+feature.id} value="enhanced" checked={versions[feature.id]==='enhanced'} onChange={()=>change(feature.id,'enhanced')}/>
            <span><strong>Sterling Enhanced · original</strong><small>{feature.enhanced}</small></span>
          </label>
        </div>
        <p className="feature-version-description">{feature.difference}</p>
        <p className="feature-version-recommendation">Current: {versions[feature.id]==='kite'?'KITE':'Sterling Enhanced'} · Recommended: {feature.recommended==='kite'?'KITE':'Sterling Enhanced'}</p>
      </fieldset>)}
      <fieldset className="feature-version-card">
        <legend>Futures positioning / price + OI</legend>
        <div className="feature-version-choices">
          <label aria-disabled="true">
            <input type="radio" name="feature-version-flow" disabled/>
            <span><strong>KITE · not available as an equivalent</strong><small>The existing market-data tools do not provide this comparable-timestamp positioning board.</small></span>
          </label>
          <label data-selected="true">
            <input type="radio" name="feature-version-flow" checked readOnly/>
            <span><strong>Sterling Enhanced · only implementation</strong><small>Manual, bounded broker-timestamped futures comparisons and original quadrant plot.</small></span>
          </label>
        </div>
        <p className="feature-version-description">The unavailable KITE choice cannot be selected. This is not actual trade-side order flow, a forecast, or an order signal.</p>
      </fieldset>
    </div>
    <p className="feature-version-legal">Legal boundary: “Sterling Enhanced” means independently developed functionality informed by public capability descriptions, not third-party licensed software, branding, charts or datasets. Exchange market-data rights and broker authorizations require separate review. Settings are saved using Sterling's existing owner-scoped experience preferences.</p>
  </section>;
}
