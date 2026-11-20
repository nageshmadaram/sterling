import {BRAND_NAME} from '../config/brand';
import {SterlingLogo} from '../components/SterlingLogo';
import {RouteBreadcrumbs} from '../components/navigation/RouteBreadcrumbs';
import '../styles/sterlingExperienceV3.css';

export type InformationPage = 'about'|'help';

/** Public, non-sensitive information; does not claim to be a legal privacy notice. */
export function SterlingInformationPage({page,embedded=false,onBack,onHome,showBreadcrumb=false}:{page:InformationPage;embedded?:boolean;onBack?:()=>void;onHome?:()=>void;showBreadcrumb?:boolean}) {
  const about=page==='about';
  return <main id="sterling-main" className="sx-information">
    <header className="sx-info-header">
      {embedded
        ? (showBreadcrumb?<RouteBreadcrumbs items={[{label:'Home',onSelect:onHome||onBack},{label:about?'About':'Help'}]}/>:
          <span className="sx-public-brand"><SterlingLogo size={29}/><span>SterlingHQ</span></span>)
        : <><a className="sx-public-brand" href="/" aria-label="SterlingHQ home"><SterlingLogo size={29}/><span>{BRAND_NAME}</span></a><a className="sx-info-signin" href="/login">Open SterlingHQ <span aria-hidden="true">↗</span></a></>}
    </header>
    <article className="sx-info-content">
      <p className="sx-eyebrow">{about?'ABOUT THE EXPERIENCE':'HELP & ACCOUNT ACCESS'}</p>
      <h1>{about?'A space that adapts to you.':'Find your way back in.'}</h1>
      <p className="sx-info-lede">{about?'SterlingHQ brings the services assigned to your account into a unified, accessible experience. Navigation, workspace visibility and content depend on individual permissions.':'Sign in with the SterlingHQ credentials provided for your account. If additional verification is required, use your authenticator or your saved recovery code.'}</p>
      <div className="sx-info-grid">
        {about ? <>
          <section><span>01</span><h2>Designed around access</h2><p>Each account can have a different set of workspaces. Unavailable services are not presented as accessible features.</p></section>
          <section><span>02</span><h2>One visual language</h2><p>Consistent navigation, typography and controls connect workspaces without making every product feel identical.</p></section>
          <section><span>03</span><h2>Built for different screens</h2><p>Layouts are designed for touch and keyboard navigation, with consideration for reduced motion and smaller displays.</p></section>
        </> : <>
          <section><span>01</span><h2>Unable to sign in?</h2><p>Confirm your username and password. If verification fails, retry with a current authenticator code or a stored recovery code.</p></section>
          <section><span>02</span><h2>Workspace missing?</h2><p>Availability is assigned to each user. Contact your SterlingHQ administrator to review workspace access; changing the appearance does not change permissions.</p></section>
          <section><span>03</span><h2>Lost recovery codes?</h2><p>Ask your SterlingHQ administrator about account recovery. Never share your password or authentication codes in support messages.</p></section>
        </>}
      </div>
      {!embedded&&<a className="sx-info-cta" href="/login">{about?'Enter your workspace':'Return to sign in'} <span aria-hidden="true">↗</span></a>}
    </article>
    {!embedded&&<footer className="sx-public-footer"><span>© {BRAND_NAME} {new Date().getFullYear()}</span><nav><a href="/about" aria-current={about?'page':undefined}>About</a><a href="/help" aria-current={!about?'page':undefined}>Help</a></nav></footer>}
  </main>;
}
