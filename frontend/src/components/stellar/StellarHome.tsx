import type {ReactNode} from 'react';
import {Glyph} from '../../art/glyphs/Glyph';

type Props={children:ReactNode;availableCount:number;administration:boolean};

/** First-party landing-page composition. Navigation/permissions remain owned by WorkspaceChooser. */
export function StellarHome({children,availableCount,administration}:Props){
  return <main className="workspace-launcher stellar-home-layout" aria-label="SterlingHQ workspace hub">
    <section className="stellar-home-hero" aria-labelledby="stellar-hub-heading">
      <div className="stellar-home-hero-copy">
        <span className="stellar-eyebrow" style={{textTransform:'none'}}>SterlingHQ / Workspaces</span>
        <h1 id="stellar-hub-heading">{availableCount ? 'Choose your workspace' : 'Your workspace access'}</h1>
        <p>{availableCount ? 'Open an available workspace to continue. Return here whenever you need to switch.' : 'No workspaces are currently granted. Select a visible workspace below to request access, or contact your administrator.'}</p>
        <div className="stellar-home-hero-facts" aria-label="Available workspaces">
          <span className="stellar-home-count">{String(availableCount).padStart(2,'0')}</span>
          <span>Workspaces available<br/>for your account</span>
        </div>
      </div>
      <div className="stellar-home-hero-art" aria-hidden="true">
        <span className="stellar-orbit stellar-orbit-outer"/>
        <span className="stellar-orbit stellar-orbit-inner"/>
        <span className="stellar-orbit-core"><Glyph name="workspace-switch" size={44}/></span>
        <span className="stellar-orbit-label">ST / 01</span>
      </div>
    </section>
    <section className="stellar-home-directory" aria-label="Choose a workspace">
      <div className="stellar-section-heading">
        <div><span className="stellar-eyebrow">YOUR ACCESS</span><h2>Workspaces &amp; access</h2></div>
        <span className="stellar-section-index">WORKSPACES</span>
      </div>
      {children}
    </section>
    <aside className="stellar-home-sidebar" aria-label="Workspace guide">
      <span className="stellar-eyebrow">GETTING STARTED</span>
      <h2>Account &amp; preferences</h2>
      <p>The account menu keeps personal settings separate from workspace tools and broker controls.</p>
      <div className="stellar-guide-steps">
        <div><span>01</span><strong>Profile</strong><small>Update your identity without changing your broker account.</small></div>
        <div><span>02</span><strong>Appearance</strong><small>Choose a reversible theme, type and motion preference.</small></div>
        <div><span>03</span><strong>Access</strong><small>Workspace permissions remain separate from trading authorization.</small></div>
      </div>
      {administration&&<p className="stellar-guide-admin">Administration is available through the workspace selector.</p>}
    </aside>
  </main>;
}
