import type { SVGProps } from 'react';
import { GLYPHS } from './index';

export interface GlyphProps extends Omit<SVGProps<SVGSVGElement>, 'name'> {
  name: string;
  /** CSS pixel size of the square icon. Default 16. */
  size?: number | string;
  /** Stroke width in grid units. Default 1.75. */
  weight?: number;
  /** Accessible name; omit for decorative icons (then aria-hidden). */
  title?: string;
}

/** One Sterling glyph in currentColor. Unknown names render nothing. */
export function Glyph({ name, size = 16, weight = 1.75, title, className, ...rest }: GlyphProps) {
  const glyph = GLYPHS[name];
  if (!glyph) {
    if (import.meta.env?.DEV) console.warn(`Unknown Sterling glyph "${name}"`);
    return null;
  }
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={weight}
      strokeLinecap="round" strokeLinejoin="round" focusable="false"
      className={['sg-glyph', `sg-glyph--${name}`, className].filter(Boolean).join(' ')}
      role={title ? 'img' : undefined} aria-label={title} aria-hidden={title ? undefined : true} {...rest}>
      {glyph.stroke?.map((d, i) => <path key={`s${i}`} d={d} />)}
      {glyph.fill?.map((d, i) => <path key={`f${i}`} d={d} fill="currentColor" stroke="none" />)}
    </svg>
  );
}
