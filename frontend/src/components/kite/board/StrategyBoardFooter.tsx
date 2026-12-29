import {useStudioSurface} from '../../../studio/useStudioSurface';
import React, { useCallback, useId, useRef, useState, type ReactNode, type ReactElement } from 'react';
import { createPortal } from 'react-dom';
import { useMobileBackLayer } from '../../../hooks/useMobileBackLayer';
import { useModalLayer } from '../../../hooks/useModalLayer';

/** Keep status visible and move every original control into a reachable drawer. */
export function StrategyBoardFooter({ name, children, onReset }: {
  name: string; children: ReactNode; onReset?: () => void;
}) {
  const surface=useStudioSurface();
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLElement>(null);
  const panelId = useId();
  const close = useCallback(() => setOpen(false), []);
  useMobileBackLayer(open, close, 'strategy-info');
  useModalLayer(open, panelRef, close);
  const items = React.Children.toArray(children);
  const first = items[0] as ReactElement<{ children?: ReactNode }>;
  const controls = React.isValidElement(first) ? React.Children.toArray(first.props.children) : [];
  const secondary = controls.filter(c => !(React.isValidElement(c) && c.type === 'button'));
  if (name === 'SuperTrend') return <section className="sb-strategy-footer" aria-label={`${name} controls and information`}>{children}</section>;

  const interactive = (c: ReactNode): boolean => {
    if (!React.isValidElement<{ className?: string; children?: ReactNode; onClick?: unknown }>(c)) return false;
    if (typeof c.type === 'string' && ['button', 'a', 'select', 'input', 'label', 'details', 'summary'].includes(c.type)) return true;
    if (c.props.onClick || /help|scan-modes/.test(c.props.className ?? '')) return true;
    return React.Children.toArray(c.props.children).some(interactive);
  };
  const heavy = (c: ReactNode) => {
    if (!React.isValidElement<{ className?: string }>(c)) return true;
    const t = c.type as { name?: string; displayName?: string } | string;
    const typeName = typeof t === 'string' ? t : (t.displayName || t.name || '');
    return /History|Timeline|Ledger|ScanCost/.test(typeName) || (typeName === 'details' && /strategy-help/.test(c.props.className ?? ''));
  };
  const notes = secondary.filter(c => !interactive(c));
  notes.push(...items.slice(1).filter(c => !heavy(c) && (!interactive(c)
    || (React.isValidElement<{ role?: string }>(c) && c.props.role === 'alert'))));
  const hasHistory = name === 'Gamma Unwind';
  const label = hasHistory ? 'Gamma history and coverage' : `${name} options`;
  return <>
    <section className="sb-strategy-footer sb-strategy-notes" aria-label={`${name} status`}>
      <button type="button" className="sb-tool sb-strategy-options-trigger" aria-label={label}
        aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? panelId : undefined}
        onClick={() => setOpen(true)}>{hasHistory ? 'History & options' : 'Options'}</button>
      {!open && <div className="sb-strategy-status-copy">{notes}</div>}
    </section>
    {open && createPortal(<div {...surface} className="strategy-options-backdrop" onClick={e => { if (e.target === e.currentTarget) close(); }}>
      <section id={panelId} ref={panelRef} role="dialog" aria-modal="true" tabIndex={-1} aria-label={label} className="strategy-options-panel">
        <header><strong>{hasHistory ? 'Gamma history & coverage' : `${name} options`}</strong>
          <button type="button" aria-label="Close strategy options" onClick={close}>×</button>
        </header>
        <div className="strategy-options-body">
          <div className="strategy-option-controls">{first}</div>
          {items.slice(1)}
          {onReset && <button className="sb-strategy-reset" type="button" aria-label="Reset strategy view"
            title="Reset the view; keep configuration unchanged" onClick={onReset}>Reset view</button>}
        </div>
      </section>
    </div>, document.body)}
  </>;
}
