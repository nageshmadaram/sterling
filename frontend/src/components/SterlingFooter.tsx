import {SterlingLogo} from './SterlingLogo';

type Workspace = 'hub'|'kite'|'radio'|'tv';
type Props = {granted:readonly string[];onNavigate:(destination:Workspace)=>void;onChoose:()=>void};

/** Secondary information belongs at the bottom of document-style screens,
 * never in full-screen trading terminals or embedded media players. */
export function SterlingFooter({granted,onNavigate,onChoose}:Props) {
  return <footer className="sx-site-footer" aria-label="Sterling information and navigation">
    <div className="sx-footer-top">
      <div className="sx-footer-identity"><span className="sx-footer-mark"><SterlingLogo size={25}/></span><div><strong>Sterling</strong><p>Your workspaces, thoughtfully connected.</p></div></div>
      <div className="sx-footer-columns">
        <section aria-label="Workspaces"><h2>Explore</h2>
          <button type="button" onClick={()=>onNavigate('hub')}>Overview</button>
          {granted.includes('radio')&&<button type="button" onClick={()=>onNavigate('radio')}>Echo Radio</button>}
          {granted.includes('tv')&&<button type="button" onClick={()=>onNavigate('tv')}>Space TV</button>}
          {granted.includes('kite')&&<button type="button" onClick={()=>onNavigate('kite')}>KITE workspace</button>}
        </section>
        <section aria-label="Account"><h2>Your account</h2>
          <button type="button" onClick={onChoose}>Change workspace</button>
          <button type="button" onClick={()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'profile'}}))}>Profile</button>
          <button type="button" onClick={()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'security'}}))}>Security &amp; sessions</button>
        </section>
        <section aria-label="Information"><h2>Information</h2><a href="/about">About Sterling</a><a href="/help">Help &amp; access</a></section>
      </div>
    </div>
    <div className="sx-footer-bottom"><span>© Sterling {new Date().getFullYear()}</span><span>Access and available features are account-specific.</span></div>
  </footer>;
}
