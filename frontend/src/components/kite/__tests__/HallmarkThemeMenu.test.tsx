import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { HallmarkThemeMenu } from '../../HallmarkThemeMenu';
import { HALLMARK_THEMES, THEME_PRESETS } from '../../../appearance/catalog';
import { applyAppearance, DEFAULT_APPEARANCE, validateAppearance, useAppearance } from '../../../appearance/store';

beforeEach(() => {
  cleanup();
  localStorage.clear();
  useAppearance.getState().replace(DEFAULT_APPEARANCE);
  applyAppearance(DEFAULT_APPEARANCE, 'light', 'kite');
});
describe('Hallmark 50-theme integration', () => {
  it('keeps precisely 50 distinct source-derived, namespaced materials', () => {
    expect(HALLMARK_THEMES).toHaveLength(50);
    expect(new Set(HALLMARK_THEMES.map(p => p.id)).size).toBe(50);
    expect(HALLMARK_THEMES.every(p => p.id.startsWith('hallmark-'))).toBe(true);
    expect(THEME_PRESETS.some(p => p.id === 'europe')).toBe(true);
    expect(HALLMARK_THEMES.filter(p => !p.dark)).toHaveLength(34);
    expect(HALLMARK_THEMES.filter(p => p.dark)).toHaveLength(16);
    for (const theme of HALLMARK_THEMES) {
      for (const color of [theme.bg,theme.surface,theme.text,theme.accent,theme.border]) {
        expect(color).toMatch(/^#[0-9a-f]{6}$/i);
      }
      expect(theme.category).toBeTruthy();
    }
  });

  it('navigates Hallmark -> mode -> category -> theme and selects the exact material', () => {
    const choose = vi.fn();
    const { container } = render(<HallmarkThemeMenu selectedId="hallmark-dusk" onChoose={choose} />);
    expect(container.querySelectorAll('.hallmark-theme-option')).toHaveLength(50);
    const active = screen.getByRole('menuitemradio', {name:'Dusk'});
    expect(active.getAttribute('aria-checked')).toBe('true');
    fireEvent.click(active);
    expect(choose).toHaveBeenCalledTimes(1);
    expect(choose).toHaveBeenCalledWith(expect.objectContaining({id:'hallmark-dusk',dark:true,category:'Atmospheric'}));
  });

  it('persists appearance and applies materials in KITE, media and administration without changing trading semantic colors', () => {
    const theme = HALLMARK_THEMES.find(p => p.id === 'hallmark-cobalt')!;
    const next = validateAppearance({...DEFAULT_APPEARANCE,base:'light',preset:theme.id});
    useAppearance.getState().replace(next);
    expect(validateAppearance(JSON.parse(localStorage.getItem('sterling_appearance_v1')!)).preset).toBe(theme.id);
    for (const workspace of ['kite','tv','radio','home','administration']) {
      applyAppearance(next,'light',workspace);
      const root = document.documentElement;
      expect(root.dataset.appearance).toBe(theme.id);
      expect(root.style.getPropertyValue('--st-ui-surface')).toBe(theme.surface);
      expect(root.style.getPropertyValue('--hallmark-border')).toBe(theme.border);
      expect(root.style.getPropertyValue('--k-green')).toBe('');
      expect(root.style.getPropertyValue('--k-red')).toBe('');
    }
  });

  it('fully resets material and shared UI tokens when leaving Hallmark', () => {
    const theme = HALLMARK_THEMES.find(p => p.id === 'hallmark-terminal')!;
    applyAppearance({...DEFAULT_APPEARANCE,base:'dark',preset:theme.id},'dark','radio');
    expect(document.documentElement.style.getPropertyValue('--st-ui-canvas')).toBe(theme.bg);
    applyAppearance(DEFAULT_APPEARANCE,'light','radio');
    expect(document.documentElement.dataset.appearance).toBe('default');
    for (const token of ['--hallmark-bg','--st-ui-canvas','--st-ui-ink','--color-bg-body','--st-ui-radius-md']) {
      expect(document.documentElement.style.getPropertyValue(token),token).toBe('');
    }
  });

  it('rejects unknown Hallmark imports and keeps legacy GPT retired', () => {
    expect(() => validateAppearance({...DEFAULT_APPEARANCE,preset:'hallmark-fake'})).toThrow();
    expect(validateAppearance({...DEFAULT_APPEARANCE,preset:'gpt'}).preset).toBe('');
  });
});
