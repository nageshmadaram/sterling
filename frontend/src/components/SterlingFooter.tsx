import {SterlingLogo} from './SterlingLogo';

type Workspace = 'hub'|'kite'|'radio'|'tv'|'administration'|'github';
type Props = {granted:readonly string[];administrator?:boolean;githubAllowed?:boolean;onNavigate:(destination:Workspace)=>void;onChoose:()=>void};

/** Secondary information belongs at the bottom of document-style screens,
 * never in full-screen trading terminals or embedded media players. */
export function SterlingFooter({granted,administrator=false,githubAllowed=false,onNavigate,onChoose}:Props) {
  return <footer className="sx-site-footer" aria-label="SterlingHQ information and navigation">
    <div className="sx-footer-top">
      <div className="sx-footer-identity"><span className="sx-footer-mark"><SterlingLogo size={25}/></span><div><strong>SterlingHQ</strong><p>Your workspaces, thoughtfully connected.</p></div></div>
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
          <button type="button" onClick={()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}}))}>Appearance</button>
        </section>
        {(administrator||githubAllowed)&&<section aria-label="Management"><h2>Management</h2>
          {administrator&&<button type="button" onClick={()=>onNavigate('administration')}>Administration</button>}
          {githubAllowed&&<button type="button" onClick={()=>onNavigate('github')}>GitHub delivery</button>}
        </section>}
        <section aria-label="Information"><h2>Information</h2>
          <button type="button" onClick={()=>window.dispatchEvent(new CustomEvent('sterling-open-information',{detail:'about'}))}>About SterlingHQ</button>
          <button type="button" onClick={()=>window.dispatchEvent(new CustomEvent('sterling-open-information',{detail:'help'}))}>Help &amp; access</button>
        </section>
      </div>
    </div>
    <div className="sx-footer-bottom"><span>© SterlingHQ {new Date().getFullYear()}</span><span>Access and available features are account-specific.</span></div>
  </footer>;
}
