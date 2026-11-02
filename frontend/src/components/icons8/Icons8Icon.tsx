import React from 'react';
import { useIcons8Experience } from '../../store/useIcons8Experience';

export type Icons8Glyph =
  | 'dashboard'
  | 'astro'
  | 'pcr'
  | 'orders'
  | 'holdings'
  | 'positions'
  | 'markets'
  | 'data'
  | 'backtest'
  | 'settings'
  | 'help'
  | 'changelog'
  | 'pr-report'
  | 'sparkles'
  | 'music'
  | 'volume'
  | 'volume-mute'
  | 'photo'
  | 'shield'
  | 'sliders'
  | 'check';

interface Icons8IconProps {
  name: Icons8Glyph;
  size?: number;
  color?: string;
  className?: string;
  style?: React.CSSProperties;
}

export function Icons8Icon({
  name,
  size = 16,
  color = 'currentColor',
  className = '',
  style = {},
}: Icons8IconProps) {
  const { options } = useIcons8Experience();

  if (!options.enabled || !options.icons) {
    return null;
  }

  const renderPath = () => {
    switch (name) {
      case 'dashboard':
        return (
          <>
            <rect x="3" y="3" width="7" height="7" rx="1.5" />
            <rect x="14" y="3" width="7" height="7" rx="1.5" />
            <rect x="3" y="14" width="7" height="7" rx="1.5" />
            <rect x="14" y="14" width="7" height="7" rx="1.5" />
          </>
        );
      case 'astro':
        return (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M12 3 A9 9 0 0 0 12 21 A9 9 0 0 1 12 3" fill="currentColor" opacity="0.3" />
            <circle cx="12" cy="12" r="2.5" />
          </>
        );
      case 'pcr':
        return (
          <>
            <path d="M3 20 L7 13 L12 16 L17 9 L21 12" />
            <polyline points="17 9 21 9 21 13" />
            <line x1="3" y1="21" x2="21" y2="21" strokeOpacity="0.4" />
          </>
        );
      case 'orders':
        return (
          <>
            <rect x="4" y="3" width="16" height="18" rx="2" />
            <line x1="8" y1="8" x2="16" y2="8" />
            <line x1="8" y1="12" x2="14" y2="12" />
            <line x1="8" y1="16" x2="12" y2="16" />
          </>
        );
      case 'holdings':
        return (
          <>
            <path d="M4 7 L12 3 L20 7 L20 17 L12 21 L4 17 Z" />
            <line x1="12" y1="3" x2="12" y2="21" />
            <line x1="4" y1="7" x2="20" y2="17" />
          </>
        );
      case 'positions':
        return (
          <>
            <circle cx="12" cy="12" r="9" />
            <line x1="12" y1="3" x2="12" y2="7" />
            <line x1="12" y1="17" x2="12" y2="21" />
            <line x1="3" y1="12" x2="7" y2="12" />
            <line x1="17" y1="12" x2="21" y2="12" />
            <circle cx="12" cy="12" r="3" />
          </>
        );
      case 'markets':
        return (
          <>
            <circle cx="12" cy="12" r="9" />
            <ellipse cx="12" cy="12" rx="4" ry="9" />
            <line x1="3" y1="12" x2="21" y2="12" />
          </>
        );
      case 'data':
        return (
          <>
            <ellipse cx="12" cy="6" rx="8" ry="3" />
            <path d="M4 6 v6 c0 1.66 3.58 3 8 3 s8 -1.34 8 -3 V6" />
            <path d="M4 12 v6 c0 1.66 3.58 3 8 3 s8 -1.34 8 -3 V12" />
          </>
        );
      case 'backtest':
        return (
          <>
            <circle cx="12" cy="12" r="9" />
            <polyline points="12 7 12 12 16 14" />
          </>
        );
      case 'settings':
        return (
          <>
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </>
        );
      case 'help':
        return (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </>
        );
      case 'changelog':
        return (
          <>
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="16" y1="13" x2="8" y2="13" />
            <line x1="16" y1="17" x2="8" y2="17" />
          </>
        );
      case 'pr-report':
        return (
          <>
            <circle cx="18" cy="18" r="3" />
            <circle cx="6" cy="6" r="3" />
            <path d="M13 6h3a2 2 0 0 1 2 2v7" />
            <line x1="6" y1="9" x2="6" y2="21" />
          </>
        );
      case 'music':
        return (
          <>
            <path d="M9 18V5l12-2v13" />
            <circle cx="6" cy="18" r="3" />
            <circle cx="18" cy="16" r="3" />
          </>
        );
      case 'sparkles':
        return (
          <>
            <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z" fill="currentColor" opacity="0.2" />
            <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z" />
          </>
        );
      case 'volume':
        return (
          <>
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
            <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
            <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </>
        );
      case 'volume-mute':
        return (
          <>
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
            <line x1="23" y1="9" x2="17" y2="15" />
            <line x1="17" y1="9" x2="23" y2="15" />
          </>
        );
      case 'photo':
        return (
          <>
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <circle cx="8.5" cy="8.5" r="1.5" />
            <polyline points="21 15 16 10 5 21" />
          </>
        );
      case 'shield':
        return (
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        );
      case 'sliders':
        return (
          <>
            <line x1="4" y1="21" x2="4" y2="14" />
            <line x1="4" y1="10" x2="4" y2="3" />
            <line x1="12" y1="21" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12" y2="3" />
            <line x1="20" y1="21" x2="20" y2="16" />
            <line x1="20" y1="12" x2="20" y2="3" />
            <line x1="1" y1="14" x2="7" y2="14" />
            <line x1="9" y1="8" x2="15" y2="8" />
            <line x1="17" y1="16" x2="23" y2="16" />
          </>
        );
      case 'check':
      default:
        return <polyline points="20 6 9 17 4 12" />;
    }
  };

  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      stroke={color}
      strokeWidth="2"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`icons8-icon icons8-icon-${name} ${className}`}
      style={{
        display: 'inline-block',
        verticalAlign: 'middle',
        flexShrink: 0,
        ...style,
      }}
      aria-hidden="true"
    >
      {renderPath()}
    </svg>
  );
}
