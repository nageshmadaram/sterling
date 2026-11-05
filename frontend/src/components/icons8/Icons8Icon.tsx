import React from 'react';
import { useIcons8Experience } from '../../store/useIcons8Experience';
import { POPULAR_LINE_AWESOME_PATHS, getLineAwesomeSvgUrl } from './lineAwesomeCatalog';

export type Icons8Glyph =
  | 'home'
  | 'dashboard'
  | 'signals'
  | 'watchlist'
  | 'terminal'
  | 'replay'
  | 'astro'
  | 'pcr'
  | 'orders'
  | 'holdings'
  | 'positions'
  | 'markets'
  | 'more'
  | 'data'
  | 'backtest'
  | 'settings'
  | 'connect'
  | 'help'
  | 'changelog'
  | 'todo'
  | 'pr-report'
  | 'pull-requests'
  | 'radio'
  | 'echo'
  | 'antenna'
  | 'tv'
  | 'space'
  | 'kite'
  | 'trading'
  | 'play'
  | 'pause'
  | 'forward'
  | 'backward'
  | 'shuffle'
  | 'surprise'
  | 'repeat'
  | 'volume'
  | 'volume-mute'
  | 'timer'
  | 'wind-down'
  | 'search'
  | 'heart'
  | 'basket'
  | 'bell'
  | 'fullscreen'
  | 'minimize'
  | 'maximize'
  | 'restore'
  | 'half'
  | 'close'
  | 'grid'
  | 'list'
  | 'sparkles'
  | 'spark'
  | 'arrow-up-right'
  | 'external'
  | 'arrow-right'
  | 'arrow-left'
  | 'alert'
  | 'refresh'
  | 'plus'
  | 'filter'
  | 'sort'
  | 'calendar'
  | 'user'
  | 'lock'
  | 'music'
  | 'photo'
  | 'shield'
  | 'sliders'
  | 'depth'
  | 'chart'
  | 'graph'
  | 'bars'
  | 'candlestick'
  | 'indicator'
  | 'crosshair'
  | 'trendline'
  | 'beacon'
  | 'trash'
  | 'pin'
  | 'check'
  | 'account'
  | 'command'
  | 'move-up'
  | 'move-down';

export interface Icons8IconProps {
  name: Icons8Glyph | string;
  size?: number;
  color?: string;
  className?: string;
  style?: React.CSSProperties;
}

