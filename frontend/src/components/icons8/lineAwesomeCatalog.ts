import { LINE_AWESOME_ICON_FILES } from './lineAwesomeManifest';

/**
 * Line Awesome 1,500+ Vector Icon Catalog & Taxonomy (Icons8 Line Icons)
 * 100% Offline, bundled locally in frontend/public/vendor/line-awesome
 */

export interface LineAwesomeCategory {
  id: string;
  name: string;
  description: string;
  icons: string[];
}

export const LINE_AWESOME_CATEGORIES: LineAwesomeCategory[] = [
  {
    id: 'popular',
    name: 'Popular',
    description: 'Most frequently used interface and navigation icons',
    icons: [
      'angle-down', 'times', 'bars', 'plus', 'search', 'user', 'home',
      'angle-right', 'trash', 'bell', 'cog', 'edit', 'check', 'angle-left',
      'envelope', 'pen', 'minus', 'check-circle', 'eye', 'arrow-right',
      'arrow-left', 'users', 'arrow-up', 'trash-alt', 'paper-plane',
      'chart-bar', 'chart-line', 'chart-pie', 'wallet', 'bolt', 'sliders-h',
      'sync', 'shield-alt', 'broadcast-tower', 'tv', 'music', 'play', 'pause',
    ],
  },
  {
    id: 'finance',
    name: 'Finance & Trading',
    description: 'Trading charts, currency, portfolios, and market analysis',
    icons: [
      'chart-line', 'chart-bar', 'chart-pie', 'chart-area', 'wallet',
      'money-bill', 'money-bill-wave', 'coins', 'dollar-sign', 'euro-sign',
      'pound-sign', 'rupee-sign', 'yen-sign', 'balance-scale', 'credit-card',
      'piggy-bank', 'percentage', 'file-invoice-dollar', 'receipt', 'hand-holding-usd',
      'calculator', 'landmark', 'exchange-alt', 'level-up-alt', 'level-down-alt',
    ],
  },
  {
    id: 'navigation',
    name: 'Arrows & Navigation',
    description: 'Directional arrows, carets, chevrons and navigation markers',
    icons: [
      'angle-up', 'angle-down', 'angle-left', 'angle-right',
      'arrow-up', 'arrow-down', 'arrow-left', 'arrow-right',
      'chevron-up', 'chevron-down', 'chevron-left', 'chevron-right',
      'caret-up', 'caret-down', 'caret-left', 'caret-right',
      'long-arrow-alt-up', 'long-arrow-alt-down', 'long-arrow-alt-left', 'long-arrow-alt-right',
      'compass', 'crosshairs', 'location-arrow', 'map-marker-alt', 'route',
    ],
  },
  {
    id: 'audio_video',
    name: 'Audio & Video',
    description: 'Radio, media streaming, playback and audio engineering',
    icons: [
      'tv', 'broadcast-tower', 'music', 'headphones', 'microphone', 'volume-up',
      'volume-down', 'volume-mute', 'play', 'pause', 'stop', 'forward', 'backward',
      'step-forward', 'step-backward', 'random', 'redo', 'compact-disc', 'film',
      'video', 'satellite-dish', 'podcast', 'wave-square', 'sliders-h',
    ],
  },
  {
    id: 'code',
    name: 'Code & Development',
    description: 'APIs, consoles, git workflows, algorithms, and databases',
    icons: [
      'code', 'code-branch', 'terminal', 'bug', 'database', 'laptop-code',
      'file-code', 'server', 'microchip', 'network-wired', 'project-diagram',
      'sitemap', 'cubes', 'layer-group', 'cogs',
    ],
  },
  {
    id: 'security',
    name: 'Security & Access',
    description: 'Authentication, encryption, permissions and credentials',
    icons: [
      'shield-alt', 'lock', 'unlock', 'key', 'fingerprint', 'user-shield',
      'user-lock', 'user-secret', 'passport', 'id-badge', 'id-card',
    ],
  },
  {
    id: 'interfaces',
    name: 'Interfaces & Controls',
    description: 'Modals, toggles, menus, tabs and controls',
    icons: [
      'bars', 'ellipsis-h', 'ellipsis-v', 'th', 'th-large', 'th-list',
      'window-maximize', 'window-minimize', 'window-restore', 'window-close',
      'expand', 'compress', 'external-link-alt', 'cog', 'cogs', 'filter',
      'sort', 'sort-amount-up', 'sort-amount-down', 'search-plus', 'search-minus',
    ],
  },
  {
    id: 'status',
    name: 'Status & Alerts',
    description: 'Alert indicators, warnings, checkmarks and notifications',
    icons: [
      'bell', 'bell-slash', 'exclamation-circle', 'exclamation-triangle',
      'info-circle', 'question-circle', 'check-circle', 'times-circle',
      'spinner', 'circle-notch', 'sync', 'sync-alt', 'clock', 'hourglass',
    ],
  },
];

