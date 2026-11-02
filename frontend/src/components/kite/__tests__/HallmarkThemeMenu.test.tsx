import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { HallmarkThemeMenu } from '../../HallmarkThemeMenu';
import { HALLMARK_THEMES, THEME_PRESETS } from '../../../appearance/catalog';
import { applyAppearance, DEFAULT_APPEARANCE, validateAppearance, useAppearance } from '../../../appearance/store';

beforeEach(() => {
  cleanup();
  localStorage.clear();
  useAppearance.getState().replace(DEFAULT_APPEARANCE);
  applyAppearance(DEFAULT_APPEARANCE, 'light', 'kite');
});
const luminance = (hex: string) => {
  const rgb = (hex.slice(1).match(/../g) ?? []).map(x => {
    const n = parseInt(x, 16) / 255;
    return n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4;
  });
  return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
};
const contrast = (a: string, b: string) => {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x,y) + .05) / (Math.min(x,y) + .05);
};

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
      expect(contrast(theme.text,theme.bg),theme.id+' background').toBeGreaterThanOrEqual(4.5);
      expect(contrast(theme.text,theme.surface),theme.id+' surface').toBeGreaterThanOrEqual(4.5);
    }
  });

  it('offers only Light and Dark theme lists and selects the exact material', () => {
    const choose = vi.fn();
    const { container } = render(<HallmarkThemeMenu selectedId="hallmark-dusk" onChoose={choose} />);
    expect(container.querySelectorAll('.hallmark-theme-option')).toHaveLength(50);
    const modes = container.querySelectorAll('.hallmark-tree > .hallmark-submenu > details');
    expect(modes).toHaveLength(2);
    expect(modes[0].querySelector(':scope > summary')).toHaveTextContent('Light');
    expect(modes[1].querySelector(':scope > summary')).toHaveTextContent('Dark');
    expect(modes[0].querySelectorAll(':scope > .hallmark-theme-list > button')).toHaveLength(34);
    expect(modes[1].querySelectorAll(':scope > .hallmark-theme-list > button')).toHaveLength(16);
    expect(modes[0].querySelectorAll('details')).toHaveLength(0);
    expect(modes[1].querySelectorAll('details')).toHaveLength(0);
    const active = screen.getByRole('menuitemradio', {name:'Dusk'});
    expect(active.getAttribute('aria-checked')).toBe('true');
    fireEvent.click(active);
    expect(choose).toHaveBeenCalledTimes(1);
    expect(choose).toHaveBeenCalledWith(expect.objectContaining({id:'hallmark-dusk',dark:true,category:'Atmospheric'}));
  });

  it('opens and closes the hierarchy with arrow keys and restores focus', async () => {
    const {container} = render(<HallmarkThemeMenu selectedId="" onChoose={vi.fn()} />);
    const root = container.querySelector('summary')!;
    root.focus();
    fireEvent.keyDown(root, {key:'ArrowRight'});
    await waitFor(() => expect(document.activeElement?.textContent).toContain('Light'));
    const light = document.activeElement!;
    fireEvent.keyDown(light, {key:'ArrowDown'});
    expect(document.activeElement?.textContent).toContain('Dark');
    fireEvent.keyDown(document.activeElement!, {key:'ArrowRight'});
    await waitFor(() => expect(document.activeElement?.textContent).toBe('Arcade'));
    fireEvent.keyDown(document.activeElement!, {key:'ArrowDown'});
    expect(document.activeElement?.textContent).toBe('Blueprint');
    fireEvent.keyDown(document.activeElement!, {key:'Escape'});
    expect(document.activeElement?.textContent).toContain('Dark');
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
      expect(root.dataset.hallmarkCategory).toBe(theme.category);
      expect(root.style.getPropertyValue('--st-ui-surface')).toBe(theme.surface);
      expect(root.style.getPropertyValue('--hallmark-border')).toBe(theme.border);
      expect(root.style.getPropertyValue('--k-green')).toBe('');
      expect(root.style.getPropertyValue('--k-red')).toBe('');
    }
  });

  it('applies every material across all workspaces and restores classic tokens', () => {
    for (const theme of HALLMARK_THEMES) {
      for (const workspace of ['kite','tv','radio','home','administration']) {
        const base = theme.dark ? 'dark' : 'light';
        applyAppearance({...DEFAULT_APPEARANCE,base,preset:theme.id},base,workspace);
        expect(document.documentElement.dataset.appearance).toBe(theme.id);
        expect(document.documentElement.style.getPropertyValue('--st-ui-ink')).toBe(theme.text);
        for (const token of ['--text-muted','--text-dim','--text-faint','--st-ui-ink-muted']) {
          const color = document.documentElement.style.getPropertyValue(token);
          expect(contrast(color,theme.bg),theme.id+' '+token+' canvas').toBeGreaterThanOrEqual(4.5);
          expect(contrast(color,theme.surface),theme.id+' '+token+' surface').toBeGreaterThanOrEqual(4.5);
        }
        expect(document.documentElement.style.getPropertyValue('--k-red')).toBe('');
        expect(document.documentElement.style.getPropertyValue('--k-green')).toBe('');
        applyAppearance(DEFAULT_APPEARANCE,'light',workspace);
        expect(document.documentElement.style.getPropertyValue('--hallmark-bg')).toBe('');
      }
    }
  });

  it('fully resets material and shared UI tokens when leaving Hallmark', () => {
    const theme = HALLMARK_THEMES.find(p => p.id === 'hallmark-terminal')!;
    applyAppearance({...DEFAULT_APPEARANCE,base:'dark',preset:theme.id},'dark','radio');
    expect(document.documentElement.style.getPropertyValue('--st-ui-canvas')).toBe(theme.bg);
    applyAppearance(DEFAULT_APPEARANCE,'light','radio');
    expect(document.documentElement.dataset.appearance).toBe('default');
    expect(document.documentElement.dataset.hallmarkCategory).toBeUndefined();
    for (const token of ['--hallmark-bg','--st-ui-canvas','--st-ui-ink','--color-bg-body','--st-ui-radius-md']) {
      expect(document.documentElement.style.getPropertyValue(token),token).toBe('');
    }
  });

  it('rejects unknown Hallmark imports and keeps legacy GPT retired', () => {
    expect(() => validateAppearance({...DEFAULT_APPEARANCE,preset:'hallmark-fake'})).toThrow();
    expect(validateAppearance({...DEFAULT_APPEARANCE,preset:'gpt'}).preset).toBe('');
  });
});
