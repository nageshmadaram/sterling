import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { NavigationSettings } from '../NavigationSettings';
import { DEFAULT_EXPERIENCE_OPTIONS, NAV_OPTIONS, orderedNavigation, normalizeExperienceOptions, useExperienceOptions } from '../../../store/useExperienceOptions';

beforeEach(() => {
  localStorage.clear();
  useExperienceOptions.setState({
    options: {
      ...DEFAULT_EXPERIENCE_OPTIONS,
      navOrder: [...DEFAULT_EXPERIENCE_OPTIONS.navOrder],
      navHidden: [],
    },
  });
});
afterEach(() => cleanup());

describe('NavigationSettings accessible redesign', () => {
  it('names fixed destinations plainly and describes them as always shown', () => {
    render(<NavigationSettings />);
    const settings = screen.getByRole('checkbox', { name: 'Settings' });
    expect(settings).toHaveAccessibleDescription('Always shown');
  });

  it('avoids repeating the account section title when embedded in New Profile settings', () => {
    render(<NavigationSettings embedded />);
    expect(screen.queryByRole('heading', { name: 'Navigation & shortcuts', level: 3 })).toBeNull();
    expect(screen.getByText(/Hidden shortcuts remain available in authorized navigation/)).toBeInTheDocument();
  });

  it('shows every destination, preserving non-hideable Settings, Help and Changelog', () => {
    render(<NavigationSettings />);
    const list = screen.getByRole('list', { name: 'Navigation destinations' });
    expect(within(list).getAllByRole('listitem')).toHaveLength(NAV_OPTIONS.filter(([id])=>id!=='release-tracker').length);
    expect(screen.queryByRole('checkbox',{name:'Options Intelligence'})).toBeNull();
    for (const label of ['Settings', 'Help', 'Release notes', 'Releases']) {
      expect(screen.getByRole('checkbox', { name: label })).toBeDisabled();
    }
    expect(screen.getByRole('button', { name: 'Move changelog up' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Move changelog down' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Move pr-report up' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Move pr-report down' })).toBeDisabled();
  });

  it('migrates old saved navigation so Release notes, To-do and Pull Requests stay together', () => {
    const legacy=normalizeExperienceOptions({
      navOrder:['pr-report','dashboard','changelog','help','connect'],
      navHidden:['pr-report','changelog','astro'],
    });
    const help=legacy.navOrder.indexOf('help');
    expect(legacy.navOrder.slice(help,help+4)).toEqual(['help','changelog','todo','pr-report']);
    expect(legacy.navHidden).toEqual(['astro']);
    const ordered=orderedNavigation(
      NAV_OPTIONS.map(([id])=>({id})),legacy
    ).map(item=>item.id);
    expect(ordered.slice(ordered.indexOf('help'),ordered.indexOf('help')+4)).toEqual(['help','changelog','todo','pr-report']);
  });

  it('keeps toggle/reorder/restore behavior despite changing its UI markup', () => {
    render(<NavigationSettings />);
    fireEvent.click(screen.getByRole('checkbox', { name: 'Astrology' }));
    expect(useExperienceOptions.getState().options.navHidden).toContain('astro');

    fireEvent.click(screen.getByRole('button', { name: 'Move dashboard down' }));
    expect(useExperienceOptions.getState().options.navOrder.slice(0, 2)).toEqual(['astro', 'dashboard']);

    fireEvent.click(screen.getByRole('button', { name: 'Restore navigation' }));
    expect(useExperienceOptions.getState().options.navOrder).toEqual(NAV_OPTIONS.map(option => option[0]));
    expect(useExperienceOptions.getState().options.navHidden).toEqual([]);
  });
});