/** Popular icons dictionary with fast-path SVG paths for zero-network inline rendering */
export const POPULAR_LINE_AWESOME_PATHS: Record<string, string> = {
  'paper-plane': 'M 3.59375 5.34375 L 4.03125 7.21875 L 5.96875 16 L 4.03125 24.78125 L 3.59375 26.65625 L 5.375 25.9375 L 27.375 16.9375 L 29.65625 16 L 27.375 15.0625 L 5.375 6.0625 Z M 6.375 8.65625 L 21.90625 15 L 7.78125 15 Z M 7.78125 17 L 21.90625 17 L 6.375 23.34375 Z',
  'chart-bar': 'M 13 3 L 13 27 L 11 27 L 11 7 L 5 7 L 5 27 L 3 27 L 3 29 L 29 29 L 29 27 L 27 27 L 27 14 L 21 14 L 21 27 L 19 27 L 19 3 Z M 15 5 L 17 5 L 17 27 L 15 27 Z',
  'chart-line': 'M 3 3 L 3 29 L 29 29 L 29 27 L 5 27 L 5 3 Z M 24.28125 6.28125 L 17 13.5625 L 13.71875 10.28125 L 12.28125 11.71875 L 17 16.4375 L 25.71875 7.71875 Z',
  'search': 'M 19 3 C 13.488281 3 9 7.488281 9 13 C 9 15.394531 9.839844 17.589844 11.25 19.3125 L 3.28125 27.28125 L 4.71875 28.71875 L 12.6875 20.75 C 14.410156 22.160156 16.605469 23 19 23 C 24.511719 23 29 18.511719 29 13 C 29 7.488281 24.511719 3 19 3 Z M 19 5 C 23.429688 5 27 8.570313 27 13 C 27 17.429688 23.429688 21 19 21 C 14.570313 21 11 17.429688 11 13 C 11 8.570313 14.570313 5 19 5 Z',
  'cog': 'M 14 3 L 14 6.1875 C 13.292969 6.4375 12.628906 6.804688 12.03125 7.25 L 9.34375 5.6875 L 7.34375 9.15625 L 9.71875 11.28125 C 9.578125 12.011719 9.5 12.765625 9.5 13.53125 C 9.5 14.296875 9.578125 15.050781 9.71875 15.78125 L 7.34375 17.90625 L 9.34375 21.375 L 12.03125 19.8125 C 12.628906 20.257813 13.292969 20.625 14 20.875 L 14 24.0625 L 18 24.0625 L 18 20.875 C 18.707031 20.625 19.371094 20.257813 19.96875 19.8125 L 22.65625 21.375 L 24.65625 17.90625 L 22.28125 15.78125 C 22.421875 15.050781 22.5 14.296875 22.5 13.53125 C 22.5 12.765625 22.421875 12.011719 22.28125 11.28125 L 24.65625 9.15625 L 22.65625 5.6875 L 19.96875 7.25 C 19.371094 6.804688 18.707031 6.4375 18 6.1875 L 18 3 Z M 16 9.5 C 18.207031 9.5 20 11.292969 20 13.5 C 20 15.707031 18.207031 17.5 16 17.5 C 13.792969 17.5 12 15.707031 12 13.5 C 12 11.292969 13.792969 9.5 16 9.5 Z',
  'bell': 'M 16 3 C 14.34375 3 13 4.34375 13 6 L 13 6.1875 C 9.605469 7.574219 7 10.957031 7 15 L 7 21 L 5 23 L 5 25 L 27 25 L 27 23 L 25 21 L 25 15 C 25 10.957031 22.394531 7.574219 19 6.1875 L 19 6 C 19 4.34375 17.65625 3 16 3 Z M 16 5 C 16.554688 5 17 5.445313 17 6 L 17 6.65625 C 16.671875 6.621094 16.339844 6.601563 16 6.601563 C 15.660156 6.601563 15.328125 6.621094 15 6.65625 L 15 6 C 15 5.445313 15.445313 5 16 5 Z M 16 8.5 C 19.589844 8.5 23 11.410156 23 15 L 23 21.59375 L 24.40625 23 L 7.59375 23 L 9 21.59375 L 9 15 C 9 11.410156 12.410156 8.5 16 8.5 Z M 13 26 C 13 27.65625 14.34375 29 16 29 C 17.65625 29 19 27.65625 19 26 Z',
  'tv': 'M 8.875 3.59375 L 13.28125 8 L 4 8 C 2.34375 8 1 9.34375 1 11 L 1 25 C 1 26.65625 2.34375 28 4 28 L 28 28 C 29.65625 28 31 26.65625 31 25 L 31 11 C 31 9.34375 29.65625 8 28 8 L 18.71875 8 L 23.125 3.59375 L 21.71875 2.1875 L 16 7.90625 L 10.28125 2.1875 Z M 4 10 L 28 10 C 28.554688 10 29 10.445313 29 11 L 29 25 C 29 25.554688 28.554688 26 28 26 L 4 26 C 3.445313 26 3 25.554688 3 25 L 3 11 C 3 10.445313 3.445313 10 4 10 Z',
  'broadcast-tower': 'M 16 3 C 14.34375 3 13 4.34375 13 6 C 13 7.308594 13.847656 8.421875 15 8.8125 L 15 13.5625 L 10.40625 27 L 12.5 27 L 15.65625 17.78125 L 16 16.78125 L 16.34375 17.78125 L 19.5 27 L 21.59375 27 L 17 13.5625 L 17 8.8125 C 18.152344 8.421875 19 7.308594 19 6 C 19 4.34375 17.65625 3 16 3 Z M 16 5 C 16.554688 5 17 5.445313 17 6 C 17 6.554688 16.554688 7 16 7 C 15.445313 7 15 6.554688 15 6 C 15 5.445313 15.445313 5 16 5 Z M 16 10 C 13.792969 10 12 11.792969 12 14 C 12 14.554688 12.445313 15 13 15 C 13.554688 15 14 14.554688 14 14 C 14 12.894531 14.894531 12 16 12 C 17.105469 12 18 12.894531 18 14 C 18 14.554688 18.445313 15 19 15 C 19.554688 15 20 14.554688 20 14 C 20 11.792969 18.207031 10 16 10 Z',
  'check': 'M 28.28125 6.28125 L 11 23.5625 L 3.71875 16.28125 L 2.28125 17.71875 L 10.28125 25.71875 L 11 26.40625 L 11.71875 25.71875 L 29.71875 7.71875 Z',
  'times': 'M 5.71875 4.28125 L 4.28125 5.71875 L 14.5625 16 L 4.28125 26.28125 L 5.71875 27.71875 L 16 17.4375 L 26.28125 27.71875 L 27.71875 26.28125 L 17.4375 16 L 27.71875 5.71875 L 26.28125 4.28125 L 16 14.5625 Z',
  'bolt': 'M 17 3 L 7 17 L 15 17 L 12 29 L 24 14 L 16 14 Z M 16.25 6.28125 L 15.4375 12 L 20.46875 12 L 14.875 21.65625 L 15.75 19 L 10.59375 19 Z',
  'random': 'M 23 3 L 23 7 L 18.40625 7 L 18.125 7.5 L 14.5 13.96875 L 10.59375 7 L 4 7 L 4 9 L 9.40625 9 L 13.34375 16 L 9.40625 23 L 4 23 L 4 25 L 10.59375 25 L 19.59375 9 L 23 9 L 23 13 L 28 8 Z M 16.78125 18 L 15.625 20.0625 L 18.40625 25 L 23 25 L 23 29 L 28 24 L 23 19 L 23 23 L 19.59375 23 Z',
};

/** Get static URL for any Line Awesome SVG */
export function getLineAwesomeSvgUrl(name: string): string {
  const cleanName = name.replace(/^la-/, '').replace(/^(lar|las|lab)\s+la-/, '');
  const file = Object.prototype.hasOwnProperty.call(LINE_AWESOME_ICON_FILES, cleanName)
    ? LINE_AWESOME_ICON_FILES[cleanName]
    : LINE_AWESOME_ICON_FILES['question-circle'];
  return `/vendor/line-awesome/svg/${file}`;
}
