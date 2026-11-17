import type {ReactNode} from 'react';
import {SterlingLogo} from '../SterlingLogo';

/** An intentionally entitlement-neutral entry point: no KITE or market data is
 * disclosed before the server has authenticated the account and resolved grants. */
export function SterlingPublicFrame({children,phase}:{children:ReactNode;phase:'login'|'mfa'|'backup'}) {
  return <main id="sterling-main" className="sterling-signin sx-auth" data-auth-phase={phase}>
    <header className="sx-public-header">
      <a className="sx-public-brand" href="/login" aria-label="Sterling sign in"><SterlingLogo size={30}/><span>Sterling</span></a>
      <nav aria-label="Information"><a href="/about">About</a><a href="/help">Help</a></nav>
    </header>
    <section className="sx-auth-story" aria-label="Sterling introduction">
      <div className="sx-auth-story-copy">
        <span className="sx-eyebrow"><span className="sx-spark" aria-hidden="true"/> YOUR DIGITAL SPACE</span>
        <h2>One place. <em>Entirely yours.</em></h2>
        <p>Listen, watch, and return to the workspaces made available to you. Every experience is shaped by your access.</p>
      </div>
      <div className="sx-constellation" aria-hidden="true">
        <svg viewBox="0 0 620 258" role="presentation" focusable="false" preserveAspectRatio="xMidYMid meet">
          <defs><linearGradient id="sx-signal-stroke" x1="0" x2="1"><stop stopColor="var(--sdl-v3-ea7a5a)"/><stop offset=".55" stopColor="var(--sdl-v3-d9b7a5)"/><stop offset="1" stopColor="var(--sdl-v3-8cb3b0)"/></linearGradient></defs>
          {Array.from({length:7},(_,index)=><path key={index} d={`M -20 ${140+index*13} C 80 ${8+index*17},145 ${235-index*11},242 ${110+index*3} S 384 ${14+index*15},462 ${98+index*13} S 556 ${232-index*8},640 ${72+index*13}`} fill="none" stroke="url(#sx-signal-stroke)" strokeWidth={index===2?2.2:1.1} strokeOpacity={.55-index*.045}/>)}
          <circle cx="295" cy="94" r="5" fill="var(--sdl-v3-f4b796)"/><circle cx="295" cy="94" r="13" stroke="var(--sdl-v3-f4b796)" strokeOpacity=".45" fill="none"/>
        </svg>
        <span className="sx-art-caption">A PERSONAL EXPERIENCE, CONNECTED BY DESIGN</span>
      </div>
      <div className="sx-auth-highlights" aria-hidden="true"><span>01 / LISTEN</span><span>02 / WATCH</span><span>03 / YOUR WORKSPACES</span></div>
    </section>
    <section className="sx-auth-panel" aria-label="Account access">
      <div className="sx-auth-panel-heading"><span className="sx-eyebrow">SECURE ACCESS</span><span className="sx-panel-mark" aria-hidden="true">S / 03</span></div>
      {children}
      <p className="sx-access-note">Workspace availability is determined by your account permissions.</p>
    </section>
    <footer className="sx-public-footer">
      <span>© Sterling {new Date().getFullYear()}</span>
      <nav aria-label="Footer information"><a href="/about">About Sterling</a><a href="/help">Support &amp; access</a></nav>
    </footer>
  </main>;
}
