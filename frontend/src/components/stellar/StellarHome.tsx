import type {ReactNode} from 'react';
import {Glyph} from '../../art/glyphs/Glyph';

type Props={children:ReactNode;availableCount:number;administration:boolean};

/** First-party landing-page composition. Navigation/permissions remain owned by WorkspaceChooser. */
export function StellarHome({children,availableCount,administration}:Props){
  return <main className="workspace-launcher stellar-home-layout" aria-label="Sterling workspace hub">
    <section className="stellar-home-hero" aria-labelledby="stellar-hub-heading">
      <div className="stellar-home-hero-copy">
        <span className="stellar-eyebrow">STERLING / WORKSPACE HUB</span>
        <h2 id="stellar-hub-heading">One workspace.<br/><em>All your essentials.</em></h2>
        <p>Markets, audio and television in a single secure workspace. Choose where you want to begin.</p>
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
        <div><span className="stellar-eyebrow">YOUR ACCESS</span><h2>Explore workspaces</h2></div>
        <span className="stellar-section-index">WORKSPACES</span>
      </div>
      {children}
    </section>
    <aside className="stellar-home-sidebar" aria-label="Workspace guide">
      <span className="stellar-eyebrow">GETTING STARTED</span>
      <h2>Made for your day.</h2>
      <p>Open a workspace to continue where you need to work. Your available destinations are determined by your account permissions.</p>
      <div className="stellar-guide-steps">
        <div><span>01</span><strong>Choose</strong><small>Pick a workspace you can access.</small></div>
        <div><span>02</span><strong>Focus</strong><small>Keep tasks and media in their own environment.</small></div>
        <div><span>03</span><strong>Switch</strong><small>Return through the Sterling workspace selector.</small></div>
      </div>
      {administration&&<p className="stellar-guide-admin">Administration is available through the workspace selector.</p>}
    </aside>
  </main>;
}
