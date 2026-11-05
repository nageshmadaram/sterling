import type {ReactNode} from 'react';
import './sdl.css';

/** A verified empty result differs from a failed request or disconnected source. */
export function DataState({title, detail, action}: {title: string; detail: string; action?: ReactNode}) {
  return <div className="sdl-data-state" role="status">
    <strong>{title}</strong><p>{detail}</p>{action}
  </div>;
}
