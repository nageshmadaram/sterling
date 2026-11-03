import {useInterfaceGuidelines} from '../appearance/store';
import { useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useIcons8Experience } from '../store/useIcons8Experience';
import { Icons8Icon } from './icons8/Icons8Icon';

export type Workspace = 'kite' | 'radio' | 'tv';
export const WORKSPACE_NAMES = { kite: 'Kite', radio: 'Echo', tv: 'Space' };
const options: Array<{ id: Workspace; icon: string; detail: string }> = [
  { id: 'kite', icon: '↗', detail: 'Markets, portfolios and trading' },
  { id: 'radio', icon: '◉', detail: 'Radio, music and live stations' },
  { id: 'tv', icon: '▣', detail: 'Live television and your library' },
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
  return <div className="workspace-chooser">
    <div className="chooser-intro"><h1>Choose your workspace</h1></div>
    <div className="chooser-options">{options.filter(option => visibility?.[option.id] !== false).map(option => <WorkspaceDestination href={features[option.id] ? `/${option.id}` : undefined} key={option.id} className={`chooser-option chooser-${option.id}`}
      onNavigate={() => !features[option.id] && administrator ? onAdmin() : onSelect(option.id)} aria-label={`${features[option.id] ? 'Open' : administrator ? 'Manage access to' : 'Request access to'} ${WORKSPACE_NAMES[option.id]}`}>
      <span className="chooser-icon" aria-hidden>
        {icons8.enabled && icons8.icons ? (
          <Icons8Icon name={option.id} size={24} />
        ) : (
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{option.id==='kite'?<><path d="M3 17l6-6 4 3 8-10"/><path d="M15 4h6v6"/></>:option.id==='radio'?<><rect x="3" y="8" width="18" height="13" rx="3"/><path d="M5 8l13-5M7 13h3"/><circle cx="16" cy="15" r="2.5"/></>:<><rect x="3" y="6" width="18" height="14" rx="3"/><path d="M8 2l4 4 4-4M9 23h6"/></>}</svg>
        )}
      </span><span className="chooser-copy"><strong>{WORKSPACE_NAMES[option.id]}</strong>
        {!features[option.id]&&<span className="chooser-status">{administrator?'Manage access':'Request access'}</span>}</span><span className="chooser-arrow" aria-hidden>{icons8.enabled && icons8.icons ? <Icons8Icon name="arrow-up-right" size={14} /> : '↗'}</span>
    </WorkspaceDestination>)}</div>
    {administrator && <WorkspaceDestination href="/administration" className="chooser-management" onNavigate={onAdmin}>
      {icons8.enabled && icons8.icons ? (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <Icons8Icon name="settings" size={18} />
          <strong>Administration</strong>
        </span>
      ) : (
        <span><strong>Administration</strong></span>
      )}
      <span aria-hidden>{icons8.enabled && icons8.icons ? <Icons8Icon name="arrow-up-right" size={14} /> : '↗'}</span>
    </WorkspaceDestination>}
  </div>;
}
export function WorkspaceDialog({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const { options: icons8 } = useIcons8Experience();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (open && !dialog.current?.open) dialog.current?.showModal(); else if (!open && dialog.current?.open) dialog.current.close(); }, [open]);
  if (typeof document === 'undefined') return null;
  return createPortal(<dialog className="workspace-dialog" ref={dialog} aria-label="Choose your workspace" onCancel={onClose} onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) { const bounds = event.currentTarget.getBoundingClientRect(); if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) onClose(); } }}>
    <button type="button" className="chooser-close" aria-label="Close workspace selector" onClick={onClose}>{icons8.enabled && icons8.icons ? <Icons8Icon name="close" size={16} /> : '✕'}</button>{children}
  </dialog>, document.body);
}
