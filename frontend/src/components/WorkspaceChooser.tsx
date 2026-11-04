import {useInterfaceGuidelines} from '../appearance/store';
import { useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useIcons8Experience } from '../store/useIcons8Experience';
import { Icons8Icon, renderIcons8Path } from './icons8/Icons8Icon';

export type Workspace = 'kite' | 'radio' | 'tv';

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
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d="M8 16 16 8M10.5 8H16v5.5" />
    </svg>
  );
}
export const WORKSPACE_NAMES = { kite: 'Kite', radio: 'Echo', tv: 'Space' };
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
export function WorkspaceChooser({ features, visibility, administrator, onSelect, onAdmin, dialogMode = false, currentWorkspace }: {
  features: Record<Workspace, boolean>; visibility?: Record<Workspace, boolean>; administrator: boolean; onSelect: (id: Workspace) => void; onAdmin: () => void;
  dialogMode?: boolean; currentWorkspace?: Workspace;
}) {
  const { options: icons8 } = useIcons8Experience();
  return (
    <div className={`workspace-chooser${dialogMode ? ' workspace-chooser-reference' : ''}`}>
      <div className="chooser-intro">
        <span className="chooser-badge">WORKSPACE HUB</span>
        <h1>Choose your workspace</h1>
      </div>
      <div className="chooser-options">
        {options.filter(option => visibility?.[option.id] !== false).map(option => {
          const isAllowed = !!features[option.id];
          return (
            <WorkspaceDestination
              href={isAllowed ? `/${option.id}` : undefined}
              key={option.id}
              className={`chooser-option chooser-${option.id} ${isAllowed ? 'is-available' : 'is-restricted'}${dialogMode && currentWorkspace === option.id ? ' is-current' : ''}`}
              onNavigate={() => !isAllowed && administrator ? onAdmin() : onSelect(option.id)}
              aria-label={`${isAllowed ? 'Open' : administrator ? 'Manage access to' : 'Request access to'} ${WORKSPACE_NAMES[option.id]}`}
              aria-current={dialogMode && currentWorkspace === option.id ? 'page' : undefined}
            >
              <div className="chooser-card-top">
                <span className={`chooser-icon chooser-icon-${option.id}`} aria-hidden="true">
                  {dialogMode ? (
                    <WorkspaceDialogIcon workspace={option.id} />
                  ) : icons8.enabled && icons8.icons ? (
                    <Icons8Icon name={option.id} size={26} />
                  ) : (
                    <svg width="26" height="26" viewBox="0 0 24 24" fill="none"
                      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                      {renderIcons8Path(option.id)}
                    </svg>
                  )}
                </span>
              </div>
              <div className="chooser-copy">
                <strong>{WORKSPACE_NAMES[option.id]}</strong>
                <small
                  className={`chooser-detail${option.id === 'kite' && !isAllowed ? ' chooser-detail--blurred' : ''}`}
                  aria-hidden={option.id === 'kite' && !isAllowed ? true : undefined}
                >{option.detail}</small>
                {!isAllowed && (
                  <span className="chooser-status">{administrator ? 'Manage access' : 'Request access'}</span>
                )}
              </div>
              {dialogMode && <span className="chooser-arrow" aria-hidden="true"><WorkspaceArrow /></span>}
            </WorkspaceDestination>
          );
        })}
      </div>
      {administrator && (
        <WorkspaceDestination href="/administration" className="chooser-management" onNavigate={onAdmin}>
          <div className="chooser-management-content">
            <span className="chooser-management-icon" aria-hidden="true">
              {icons8.enabled && icons8.icons ? (
                <Icons8Icon name="settings" size={20} />
              ) : (
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="3" />
                  <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
                </svg>
              )}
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
export function WorkspaceDialog({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const { options: icons8 } = useIcons8Experience();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (open && !dialog.current?.open) dialog.current?.showModal(); else if (!open && dialog.current?.open) dialog.current.close(); }, [open]);
  if (typeof document === 'undefined') return null;
  return createPortal(<dialog className="workspace-dialog workspace-dialog-reference" ref={dialog} aria-label="Choose your workspace" onCancel={onClose} onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) { const bounds = event.currentTarget.getBoundingClientRect(); if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) onClose(); } }}>
    <button type="button" className="chooser-close" aria-label="Close workspace selector" onClick={onClose}>
      {icons8.enabled && icons8.icons ? (
        <Icons8Icon name="close" size={18} />
      ) : (
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <line x1="18" y1="6" x2="6" y2="18" />
          <line x1="6" y1="6" x2="18" y2="18" />
        </svg>
      )}
    </button>
    {children}
  </dialog>, document.body);
}
