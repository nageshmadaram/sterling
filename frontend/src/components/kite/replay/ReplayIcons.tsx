import React from 'react';
import { Glyph } from '../../../art/glyphs/Glyph';

/**
 * The replay dock's icon set.
 *
 * Replaces the emoji the previous surface used as iconography. Emoji do not
 * inherit `currentColor`, so they ignore the theme; they render with
 * platform-specific metrics, which breaks the tabular alignment the dense
 * tables depend on; and screen readers announce them verbatim ("chart
 * increasing button").
 *
 * Every glyph is 14×14 on `currentColor`, so colour and state come from the
 * button that hosts it. Shapes the app shares (play, close, window controls…)
 * are Sterling Glyphs, so the dock matches the rest of the workspace.
 */

type IconProps = {
  size?: number;
  className?: string;
};

/** A Sterling glyph with the dock's icon props. */
function glyph(name: string) {
  return function Icon({ size = 14, className }: IconProps) {
    return <Glyph name={name} size={size} className={className} />;
  };
}

function svg(path: React.ReactNode, filled = false) {
  return function Icon({ size = 14, className }: IconProps) {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        className={className}
        fill={filled ? 'currentColor' : 'none'}
        stroke="currentColor"
        strokeWidth={filled ? 0 : 1.75}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        focusable="false"
      >
        {path}
      </svg>
    );
  };
}

export const Play = glyph('play');
export const Pause = glyph('pause');
export const Stop = svg(<rect x="6" y="6" width="12" height="12" rx="1.5" />, true);
export const SkipStart = glyph('skip-previous');
export const SkipEnd = glyph('skip-next');
export const StepBack = svg(
  <>
    <path d="M11 7l-5 5 5 5" />
    <path d="M18 7l-5 5 5 5" />
  </>,
);
export const StepFwd = svg(
  <>
    <path d="M13 7l5 5-5 5" />
    <path d="M6 7l5 5-5 5" />
  </>,
);

export const Signal = glyph('bolt');
export const Trades = glyph('holdings');
export const Split = svg(
  <>
    <rect x="2.5" y="4.5" width="19" height="15" rx="2" />
    <path d="M12 4.5v15" />
  </>,
);
export const Export = glyph('download');
export const Calendar = glyph('calendar');
export const Filter = glyph('filter');
export const Target = glyph('target');
export const Close = glyph('close');
export const ChevronDown = glyph('chevron-down');
export const ChevronUp = glyph('chevron-up');
export const Alert = glyph('alert');

/* ── Window controls ─────────────────────────────────────────────────────── */

export const Minimise = glyph('minimize');
export const Half = glyph('half');
export const Expand = svg(
  <>
    <rect x="4" y="3" width="16" height="18" rx="2" />
    <path d="M12 7v10M8.5 10.5L12 7l3.5 3.5M8.5 13.5L12 17l3.5-3.5" />
  </>,
);
export const Overlay = glyph('maximize');
export const Fullscreen = glyph('fullscreen');
export const Restore = glyph('restore');

/** A six-dot drag affordance. Colour comes from the token, not a literal hex. */
export function DragGrip() {
  return (
    <span aria-hidden="true" className="rd-grip">
      {Array.from({ length: 6 }, (_, i) => (
        <span key={i} />
      ))}
    </span>
  );
}

/** Small inline spinner for the loading state. */
export function Spinner({ size = 12 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      className="rd-spinner"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M12 3a9 9 0 019 9" />
    </svg>
  );
}
