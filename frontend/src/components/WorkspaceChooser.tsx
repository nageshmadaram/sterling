import {useInterfaceGuidelines} from '../appearance/store';
import { useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useIcons8Experience } from '../store/useIcons8Experience';
import { Icons8Icon, renderIcons8Path } from './icons8/Icons8Icon';

export type Workspace = 'kite' | 'radio' | 'tv';
export const WORKSPACE_NAMES = { kite: 'Kite', radio: 'Echo', tv: 'Space' };
const options: Array<{ id: Workspace; detail: string }> = [
  { id: 'kite', detail: 'Markets, portfolios and trading' },
  { id: 'radio', detail: 'Radio, music and live stations' },
  { id: 'tv', detail: 'Live television and your library' },
];
/** Real destinations support new tabs and copy-link; access requests remain actions. */
function WorkspaceDestination({href,onNavigate,children,className,'aria-label':label}: {
  href?: string; onNavigate: () => void; children: ReactNode; className: string; 'aria-label'?: string;
}) {
  const enhanced=useInterfaceGuidelines();
  return href && enhanced ? <a href={href} className={className} aria-label={label} onClick={event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); onNavigate();
  }}>{children}</a> : <button type="button" className={className} aria-label={label} onClick={onNavigate}>{children}</button>;
}
export function WorkspaceChooser({ features, visibility, administrator, onSelect, onAdmin }: {
  features: Record<Workspace, boolean>; visibility?: Record<Workspace, boolean>; administrator: boolean; onSelect: (id: Workspace) => void; onAdmin: () => void;
}) {
  const { options: icons8 } = useIcons8Experience();
  return (
    <div className="workspace-chooser">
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
              className={`chooser-option chooser-${option.id} ${isAllowed ? 'is-available' : 'is-restricted'}`}
              onNavigate={() => !isAllowed && administrator ? onAdmin() : onSelect(option.id)}
              aria-label={`${isAllowed ? 'Open' : administrator ? 'Manage access to' : 'Request access to'} ${WORKSPACE_NAMES[option.id]}`}
            >
              <div className="chooser-card-top">
                <span className={`chooser-icon chooser-icon-${option.id}`} aria-hidden="true">
                  {icons8.enabled && icons8.icons ? (
                    <Icons8Icon name={option.id} size={26} />
                  ) : (
                    <svg width="26" height="26" viewBox="0 0 24 24" fill="none"
                      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                      {renderIcons8Path(option.id)}
                    </svg>
                  )}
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
  return createPortal(<dialog className="workspace-dialog" ref={dialog} aria-label="Choose your workspace" onCancel={onClose} onClose={onClose}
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
