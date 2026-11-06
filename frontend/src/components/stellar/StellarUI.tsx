import {useId, useState, type ReactNode} from 'react';
import {Glyph} from '../../art/glyphs/Glyph';

export type StellarTone = 'neutral' | 'positive' | 'negative' | 'warning';
export function StellarBadge({children, tone = 'neutral', dot = false}: {children: ReactNode; tone?: StellarTone; dot?: boolean}) {
  return <span className="st-badge" data-tone={tone}>{dot && <i aria-hidden="true"/>}{children}</span>;
}
export function StellarCard({index, title, caption, action, className = '', children}: {index?: string; title: string; caption?: string; action?: ReactNode; className?: string; children: ReactNode}) {
  return <section className={`st-card ${className}`} aria-label={title}>
    <header className="st-card-head"><div>{index && <span className="st-index">{index}</span>}<div><h2>{title}</h2>{caption && <p>{caption}</p>}</div></div>{action}</header>
    {children}
  </section>;
}
export function StellarSkeleton({lines = 3}: {lines?: number}) {
  return <div className="st-skeleton" role="status" aria-label="Loading data"><span className="st-sr-only">Loading data</span>{Array.from({length:lines}, (_, index) => <i key={index}/>)}</div>;
}
export function StellarEmpty({icon = 'data', title, detail, action}: {icon?: string; title: string; detail: string; action?: ReactNode}) {
  return <div className="st-empty" role="status"><span className="st-empty-icon"><Glyph name={icon} size={22}/></span><h3>{title}</h3><p>{detail}</p>{action}</div>;
}
export function StellarInfo({label, children}: {label: string; children: ReactNode}) {
  const id = useId();
  const [dismissed,setDismissed] = useState(false);
  return <span className="st-info" onMouseEnter={() => setDismissed(false)} onFocus={() => setDismissed(false)} onKeyDown={event => {if(event.key === 'Escape') {event.stopPropagation();setDismissed(true);}}}><button type="button" aria-label={label} aria-describedby={id}><Glyph name="info" size={14}/></button><span role="tooltip" id={id} hidden={dismissed}>{children}</span></span>;
}
export function StellarSegmented<T extends string>({label, value, options, onChange}: {label: string; value: T; options: readonly {id: T; label: string; icon?: string; disabled?: boolean}[]; onChange: (value: T) => void}) {
  return <div className="st-segmented" role="group" aria-label={label} onKeyDown={event => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
    event.preventDefault();
    const enabled = options.filter(option => !option.disabled);
    const current = Math.max(0, enabled.findIndex(option => option.id === value));
    const index = event.key === 'Home' ? 0 : event.key === 'End' ? enabled.length - 1 : (current + (event.key === 'ArrowRight' ? 1 : -1) + enabled.length) % enabled.length;
    if (!enabled[index]) return;
    onChange(enabled[index].id);
    event.currentTarget.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')[index]?.focus();
  }}>{options.map(option => <button type="button" key={option.id} aria-pressed={value === option.id} disabled={option.disabled} onClick={() => onChange(option.id)}>{option.icon && <Glyph name={option.icon} size={14}/>}<span>{option.label}</span></button>)}</div>;
}
export const stellarNumber = (value: number | null, currency = false) => value === null ? '—' : `${currency ? '₹' : ''}${value.toLocaleString('en-IN', {maximumFractionDigits:2})}`;
export function StellarMeter({label, value, max, tone = 'neutral'}: {label: string; value: number | null; max: number | null; tone?: StellarTone}) {
  const known = value !== null && max !== null && Number.isFinite(value) && Number.isFinite(max) && max > 0;
  const percentage = known ? Math.max(0, Math.min(100, value / max * 100)) : 0;
  return <div className="st-meter" data-tone={tone}><div><span>{label}</span><output>{known ? `${percentage.toFixed(1)}%` : 'Unavailable'}</output></div><div className="st-meter-track" role={known ? 'meter' : undefined} aria-label={label} aria-valuenow={known ? percentage : undefined} aria-valuemin={known ? 0 : undefined} aria-valuemax={known ? 100 : undefined}><i style={{width:`${percentage}%`}}/></div></div>;
}
