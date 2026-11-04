import { type KeyboardEvent, type ReactNode } from 'react';
import './sdl.css';

export interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  /** Accessible name when no visible label is linked with `labelledBy`. */
  label?: string;
  labelledBy?: string;
  disabled?: boolean;
  id?: string;
}

/** The only on/off switch. */
export function Switch({ checked, onChange, label, labelledBy, disabled, id }: SwitchProps) {
  return (
    <button id={id} type="button" role="switch" aria-checked={checked} aria-label={labelledBy ? undefined : label}
      aria-labelledby={labelledBy} disabled={disabled} className="sdl-switch" onClick={() => onChange(!checked)} />
  );
}

export type ChipTone = 'neutral' | 'accent' | 'ok' | 'warn' | 'critical' | 'info';

/** Status and category labels. Status tones carry a dot so colour is not the only signal. */
export function Chip({ tone = 'neutral', dot, children }: { tone?: ChipTone; dot?: boolean; children: ReactNode }) {
  const showDot = dot ?? (tone === 'ok' || tone === 'warn' || tone === 'critical');
  return <span className={`sdl-chip sdl-chip--${tone}`}>{showDot && <span className="sdl-chip__dot" aria-hidden="true" />}{children}</span>;
}

/** Arrow keys move between items of a group, as in native radio groups and tablists. */
function rovingKeys<T extends string>(event: KeyboardEvent<HTMLElement>, values: T[], current: T, choose: (v: T) => void, selector: string) {
  const keys: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
  let next = -1;
  if (event.key in keys) next = (values.indexOf(current) + keys[event.key] + values.length) % values.length;
  else if (event.key === 'Home') next = 0;
  else if (event.key === 'End') next = values.length - 1;
  if (next < 0) return;
  event.preventDefault();
  choose(values[next]);
  event.currentTarget.querySelectorAll<HTMLElement>(selector)[next]?.focus();
}

export interface SegmentedProps<T extends string> {
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: ReactNode }[];
  label: string;
  block?: boolean;
}

/** Choose one of 2–5 options in place (replaces mode chips and theme button grids). */
export function Segmented<T extends string>({ value, onChange, options, label, block }: SegmentedProps<T>) {
  return (
    <div role="radiogroup" aria-label={label} className={`sdl-seg${block ? ' sdl-seg--block' : ''}`}
      onKeyDown={e => rovingKeys(e, options.map(o => o.value), value, onChange, 'button')}>
      {options.map(o => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value}
          tabIndex={o.value === value ? 0 : -1} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

export interface TabsProps<T extends string> {
  value: T;
  onChange: (value: T) => void;
  tabs: { value: T; label: ReactNode }[];
  label: string;
  /** Prefix for tab/panel ids so panels can use aria-labelledby. */
  idPrefix: string;
}

/** Underline tabs. Pair each panel with `tabPanelProps(idPrefix, value)`. */
export function Tabs<T extends string>({ value, onChange, tabs, label, idPrefix }: TabsProps<T>) {
  return (
    <div role="tablist" aria-label={label} className="sdl-tabs"
      onKeyDown={e => rovingKeys(e, tabs.map(t => t.value), value, onChange, '[role="tab"]')}>
      {tabs.map(t => (
        <button key={t.value} type="button" role="tab" id={`${idPrefix}-tab-${t.value}`} aria-controls={`${idPrefix}-panel-${t.value}`}
          aria-selected={t.value === value} tabIndex={t.value === value ? 0 : -1} className="sdl-tab" onClick={() => onChange(t.value)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export const tabPanelProps = (idPrefix: string, value: string) => ({
  role: 'tabpanel' as const, id: `${idPrefix}-panel-${value}`, 'aria-labelledby': `${idPrefix}-tab-${value}`, tabIndex: 0,
});