export function renderIcons8Path(name: string) {
  switch (name) {
    case 'home':
    case 'dashboard':
      return (
        <>
          <path d="M3 10.5 L12 3 L21 10.5 V19.5 A1.5 1.5 0 0 1 19.5 21 H15 V14 H9 V21 H4.5 A1.5 1.5 0 0 1 3 19.5 Z" />
          <line x1="9" y1="21" x2="15" y2="21" />
        </>
      );
    case 'signals':
      return (
        <>
          <path d="M3 17 L8.5 11 L13 15 L21 6" />
          <polyline points="16 6 21 6 21 11" />
          <circle cx="8.5" cy="11" r="1.5" fill="currentColor" stroke="none" />
          <circle cx="13" cy="15" r="1.5" fill="currentColor" stroke="none" />
          <circle cx="21" cy="6" r="1.5" fill="currentColor" stroke="none" />
        </>
      );
    case 'watchlist':
      return (
        <>
          <path d="M4 6 H20 M4 11 H20 M4 16 H11" />
          <polygon
            points="18,13.5 19.2,16 22,16.4 20,18.3 20.5,21 18,19.7 15.5,21 16,18.3 14,16.4 16.8,16"
            fill="currentColor"
            stroke="none"
          />
        </>
      );
    case 'terminal':
      return (
        <>
          <rect x="3" y="4" width="18" height="16" rx="2.5" />
          <path d="M7 9 L11 12 L7 15" />
          <line x1="13" y1="16" x2="17" y2="16" strokeWidth="2.5" />
        </>
      );
    case 'replay':
      return (
        <>
          <path d="M3.5 12 A8.5 8.5 0 1 0 5.8 6.5 L3.5 8.5" />
          <polyline points="3.5 3.5 3.5 8.5 8.5 8.5" />
          <polygon points="10.5,9.5 10.5,14.5 14.5,12" fill="currentColor" stroke="none" />
        </>
      );
    case 'astro':
      return (
        <>
          <circle cx="12" cy="12" r="9" />
          <path d="M12 3 A9 9 0 0 0 12 21 A9 9 0 0 1 12 3" fill="currentColor" opacity="0.25" />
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
    case 'more':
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
    case 'connect':
      return (
        <>
          <circle cx="12" cy="12" r="3.2" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </>
      );
    case 'help':
      return (
        <>
          <circle cx="12" cy="12" r="9.5" />
          <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
          <circle cx="12" cy="17" r="0.75" fill="currentColor" stroke="none" />
        </>
      );
    case 'todo':
      // Sterling original: a card with two checked rows.
      return (
        <>
          <rect x="4" y="4" width="16" height="16" rx="2.5" />
          <path d="M7.5 9l1.5 1.5 3-3" />
          <path d="M14 9.5h3" />
          <path d="M7.5 15l1.5 1.5 3-3" />
          <path d="M14 15.5h3" />
        </>
      );
    case 'changelog':
      return (
        <>
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" />
          <line x1="8" y1="13" x2="16" y2="13" />
          <line x1="8" y1="17" x2="13" y2="17" />
        </>
      );
    case 'pr-report':
    case 'pull-requests':
      return (
        <>
          <circle cx="18" cy="18" r="3" />
          <circle cx="6" cy="6" r="3" />
          <circle cx="6" cy="18" r="3" />
          <path d="M6 9v6" />
          <path d="M18 15V9a3 3 0 0 0-3-3h-6" />
        </>
      );
    case 'radio':
    case 'echo':
    case 'antenna':
      // An identifiable broadcast tower: transmitter, tripod legs, crossbar
      // and two concentric wave pairs, all within the 24px viewBox.
      return (
        <>
          <circle cx="12" cy="5.5" r="1.6" fill="currentColor" stroke="none" />
          <path d="M12 7.2V9M12 9L7 21M12 9l5 12M8.7 17h6.6M7 21h10" />
          <path d="M9 3.6C7.4 5 7.4 7.5 9 8.8M15 3.6c1.6 1.4 1.6 3.9 0 5.2" />
          <path d="M6 2C3 4.3 3 8.4 6 11M18 2c3 2.3 3 6.4 0 9" />
        </>
      );
    case 'tv':
    case 'space':
      return (
        <>
          <rect x="2" y="6" width="20" height="13" rx="2" />
          <line x1="8" y1="22" x2="16" y2="22" />
          <line x1="12" y1="19" x2="12" y2="22" />
          <polyline points="7 2 12 6 17 2" />
        </>
      );
    case 'kite':
    case 'trading':
      // Legible 24px financial chart: visible X/Y axes, three ascending
      // candlesticks with individual wicks, and a separate rising trend arrow.
      // Keep the same geometry in chooser and all other workspace selectors.
      return (
        <>
          <path d="M3 3.5V21h18" opacity="0.45" strokeWidth="1.35" />
          <path d="M7 9v10M12.5 5.5v11M18 2.5v10" strokeWidth="1.6" />
          <rect x="5.2" y="11.5" width="3.6" height="5" rx="0.45"
            fill="currentColor" fillOpacity="0.85" stroke="none" />
          <rect x="10.7" y="8.4" width="3.6" height="4.6" rx="0.45"
            fill="none" stroke="currentColor" strokeWidth="1.55" />
          <rect x="16.2" y="5" width="3.6" height="4.5" rx="0.45"
            fill="none" stroke="currentColor" strokeWidth="1.55" />
          <path d="M4.5 20l3.5-1.4 4.5 0.9 8-6.5M17.5 13h3v3"
            strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </>
      );
    case 'play':
      return <polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none" />;
    case 'pause':
      return (
        <>
          <rect x="6" y="4" width="4.5" height="16" rx="1.5" fill="currentColor" stroke="none" />
          <rect x="13.5" y="4" width="4.5" height="16" rx="1.5" fill="currentColor" stroke="none" />
        </>
      );
    case 'forward':
      return (
        <>
          <polygon points="5 4 15 12 5 20 5 4" fill="currentColor" stroke="none" />
          <line x1="19" y1="5" x2="19" y2="19" strokeWidth="2.5" />
        </>
      );
    case 'backward':
      return (
        <>
          <polygon points="19 20 9 12 19 4 19 20" fill="currentColor" stroke="none" />
          <line x1="5" y1="5" x2="5" y2="19" strokeWidth="2.5" />
        </>
      );
    case 'shuffle':
    case 'surprise':
    case 'random':
      return (
        <>
          <path d="M16 3h5v5" />
          <line x1="4" y1="20" x2="21" y2="3" />
          <path d="M21 16v5h-5" />
          <path d="M15 15l6 6" />
          <path d="M4 4l5 5" />
        </>
      );
    case 'repeat':
      return (
        <>
          <polyline points="17 1 21 5 17 9" />
          <path d="M3 11V9a4 4 0 0 1 4-4h14" />
          <polyline points="7 23 3 19 7 15" />
          <path d="M21 13v2a4 4 0 0 1-4 4H3" />
        </>
      );
    case 'timer':
    case 'wind-down':
      return (
        <>
          <circle cx="12" cy="13" r="8.5" />
          <polyline points="12 8 12 13 15.5 15" />
          <path d="M10 2h4" />
        </>
      );
    case 'search':
      return (
        <>
          <circle cx="10.5" cy="10.5" r="7.5" />
          <line x1="16.5" y1="16.5" x2="21.5" y2="21.5" strokeWidth="2.5" />
        </>
      );
    case 'heart':
      return (
        <path
          d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"
          fill="currentColor"
          fillOpacity="0.25"
        />
      );
    case 'basket':
      return (
        <>
          <path d="M6 3L3 7v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V7l-3-4z" />
          <line x1="3" y1="7" x2="21" y2="7" />
          <path d="M16 11a4 4 0 0 1-8 0" />
        </>
      );
    case 'bell':
      return (
        <>
          <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </>
      );
    case 'fullscreen':
      return <path d="M8 3H3v5M16 3h5v5M21 16v5h-5M8 21H3v-5" />;
    case 'minimize':
      return <line x1="5" y1="18" x2="19" y2="18" strokeWidth="2.5" />;
    case 'maximize':
      return <rect x="3.5" y="3.5" width="17" height="17" rx="2.5" />;
    case 'restore':
      return (
        <>
          <rect x="4" y="8" width="12" height="12" rx="2" />
          <path d="M8 4h10a2 2 0 0 1 2 2v10" />
        </>
      );
    case 'half':
      return (
        <>
          <rect x="3" y="4" width="18" height="16" rx="2" />
          <line x1="12" y1="4" x2="12" y2="20" />
          <path d="M3 4h9v16H3z" fill="currentColor" opacity="0.25" stroke="none" />
        </>
      );
    case 'grid':
      return (
        <>
          <rect x="3" y="3" width="7" height="7" rx="1.5" />
          <rect x="14" y="3" width="7" height="7" rx="1.5" />
          <rect x="3" y="14" width="7" height="7" rx="1.5" />
          <rect x="14" y="14" width="7" height="7" rx="1.5" />
        </>
      );
    case 'list':
      return (
        <>
          <line x1="8" y1="6" x2="21" y2="6" />
          <line x1="8" y1="12" x2="21" y2="12" />
          <line x1="8" y1="18" x2="21" y2="18" />
          <circle cx="4" cy="6" r="1.2" fill="currentColor" stroke="none" />
          <circle cx="4" cy="12" r="1.2" fill="currentColor" stroke="none" />
          <circle cx="4" cy="18" r="1.2" fill="currentColor" stroke="none" />
        </>
      );
    case 'close':
      return (
        <>
          <line x1="18" y1="6" x2="6" y2="18" />
          <line x1="6" y1="6" x2="18" y2="18" />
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
          <rect x="3" y="3" width="18" height="18" rx="2.5" />
          <circle cx="8.5" cy="8.5" r="1.5" />
          <polyline points="21 15 16 10 5 21" />
        </>
      );
    case 'shield':
      return <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />;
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
    case 'depth':
      return (
        <>
          <line x1="8" y1="6" x2="21" y2="6" />
          <line x1="8" y1="12" x2="21" y2="12" />
          <line x1="8" y1="18" x2="21" y2="18" />
          <line x1="3" y1="6" x2="3.01" y2="6" strokeWidth="2.5" />
          <line x1="3" y1="12" x2="3.01" y2="12" strokeWidth="2.5" />
          <line x1="3" y1="18" x2="3.01" y2="18" strokeWidth="2.5" />
        </>
      );
    case 'chart':
      return <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />;
    case 'graph':
      return (
        <>
          <path d="M3 20 H21" />
          <path d="M4 16 L9 11 L13 14 L20 6" />
          <polyline points="16 6 20 6 20 10" />
        </>
      );
    case 'bars':
      return (
        <>
          <line x1="18" y1="20" x2="18" y2="4" strokeWidth="2.5" />
          <line x1="12" y1="20" x2="12" y2="10" strokeWidth="2.5" />
          <line x1="6" y1="20" x2="6" y2="14" strokeWidth="2.5" />
        </>
      );
    case 'candlestick':
      return (
        <>
          <line x1="7" y1="3" x2="7" y2="6" />
          <rect x="4" y="6" width="6" height="10" rx="1" fill="currentColor" fillOpacity="0.2" />
          <line x1="7" y1="16" x2="7" y2="21" />
          <line x1="17" y1="3" x2="17" y2="9" />
          <rect x="14" y="9" width="6" height="8" rx="1" fill="currentColor" fillOpacity="0.8" />
          <line x1="17" y1="17" x2="17" y2="21" />
        </>
      );
    case 'indicator':
      return (
        <>
          <path d="M3 12 C6 6 9 6 12 12 S18 18 21 12" />
          <line x1="3" y1="12" x2="21" y2="12" strokeDasharray="2 3" opacity="0.6" />
        </>
      );
    case 'crosshair':
      return (
        <>
          <circle cx="12" cy="12" r="8" />
          <line x1="12" y1="2" x2="12" y2="7" />
          <line x1="12" y1="17" x2="12" y2="22" />
          <line x1="2" y1="12" x2="7" y2="12" />
          <line x1="17" y1="12" x2="22" y2="12" />
          <circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none" />
        </>
      );
    case 'trendline':
      return (
        <>
          <line x1="4" y1="19" x2="20" y2="5" strokeWidth="2" />
          <circle cx="4" cy="19" r="2" fill="currentColor" stroke="none" />
          <circle cx="20" cy="5" r="2" fill="currentColor" stroke="none" />
        </>
      );
    case 'beacon':
      return (
        <>
          <circle cx="12" cy="12" r="3" fill="currentColor" />
          <circle cx="12" cy="12" r="7" strokeOpacity="0.6" />
          <circle cx="12" cy="12" r="10" strokeOpacity="0.3" strokeDasharray="3 3" />
        </>
      );
    case 'trash':
      return (
        <>
          <polyline points="3 6 5 6 21 6" />
          <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
        </>
      );
    case 'pin':
      return (
        <>
          <line x1="12" y1="17" x2="12" y2="22" />
          <path d="M5 17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.6V6a3 3 0 0 0-3-3h0a3 3 0 0 0-3 3v4.6a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24Z" />
        </>
      );
    case 'spark':
      return <path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8z" fill="currentColor" stroke="none" />;
    case 'arrow-up-right':
    case 'external':
      return (
        <>
          <line x1="7" y1="17" x2="17" y2="7" />
          <polyline points="7 7 17 7 17 17" />
        </>
      );
    case 'arrow-right':
      return (
        <>
          <line x1="5" y1="12" x2="19" y2="12" />
          <polyline points="12 5 19 12 12 19" />
        </>
      );
    case 'arrow-left':
      return (
        <>
          <line x1="19" y1="12" x2="5" y2="12" />
          <polyline points="12 19 5 12 12 5" />
        </>
      );
    case 'alert':
    case 'warning':
      return (
        <>
          <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
          <line x1="12" y1="9" x2="12" y2="13" />
          <line x1="12" y1="17" x2="12.01" y2="17" strokeWidth="2.5" />
        </>
      );
    case 'refresh':
      return (
        <>
          <polyline points="23 4 23 10 17 10" />
          <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
        </>
      );
    case 'plus':
      return (
        <>
          <line x1="12" y1="5" x2="12" y2="19" />
          <line x1="5" y1="12" x2="19" y2="12" />
        </>
      );
    case 'filter':
      return <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3" />;
    case 'sort':
      return (
        <>
          <line x1="11" y1="5" x2="6" y2="10" />
          <line x1="6" y1="10" x2="6" y2="3" />
          <line x1="13" y1="19" x2="18" y2="14" />
          <line x1="18" y1="14" x2="18" y2="21" />
        </>
      );
    case 'calendar':
      return (
        <>
          <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
          <line x1="16" y1="2" x2="16" y2="6" />
          <line x1="8" y1="2" x2="8" y2="6" />
          <line x1="3" y1="10" x2="21" y2="10" />
        </>
      );
    case 'account':
    case 'user':
      return (
        <>
          <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
          <circle cx="12" cy="7" r="4" />
        </>
      );
    case 'command':
      return (
        <>
          <rect x="3" y="4" width="18" height="16" rx="3" />
          <path d="M7 9l4 3-4 3" />
          <line x1="13" y1="15" x2="17" y2="15" />
        </>
      );
    case 'move-up':
      return <path d="M12 19V5M5 12l7-7 7 7" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />;
    case 'move-down':
      return <path d="M12 5v14M5 12l7 7 7-7" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />;
    case 'lock':
      return (
        <>
          <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
          <path d="M7 11V7a5 5 0 0 1 10 0v4" />
        </>
      );
    case 'check':
      return <polyline points="20 6 9 17 4 12" />;
    default:
      // An unknown glyph must not silently render a success checkmark.
      return (
        <>
          <circle cx="12" cy="12" r="9" />
          <path d="M9.5 9a2.6 2.6 0 0 1 5 1c0 1.7-2.5 2.1-2.5 3.8" />
          <circle cx="12" cy="17.5" r=".75" fill="currentColor" stroke="none" />
        </>
      );
  }
}

const LINE_AWESOME_MAPPINGS: Record<string, string> = {
  dashboard: 'chart-bar',
  charts: 'chart-line',
  chart: 'chart-line',
  graph: 'chart-line',
  bars: 'chart-bar',
  candlestick: 'chart-line',
  indicator: 'chart-area',
  crosshair: 'crosshairs',
  trendline: 'chart-line',
  beacon: 'broadcast-tower',
  market: 'chart-line',
  kite: 'chart-line',
  trading: 'chart-line',
  orders: 'wallet',
  wallet: 'wallet',
  settings: 'cog',
  tools: 'cog',
  tv: 'tv',
  space: 'tv',
  radio: 'broadcast-tower',
  echo: 'broadcast-tower',
  antenna: 'broadcast-tower',
  sparkles: 'bolt',
  search: 'search',
  bell: 'bell',
  check: 'check',
  close: 'times',
  times: 'times',
  surprise: 'random',
  shuffle: 'random',
  random: 'random',
};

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

  // Workspace brand identities must not become generic Line Awesome glyphs.
  // Keep the same candlesticks, antenna and TV drawing across the chooser,
  // media workspace switcher, fallback SVG and all configured icon themes.
  const cleanName = name.replace(/^la-/, '');
  const laTarget = LINE_AWESOME_MAPPINGS[name] || cleanName;
  const workspaceBrandIcon = ['kite', 'trading', 'radio', 'echo', 'antenna', 'tv', 'space'].includes(name);
  if (!workspaceBrandIcon && options.iconStyle === 'line-awesome' && POPULAR_LINE_AWESOME_PATHS[laTarget]) {
    return (
      <svg
        viewBox="0 0 32 32"
        width={size}
        height={size}
        fill={color}
        className={`icons8-icon icons8-la-${laTarget} ${className}`}
        style={{
          display: 'inline-block',
          verticalAlign: 'middle',
          flexShrink: 0,
          ...style,
        }}
        aria-hidden="true"
      >
        <path d={POPULAR_LINE_AWESOME_PATHS[laTarget]} />
      </svg>
    );
  }

  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      stroke={color}
      strokeWidth={options.iconStyle === 'material-rounded' ? 2.6 : options.iconStyle === 'ios-glyphs' ? 1.7 : 2}
      fill="none"
      strokeLinecap={options.iconStyle === 'fluent' ? 'square' : 'round'}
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
      {renderIcons8Path(name)}
    </svg>
  );
}
