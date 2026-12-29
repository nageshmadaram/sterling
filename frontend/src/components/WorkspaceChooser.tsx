import {useStudioSurface} from '../studio/useStudioSurface';
import {useInterfaceGuidelines} from '../appearance/store';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import {MobileSheetPanel} from './navigation/MobileSheetPanel';
import { createPortal } from 'react-dom';
import { Glyph } from '../art/glyphs/Glyph';
import {useModalLayer} from '../hooks/useModalLayer';

import {WorkspaceModel,WorkspaceJourney} from './stellar/WorkspaceModel';
import {WORKSPACE_NAMES,WORKSPACE_GLYPHS,type Workspace} from './workspaces/workspaceCatalog';
export {WORKSPACE_NAMES,WORKSPACE_GLYPHS,type Workspace} from './workspaces/workspaceCatalog';

/** Exact illustration family used in the compact workspace dialog.
 * Keep this independent of the optional icon pack: navigation must remain
 * recognizable even if enhanced icons are disabled.
 */
function WorkspaceDialogIcon({ workspace }: { workspace: Workspace }) {
  return (
    <svg className="chooser-reference-svg" width="30" height="30" viewBox="0 0 32 32"
      fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" focusable="false">
      {workspace === 'kite' ? (
        <path d="M5.5 16.5 12.5 23 26 9" />
      ) : workspace === 'radio' ? (
        <>
          <rect x="4.5" y="10.5" width="23" height="17" rx="3.2" />
          <path d="M8 10.5 22.5 4.5M8 7h5" />
          <circle cx="12.8" cy="19" r="4.1" />
          <circle cx="22.7" cy="16.4" r="1.15" fill="currentColor" stroke="none" />
          <path d="M20 22.6h4.9" />
        </>
      ) : (
        <>
          <rect x="4.5" y="10.5" width="23" height="16.8" rx="3" />
          <path d="M9.7 5.3 16 10.5l6.3-5.2" />
          <path d="M12 28.7h8" strokeWidth="2" />
        </>
      )}
    </svg>
  );
}

function WorkspaceArrow() {
  return <Glyph name="arrow-up-right" size={15} />;
}

/** Sterling glyph that identifies each workspace on its chooser card. */

