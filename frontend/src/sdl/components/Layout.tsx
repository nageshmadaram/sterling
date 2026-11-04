import { useId, type InputHTMLAttributes, type ReactNode } from 'react';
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

/** Label above, input, then help or error. The error is announced with the input. */
export function Field({ label, help, error, id, ...input }: FieldProps) {
  const auto = useId();
  const inputId = id ?? auto;
  const describe = error ? `${inputId}-error` : help ? `${inputId}-help` : undefined;
  return (
    <div className={`sdl-field${error ? ' sdl-field--invalid' : ''}`}>
      <label className="sdl-field__label" htmlFor={inputId}>{label}</label>
      <input id={inputId} className="sdl-field__control" aria-invalid={error ? true : undefined} aria-describedby={describe} {...input} />
      {error ? <span id={`${inputId}-error`} className="sdl-field__error">{error}</span>
        : help && <span id={`${inputId}-help`} className="sdl-field__help">{help}</span>}
    </div>
  );
}
