import {SDL_CONTROL_COLOR, isControlPreset} from '../sdl/tokens';
import {MAGIC_NEUTRAL_ROLES} from './magicTheme';
export {isControlPreset};

/** Compatibility map for domain-owned screens. No direction/study/order token is remapped. */
export function controlThemeCss(): string {
  const aliases: Record<string,string> = {
    'bg-base':'bg-canvas','bg-elevated':'bg-surface','bg-card':'bg-surface','bg-panel':'bg-surface',
    'bg-subtle':'bg-subtle','bg-floating':'bg-raised','text-primary':'text-primary',
    'text-secondary':'text-secondary','text-tertiary':'text-tertiary','text-muted':'text-tertiary',
    'text-disabled':'state-disabled','text-inverse':'action-foreground',
    'border-subtle':'border-default','border-default':'border-default','border-strong':'border-strong',
    'border-focus':'focus','accent-primary':'action','accent-secondary':'action',
    'accent-hover':'action-hover','accent-active':'action-hover','accent-soft':'selection',
    bg:'bg-canvas','bg-surface':'bg-surface','bg-input':'bg-subtle',border:'border-default',
    'border-light':'border-default','text-dim':'text-secondary','text-faint':'text-tertiary',
    'color-bg-body':'bg-canvas','color-bg-default':'bg-surface','color-text-default':'text-primary',
    'st-ui-canvas':'bg-canvas','st-ui-surface':'bg-surface','st-ui-surface-muted':'bg-subtle',
    'st-ui-surface-hover':'selection','st-ui-selected':'selection','st-ui-line':'border-default',
    'st-ui-line-strong':'border-strong','st-ui-ink':'text-primary','st-ui-ink-muted':'text-secondary',
    'k-border-focus':'focus',
  };
  const role = (name:string) => `var(--${name})`;
  const neutral = Object.fromEntries(Object.entries(MAGIC_NEUTRAL_ROLES).map(([name,value])=>[`k-${name}`,role(value)]));
  const declarations = {
    ...Object.fromEntries(Object.entries(aliases).map(([name,value])=>[name,`var(--sdl-${value})`])),
    ...neutral,
    'bg-overlay':'var(--sdl-scrim)', 'surface-overlay':'var(--sdl-scrim)',
    'shadow-xs':'var(--sdl-elevation-0)', 'shadow-sm':'var(--sdl-elevation-1)',
    'shadow-md':'var(--sdl-elevation-2)', 'shadow-lg':'var(--sdl-elevation-2)', 'shadow-xl':'var(--sdl-elevation-3)',
    'st-ui-shadow':'var(--sdl-elevation-0)', 'st-ui-shadow-overlay':'var(--sdl-elevation-2)',
  };
  const selector = ':root:is([data-appearance="sterling-control"],[data-appearance="sterling-control-dark"])';
  return `${selector}{\n${Object.entries(declarations).map(([name,value])=>`--${name}:${value};`).join('\n')}\n}`;
}
const chartNeutrals = (mode:'light'|'dark') => {
  const t=SDL_CONTROL_COLOR[mode];
  return {bg:t['bg-surface'],surface:t['bg-surface'],surfaceHover:t['bg-subtle'],border:t['border-default'],text:t['text-primary'],dim:t['text-secondary']};
};
const CONTROL_CHART_NEUTRALS={light:chartNeutrals('light'),dark:chartNeutrals('dark')};
export function controlChartColors(preset:string|undefined, dark:boolean) {
  if (!isControlPreset(preset) || (preset!.endsWith('-dark') !== dark)) return undefined;
  return CONTROL_CHART_NEUTRALS[dark?'dark':'light'];
}