const options: Array<{ id: Workspace; detail: string }> = [
  { id: 'kite', detail: 'Markets, portfolios and trading' },
  { id: 'radio', detail: 'Radio, music and live stations' },
  { id: 'tv', detail: 'Live television and your library' },
];
/** Real destinations support new tabs and copy-link; access requests remain actions. */
function WorkspaceDestination({href,onNavigate,children,className,'aria-label':label,'aria-current':current}: {
  href?: string; onNavigate: () => void; children: ReactNode; className: string; 'aria-label'?: string; 'aria-current'?: 'page';
}) {
  const enhanced=useInterfaceGuidelines();
  return href && enhanced ? <a href={href} className={className} aria-label={label} aria-current={current} onClick={event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); onNavigate();
  }}>{children}</a> : <button type="button" className={className} aria-label={label} aria-current={current} onClick={onNavigate}>{children}</button>;
}
export function WorkspaceChooser({ features, visibility, administrator, onSelect, onAdmin, onHome, dialogMode = false, currentWorkspace, showHeading = true, githubAllowed=false, onGitHub, currentDestination }: {
  features: Record<Workspace, boolean>; visibility?: Record<Workspace, boolean>; administrator: boolean; onSelect: (id: Workspace) => void; onAdmin: () => void; onHome?: () => void;
  dialogMode?: boolean; currentWorkspace?: Workspace; currentDestination?:string; showHeading?: boolean; githubAllowed?:boolean;onGitHub?:()=>void;
}) {
  const studioArc=useStudioSurface()['data-edition']==='studio'&&dialogMode&&currentWorkspace==='kite';
  return (
    <div className={`workspace-chooser${dialogMode ? ' workspace-chooser-reference' : ''}`}>
      {showHeading && <div className="chooser-intro">
        <span className="chooser-badge">WORKSPACE HUB</span>
        <h1>{studioArc?'Choose workspace':'Choose your workspace'}</h1>
      </div>}
      <div className="chooser-options">
        {options.filter(option => (option.id !== 'kite' || !!features.kite) && visibility?.[option.id] !== false).map(option => {
          const isAllowed = !!features[option.id];
          if(!dialogMode) return <article key={option.id} aria-current={currentWorkspace===option.id?'page':undefined} className={`chooser-workspace-card chooser-${option.id} ${isAllowed?'is-available':'is-restricted'}${currentWorkspace===option.id?' is-current':''}`}>
            <header className="chooser-card-top"><span className={`chooser-icon chooser-icon-${option.id}`} aria-hidden="true"><Glyph name={WORKSPACE_GLYPHS[option.id]} size={24}/></span><strong>{WORKSPACE_NAMES[option.id]}</strong></header>
            {isAllowed?<WorkspaceModel workspace={option.id}/>:<div className="chooser-unavailable-art" aria-hidden="true"><Glyph name="shield" size={48}/></div>}
            <div className="chooser-copy"><small className={`chooser-detail${option.id==='kite'&&!isAllowed?' chooser-detail--blurred':''}`} aria-hidden={option.id==='kite'&&!isAllowed?true:undefined}>{option.detail}</small>{!isAllowed&&<span className="chooser-status">{administrator?'Manage access':'Request access'}</span>}</div>
            <WorkspaceDestination href={isAllowed?`/${option.id}`:undefined} className="chooser-enter" aria-label={`${isAllowed?'Open':administrator?'Manage access to':'Request access to'} ${WORKSPACE_NAMES[option.id]}`} onNavigate={()=>!isAllowed&&administrator?onAdmin():onSelect(option.id)}>
              {isAllowed?'Open':administrator?'Manage access to':'Request access to'} {WORKSPACE_NAMES[option.id]}<WorkspaceArrow/>
            </WorkspaceDestination>
            {isAllowed&&<WorkspaceJourney workspace={option.id}/>}
          </article>;
          return (
            <div key={option.id} className="chooser-dialog-card"><WorkspaceDestination
              href={isAllowed ? `/${option.id}` : undefined}
              aria-label={`${isAllowed ? 'Open' : administrator ? 'Manage access to' : 'Request access to'} ${WORKSPACE_NAMES[option.id]}`}
              className={`chooser-option chooser-${option.id} ${isAllowed ? 'is-available' : 'is-restricted'}${dialogMode && currentWorkspace === option.id ? ' is-current' : ''}`}
              onNavigate={() => !isAllowed && administrator ? onAdmin() : onSelect(option.id)}
              aria-current={dialogMode && currentWorkspace === option.id ? 'page' : undefined}
            >
              <div className="chooser-card-top">
                <span className={`chooser-icon chooser-icon-${option.id}`} aria-hidden="true">
                  {dialogMode ? (
                    <WorkspaceDialogIcon workspace={option.id} />
                  ) : (
                    <Glyph name={WORKSPACE_GLYPHS[option.id]} size={26} />
                  )}
                </span>
              </div>
              <div className="chooser-copy">
                <strong>{WORKSPACE_NAMES[option.id]}</strong>
                
                <small
                  className={`chooser-detail${option.id === 'kite' && !isAllowed ? ' chooser-detail--blurred' : ''}`}
                  aria-hidden={option.id === 'kite' && !isAllowed ? true : undefined}
                >{option.id==='kite'&&!isAllowed?'':option.detail}</small>
                {!isAllowed && (
                  <span className="chooser-status">{administrator ? 'Manage access' : 'Request access'}</span>
                )}
              </div>
              {dialogMode
                ? <span className="chooser-arrow" aria-hidden="true"><WorkspaceArrow /></span>
                : <span className="stellar-chooser-card-action" aria-hidden="true">
                    {/* Restricted cards already state Request/Manage access above. */}
                    <span>{isAllowed?'Enter workspace':''}</span>
                    <WorkspaceArrow />
                  </span>}
            </WorkspaceDestination></div>
          );
        })}
      </div>
      {githubAllowed && onGitHub && <WorkspaceDestination href="/github" className={`chooser-management${currentDestination==='github'?' is-current':''}`} aria-current={currentDestination==='github'?'page':undefined} onNavigate={onGitHub}><div className="chooser-management-content"><Glyph name="connect" size={20}/><div><strong>Open GitHub</strong><small>Pull requests, checks and delivery</small></div></div></WorkspaceDestination>}
      {onHome && (
        <WorkspaceDestination href="/hub" className="chooser-management chooser-hub-link" onNavigate={onHome}>
          <div className="chooser-management-content">
            <span className="chooser-management-icon" aria-hidden="true">
              <Glyph name="workspace-switch" size={20} />
            </span>
            <div><strong>Open workspace overview</strong><small>Your available workspaces</small></div>
          </div>
        </WorkspaceDestination>
      )}
      {administrator && (
        <WorkspaceDestination href="/administration" className={`chooser-management${currentDestination==='administration'?' is-current':''}`} aria-current={currentDestination==='administration'?'page':undefined} onNavigate={onAdmin}>
          <div className="chooser-management-content">
            <span className="chooser-management-icon" aria-hidden="true">
              <Glyph name="settings" size={20} />
            </span>
            <div>
              <strong>Administration</strong>
              
              <small>System controls, security policies and user permissions</small>
            </div>
          </div>
        </WorkspaceDestination>
      )}
    </div>
  );
}
export function WorkspaceDialog({ open, onClose, children, studioArc=false }: { open: boolean; onClose: () => void; children: React.ReactNode;studioArc?:boolean }) {
  const surface=useStudioSurface();
  const dialog = useRef<HTMLDialogElement>(null);
  const sheetPanelRef=useRef<HTMLDivElement>(null);
  const [mobileSheet,setMobileSheet]=useState(()=>window.matchMedia?.('(max-width:900px)').matches??false);
  useEffect(()=>{
    const query=window.matchMedia?.('(max-width:900px)');
    const sync=()=>setMobileSheet(query?.matches??false);
    query?.addEventListener?.('change',sync);
    return()=>query?.removeEventListener?.('change',sync);
  },[]);
  useModalLayer(open, dialog, onClose);
  useEffect(() => {
    const current=dialog.current;
    if(open){
      if(!current?.open)current?.showModal();
      // The resize grip precedes Close in the DOM. Native dialog opening
      // must focus the dismiss action; the grip remains keyboard reachable.
      current?.querySelector<HTMLButtonElement>('.chooser-close')?.focus();
    }else if(current?.open)current.close();
  }, [open]);
  if (typeof document === 'undefined') return null;
  const contents=<><button type="button" className="chooser-close" aria-label="Close workspace selector" onClick={onClose}>
      <Glyph name="close" size={18} />
    </button>{children}</>;
  return createPortal(<dialog {...(studioArc?surface:{})} data-studio-navigation={studioArc&&surface['data-edition']==='studio'?'arc':undefined} data-studio-portal={studioArc&&surface['data-edition']==='studio'?'true':undefined} className={`workspace-dialog workspace-dialog-reference${mobileSheet?' sterling-workspace-sheet-modal':''}`} ref={dialog} aria-label="Choose your workspace" onCancel={onClose} onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) { const bounds = event.currentTarget.getBoundingClientRect(); if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) onClose(); } }}>
    {mobileSheet ? <MobileSheetPanel panelRef={sheetPanelRef} mobile
      label="workspace chooser" initialSnap="expanded" onDismiss={onClose}
      className="workspace-dialog-sheet">{contents}</MobileSheetPanel> : contents}
  </dialog>, document.body);
}
