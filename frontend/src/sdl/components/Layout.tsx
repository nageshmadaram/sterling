import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react';
import './sdl.css';

export interface ListRowProps {
  title: ReactNode;
  meta?: ReactNode;
  icon?: ReactNode;
  trailing?: ReactNode;
  /** Makes the whole row one 44px+ button. */
  onClick?: () => void;
}

/** One line of a list: icon, title, meta, trailing control. */
export function ListRow({ title, meta, icon, trailing, onClick }: ListRowProps) {
  const body = (
    <>
      {icon && <span className="sdl-row__icon" aria-hidden="true">{icon}</span>}
      <span className="sdl-row__text"><span className="sdl-row__title">{title}</span>{meta && <span className="sdl-row__meta">{meta}</span>}</span>
      {trailing && <span className="sdl-row__trailing">{trailing}</span>}
    </>
  );
  return onClick ? <button type="button" className="sdl-row" onClick={onClick}>{body}</button> : <div className="sdl-row">{body}</div>;
}

export function Card({ children, flush, className }: { children: ReactNode; flush?: boolean; className?: string }) {
  return <div className={['sdl-card', flush && 'sdl-card--flush', className].filter(Boolean).join(' ')}>{children}</div>;
}

export interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  help?: string;
  error?: string;
}

type FieldFrameProps = {label: string; help?: string; error?: string; id: string; children: ReactNode};

function FieldFrame({label, help, error, id, children}: FieldFrameProps) {
  return <div className={`sdl-field${error ? ' sdl-field--invalid' : ''}`}>
    <label className="sdl-field__label" htmlFor={id}>{label}</label>
    {children}
    {error ? <span id={`${id}-error`} className="sdl-field__error">{error}</span>
      : help && <span id={`${id}-help`} className="sdl-field__help">{help}</span>}
  </div>;
}

/** Label above, input, then help or error. The error is announced with the input. */
export function Field({ label, help, error, id, className, 'aria-describedby': describedBy, ...input }: FieldProps) {
  const auto = useId();
  const inputId = id ?? auto;
  return (
    <FieldFrame label={label} help={help} error={error} id={inputId}>
      <input {...input} id={inputId} className={['sdl-field__control', className].filter(Boolean).join(' ')}
        aria-invalid={error ? true : input['aria-invalid']} aria-describedby={[describedBy, error ? `${inputId}-error` : help ? `${inputId}-help` : undefined].filter(Boolean).join(' ') || undefined} />
    </FieldFrame>
  );
}

export interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  help?: string;
  error?: string;
}

export function SelectField({label, help, error, id, className, 'aria-describedby': describedBy, ...select}: SelectFieldProps) {
  const auto = useId();
  const selectId = id ?? auto;
  return <FieldFrame label={label} help={help} error={error} id={selectId}>
    <select {...select} id={selectId} className={['sdl-field__control', className].filter(Boolean).join(' ')}
      aria-invalid={error ? true : select['aria-invalid']} aria-describedby={[describedBy, error ? `${selectId}-error` : help ? `${selectId}-help` : undefined].filter(Boolean).join(' ') || undefined}/>
  </FieldFrame>;
}

export interface TextAreaFieldProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  help?: string;
  error?: string;
}

export function TextAreaField({label, help, error, id, className, 'aria-describedby': describedBy, ...textarea}: TextAreaFieldProps) {
  const auto = useId();
  const textareaId = id ?? auto;
  return <FieldFrame label={label} help={help} error={error} id={textareaId}>
    <textarea {...textarea} id={textareaId} className={['sdl-field__control', className].filter(Boolean).join(' ')}
      aria-invalid={error ? true : textarea['aria-invalid']} aria-describedby={[describedBy, error ? `${textareaId}-error` : help ? `${textareaId}-help` : undefined].filter(Boolean).join(' ') || undefined}/>
  </FieldFrame>;
}

export type SuggestionOption = string | {value: string; label?: string};

export interface SuggestionFieldProps extends Omit<FieldProps, 'list'> {
  suggestions: readonly SuggestionOption[];
}

/** Native datalist suggestions keep input behavior and keyboard support in the browser. */
export function SuggestionField({suggestions, ...field}: SuggestionFieldProps) {
  const listId = useId();
  return <>
    <Field {...field} list={listId}/>
    <datalist id={listId}>
      {suggestions.map((suggestion, index) => {
        const option = typeof suggestion === 'string' ? {value: suggestion} : suggestion;
        return <option key={`${index}-${option.value}`} value={option.value} label={option.label}/>;
      })}
    </datalist>
  </>;
}
