import {useExperienceOptions, DEFAULT_FEATURE_VERSIONS, type ResearchFeature, type ResearchVersion} from '../../store/useExperienceOptions';
import {usePreferenceSync,flushPreferences} from '../../appearance/preferences';
import {capabilityAllowed,effectiveLicensedResearchVersion,LICENSE_CAPABILITIES,RESEARCH_LICENSE_IDS} from '../../store/licensePolicy';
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
  const extendedVersionEnabled=useExperienceOptions(s=>s.options.extendedVersionEnabled);
  const commercialUseEnabled=useExperienceOptions(s=>s.options.commercialUseEnabled);
  const sync=usePreferenceSync();
  const update=useExperienceOptions(s=>s.update);
  const change=(id:ResearchFeature,version:ResearchVersion)=>{
    if(!capabilityAllowed(RESEARCH_LICENSE_IDS[id][version],commercialUseEnabled))return;
    update({featureVersions:{...versions,[id]:version}});
  };
  const reset=()=>update({featureVersions:{...DEFAULT_FEATURE_VERSIONS}});
  return <section className="feature-version-settings" aria-label="Feature versions">
    <header>
      <div>
        <h3>Feature Versions</h3>
        <p>Classic Sterling stays unchanged by default. Enable Extended Version to reveal new Sterling research features, version choices and commercial-use restrictions. Broker sessions, orders and execution controls remain independent.</p>
      </div>
      {extendedVersionEnabled&&<button type="button" className="feature-version-reset" onClick={reset}>Reset recommended</button>}
    </header>
    <section className="feature-version-extended" aria-label="Extended Version configuration">
      <div className="feature-version-commercial-head">
        <h4>Extended Version</h4>
        <label className="feature-version-commercial-toggle">
          <input type="checkbox" name="extended-version-mode"
            checked={extendedVersionEnabled}
            onChange={event=>update({extendedVersionEnabled:event.target.checked})}/>
          <span>{extendedVersionEnabled?'Enabled — expanded research available':'Disabled — Classic Sterling'}</span>
        </label>
      </div>
      <p>{extendedVersionEnabled
        ?'New research modules and independent KITE / Sterling Enhanced choices are available below, subject to licence eligibility.'
        :'Classic Sterling is active. New research modules, Commercial Use configuration and feature-version selectors are hidden. Their saved preferences will be restored if Extended Version is enabled again.'}</p>
    </section>
    <div role="status" className="feature-version-sync">{sync.state==='saved'?'Saved to your account database.':sync.state==='pending'?'Changes queued for account synchronization.':sync.state==='error'?sync.error:'Checking account preference synchronization…'}{sync.state==='error'&&<button type="button" onClick={()=>void flushPreferences()}>Retry save</button>}</div>
    {extendedVersionEnabled&&<>
    <section className="feature-version-commercial" aria-label="Commercial use and licensing">
      <div className="feature-version-commercial-head">
        <h4>Commercial Use</h4>
        <label className="feature-version-commercial-toggle">
          <input type="checkbox" name="commercial-use-mode"
            checked={commercialUseEnabled}
            onChange={event=>update({commercialUseEnabled:event.target.checked})}/>
          <span>{commercialUseEnabled?'Enabled — restrict incompatible features':'Disabled — personal-use configuration'}</span>
        </label>
      </div>
      <p>When enabled, third-party features without recorded commercial integration permission are disabled at Sterling's registered feature entrypoints. Independently authored Sterling features remain selectable. Unknown or unreviewed third-party components are denied in either mode, rather than assumed legal for personal use.</p>
      <p className="feature-version-commercial-inventory">Installed restricted-reference modules: <strong>0</strong>. There is currently nothing to turn off from the two reference applications; their source bundles remain excluded. The toggle guards future licence-controlled integrations and is not a legal-compliance certification.</p>
      <details className="feature-version-commercial-details">
        <summary>View license-controlled reference inventory</summary>
        <ul>
          {Object.entries(LICENSE_CAPABILITIES)
            .filter(([,item])=>item.origin==='third-party')
            .map(([id,item])=><li key={id}>
              <strong>{item.title}</strong> — {capabilityAllowed(id,commercialUseEnabled)?'Permitted':'Blocked'} ({item.distribution==='reference-only'?'reference description only; no imported software':'implementation requires written licence grant'})
            </li>)}
        </ul>
        <p>To add any new third-party module, audit its licence and all dependent assets, obtain any required written commercial permission, exclude forbidden code from distributed builds and enforce the policy on the backend as well as in Settings.</p>
      </details>
      <p role="status" className="feature-version-commercial-status">{commercialUseEnabled
        ?'Commercial restrictions active in this browser. No upstream Option Hub / Order Flow code bundles have been installed or authorized.'
        :'Personal-use configuration active. This does not authorize embedding either reference repository or sharing its protected source.'}</p>
      <p>Legal limitation: this setting is not a commercial licence or regulatory approval, cannot retroactively legalize copied code, and does not certify broker/exchange market-data rights or other Sterling dependencies. Commercial deployment requires an independent full-app inventory, permission records, and backend enforcement for any future restricted service.</p>
    </section>
    <div className="feature-version-grid">
      {FEATURES.map(feature=>{
        const kiteAllowed=capabilityAllowed(RESEARCH_LICENSE_IDS[feature.id].kite,commercialUseEnabled);
        const enhancedAllowed=capabilityAllowed(RESEARCH_LICENSE_IDS[feature.id].enhanced,commercialUseEnabled);
        const effective=effectiveLicensedResearchVersion(feature.id,versions[feature.id],commercialUseEnabled);
        return <fieldset key={feature.id} className="feature-version-card">
        <legend>{feature.name}</legend>
        <div className="feature-version-choices">
          <label data-selected={effective==='kite'} aria-disabled={!kiteAllowed}>
            <input type="radio" name={'feature-version-'+feature.id} value="kite" checked={effective==='kite'} disabled={!kiteAllowed} onChange={()=>change(feature.id,'kite')}/>
            <span><strong>KITE · existing</strong><small>{feature.kite}</small></span>
          </label>
          <label data-selected={effective==='enhanced'} aria-disabled={!enhancedAllowed}>
            <input type="radio" name={'feature-version-'+feature.id} value="enhanced" checked={effective==='enhanced'} disabled={!enhancedAllowed} onChange={()=>change(feature.id,'enhanced')}/>
            <span><strong>Sterling Enhanced · original</strong><small>{feature.enhanced}</small></span>
          </label>
        </div>
        <p className="feature-version-description">{feature.difference}</p>
        <p className="feature-version-recommendation">Active: {effective===null?'Blocked by licensing':effective==='kite'?'KITE':'Sterling Enhanced'} · Preferred: {versions[feature.id]==='kite'?'KITE':'Sterling Enhanced'} · Recommended: {feature.recommended==='kite'?'KITE':'Sterling Enhanced'}</p>
      </fieldset>})}
      <fieldset className="feature-version-card">
        <legend>Futures positioning / price + OI</legend>
        <div className="feature-version-choices">
          <label aria-disabled="true">
            <input type="radio" name="feature-version-flow" disabled/>
            <span><strong>KITE · not available as an equivalent</strong><small>The existing market-data tools do not provide this comparable-timestamp positioning board.</small></span>
          </label>
          <label data-selected="true">
            <input type="radio" name="feature-version-flow" checked={capabilityAllowed('sterling-flow',commercialUseEnabled)} readOnly disabled={!capabilityAllowed('sterling-flow',commercialUseEnabled)}/>
            <span><strong>Sterling Enhanced · only implementation</strong><small>Manual, bounded broker-timestamped futures comparisons and original quadrant plot.</small></span>
          </label>
        </div>
        <p className="feature-version-description">The unavailable KITE choice cannot be selected. This is independently developed research, not actual trade-side order flow, a forecast, or an order signal.</p>
      </fieldset>
    </div>
    <p className="feature-version-legal">Licence inventory: the original Option Hub and Order Flow source bundles are marked reference-only and blocked in both modes. Any future implementation using protected source requires written integration permission and a recorded review before access. Legal boundary: “Sterling Enhanced” means independently developed functionality informed by public capability descriptions, not third-party licensed software, branding, charts or datasets. Exchange market-data rights and broker authorizations require separate review. Settings are saved using Sterling's existing owner-scoped experience preferences.</p>
    </>}
  </section>;
}
