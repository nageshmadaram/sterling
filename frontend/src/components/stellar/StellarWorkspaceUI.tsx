import {StudioOverflow} from '../../studio/StudioOverflow';
import {useStudioSurface} from '../../studio/useStudioSurface';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {Children,isValidElement,useId, useRef, type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {useModalLayer} from '../../hooks/useModalLayer';
import {StellarBadge, StellarSkeleton, type StellarTone} from './StellarUI';
import {useObservationFreshness, STELLAR_ACCOUNT_MAX_AGE_MS} from './useObservationFreshness';

export function StellarSectionTabs<T extends string>({label, value, options, onChange, panelId}: {
  label: string; value: T; options: readonly {id: T; label: string; icon?: string}[];
  onChange: (value: T) => void; panelId: string;
}) {
  const id = useId();
  return <div className="st-section-tabs" role="tablist" aria-label={label}>
    {options.map((option, index) => <button type="button" key={option.id} role="tab"
      id={`${id}-${option.id}`} aria-selected={value === option.id} aria-controls={panelId}
      tabIndex={value === option.id ? 0 : -1} onClick={() => onChange(option.id)}
      onKeyDown={event => {
        if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
        event.preventDefault();
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1
          : (index + (event.key === 'ArrowRight' ? 1 : -1) + options.length) % options.length;
        onChange(options[next].id);
        event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[next]?.focus();
      }}>{option.icon && <Glyph name={option.icon} size={15}/>}<span>{option.label}</span></button>)}
  </div>;
}

export type StellarSummaryMetric = {label: string; value: ReactNode; detail?: string; tone?: StellarTone};
export function StellarSummary({label, items}: {label: string; items: readonly StellarSummaryMetric[]}) {
  const studio=!!useStudioSurface()['data-edition'];
  const short:Record<string,string>={'Open positions':'Open','Closed positions':'Closed','Cancelled / rejected':'Issues','Current value':'Value',"Day’s P&L":'Today','Total P&L':'P&L'};
  return <dl className="st-summary-strip" aria-label={label}>
    {items.map(item => <div key={item.label} data-tone={item.tone || 'neutral'}><dt aria-label={item.label}>{studio?(short[item.label]||item.label):item.label}</dt>
      <dd>{item.value}{item.detail && <p>{item.detail}</p>}</dd></div>)}
  </dl>;
}

export function StellarToolbar({title, count, children}: {title: string; count?: ReactNode; children?: ReactNode}) {
  const studio=!!useStudioSurface()['data-edition'];
  const actions=Children.toArray(children);
  const secondary=actions.filter(child=>{
    if(!isValidElement(child)||child.type!=='button')return false;
    const props=child.props as {className?:string;'data-stellar-variant'?:string};
    return !('data-stellar-variant' in props)&&!props.className?.split(/\s+/).includes('st-button-primary');
  });
  const primary=actions.filter(child=>!secondary.includes(child));
  return <header className="st-ledger-toolbar"><div className="st-ledger-title">
    <h2>{title}</h2>{count !== undefined && <StellarBadge>{count}</StellarBadge>}</div><div className="st-ledger-actions">{studio?<>{primary}{secondary.length>0&&<StudioOverflow label={`${title} actions`} compact>{secondary}</StudioOverflow>}</>:children}</div></header>;
}

/** This describes the existing query observation, never a new transport or safety state. */
export function StellarSnapshot({updatedAt, error, fetching, hasData, maxAge = STELLAR_ACCOUNT_MAX_AGE_MS}: {updatedAt: number; error?: unknown; fetching?: boolean; hasData: boolean; maxAge?: number}) {
  const studio=!!useStudioSurface()['data-edition'];
  const fresh = useObservationFreshness(updatedAt, maxAge);
  const label = !hasData ? error ? 'Unavailable' : 'Awaiting data' : error || !fresh ? (studio?'Saved data':'Last known snapshot') : (studio?'Broker data':'Broker snapshot');
  return <span className="st-snapshot" title={hasData && updatedAt > 0 ? `Last successful fetch: ${new Date(updatedAt).toLocaleString()}` : 'No successful fetch time available'}>
    <StellarBadge tone={error || (hasData && !fresh) ? 'warning' : 'neutral'} dot>{label}</StellarBadge>
    {fetching && <span role="status">Refreshing…</span>}
  </span>;
}

export function StellarQueryState({label, hasData, error, fetching, retry}: {label: string; hasData: boolean; error?: unknown; fetching?: boolean; retry?: () => unknown}) {
  const studio=!!useStudioSurface()['data-edition'];
  if (hasData && !error) return null;
  if (!error) return <div className="st-read-loading"><p role="status">Loading {label}…</p><StellarSkeleton lines={4}/></div>;
  return <div className="st-read-error" role="alert"><strong>{label} unavailable{studio?'':'.'}</strong><p>{hasData ? (studio?'Showing saved data. Values may have changed.':'Showing the last known snapshot. Values may have changed.') : (studio?'No data received.':'No successful response is available. An empty result has not been established.')}</p>
    {typeof retry === 'function' && <button type="button" className="st-button" disabled={fetching} onClick={() => void retry()}>{studio?'Retry':`Retry ${label}`}</button>}</div>;
}

/** Dialog behavior is shared with the existing account and command overlays. */
export function StellarDialog({title, caption, onClose, children}: {title: string; caption?: string; onClose: () => void; children: ReactNode}) {
  const surface=useStudioSurface();
  const ref = useRef<HTMLElement>(null);
  const id = useId();
  useModalLayer(true, ref, onClose);
  useMobileBackLayer(true, onClose, 'stellar-details');
  return createPortal(<div {...surface} className="st-modal-backdrop st-dialog-backdrop" onMouseDown={event => {if (event.target === event.currentTarget) onClose();}}>
    <section ref={ref} className="st-dialog st-detail-inspector" role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}>
      <header><div>{!surface['data-edition']&&<p className="st-eyebrow">POSITION DETAILS</p>}<h2 id={id}>{title}</h2>{caption && <p>{caption}</p>}</div>
        <button type="button" className="st-icon-button" aria-label="Close position details" onClick={onClose}><Glyph name="close" size={18}/></button></header>
      <div className="st-dialog-content">{children}</div>
    </section>
  </div>, document.body);
}
