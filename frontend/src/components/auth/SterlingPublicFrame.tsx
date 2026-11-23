import {BRAND_NAME, BRAND_WORDMARK} from '../../config/brand';
import type {ReactNode} from 'react';
import type {LoginPresentation} from './loginPresentation';

function PresentationModeIcon({mode}:{mode:LoginPresentation}) {
  return mode==='classic'
    ? <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
        <rect x="3.5" y="4" width="17" height="16" rx="2"/><path d="M3.5 9h17M9 9v11"/>
      </svg>
    : <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
        <path d="m12 2 1.9 6.1L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.9z"/>
        <path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8zM4 17l.5 1.5L6 19l-1.5.5L4 21l-.5-1.5L2 19l1.5-.5z"/>
      </svg>;
}

function PresentationPicker({value,onChange}:{value:LoginPresentation;onChange:(choice:LoginPresentation)=>void}) {
  return <div className="sx-presentation-picker" role="group" aria-label="Choose login design">
    <button type="button" aria-label="Classic design" title="Classic design" aria-pressed={value==='classic'} onClick={()=>onChange('classic')}><PresentationModeIcon mode="classic"/></button>
    <button type="button" aria-label="New design" title="New design" aria-pressed={value==='experience'} onClick={()=>onChange('experience')}><PresentationModeIcon mode="experience"/></button>
  </div>;
}

/** Both login presentations use the same authentication forms and server checks.
 * Selection changes presentation only: no challenge, session or form reset. */
export function SterlingPublicFrame({children,phase,presentation,onPresentationChange}:{children:ReactNode;phase:'login'|'mfa'|'backup';presentation:LoginPresentation;onPresentationChange:(choice:LoginPresentation)=>void}) {
  if(presentation==='classic')return <main id="sterling-main" className="sterling-signin sx-auth sx-auth--classic" data-auth-phase={phase} data-login-presentation="classic">
    <header className="sx-classic-header">
      <a className="sx-classic-brand" href="/login" aria-label="SterlingHQ sign in">{BRAND_WORDMARK}</a>
      <PresentationPicker value={presentation} onChange={onPresentationChange}/>
    </header>
    <section className="sx-auth-panel sx-classic-panel" aria-label="Account access">
      {children}
    </section>
  </main>;
  return <main id="sterling-main" className="sterling-signin sx-auth" data-auth-phase={phase} data-login-presentation="experience">
    <header className="sx-public-header">
      <a className="sx-public-brand" href="/login" aria-label="SterlingHQ sign in"><span className="sx-brand-mark" aria-hidden="true">S</span><span className="sx-brand-name">{BRAND_NAME}</span></a>
      <PresentationPicker value={presentation} onChange={onPresentationChange}/>
    </header>
    <section className="sx-auth-story" aria-label="SterlingHQ introduction">
      <div className="sx-auth-story-copy">
        <span className="sx-eyebrow"><span className="sx-spark" aria-hidden="true"/> YOUR STERLING SPACE</span>
        <h2>Your workspaces. <em>One sign-in.</em></h2>
        <p>Markets, radio and TV share one home. Sign in to open only the workspaces enabled for your account.</p>
        <div className="sx-workspace-rail" aria-hidden="true">
          <span data-space="kite"><strong>Kite</strong><small>Markets</small></span>
          <span data-space="echo"><strong>Echo</strong><small>Radio</small></span>
          <span data-space="space"><strong>Space</strong><small>TV</small></span>
        </div>
      </div>
    </section>
    <section className="sx-auth-panel" aria-label="Account access">
      <div className="sx-auth-panel-heading"><span className="sx-access-badge">Private access</span></div>
      {children}
      <p className="sx-access-note">Workspace availability is determined by your account permissions.</p>
    </section>
    {typeof window!=='undefined' && window.location.protocol==='https:' && <p className="sx-transport-note"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>HTTPS connection</p>}
    <footer className="sx-public-footer">
      <span>{BRAND_NAME} {new Date().getFullYear()}</span>
      <nav aria-label="Footer information"><a href="/about">About {BRAND_NAME}</a><a href="/help">Support &amp; access</a></nav>
    </footer>
  </main>;
}
