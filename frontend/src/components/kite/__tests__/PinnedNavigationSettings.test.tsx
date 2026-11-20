// @vitest-environment jsdom
import {beforeEach,afterEach,describe,expect,it} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {PinnedNavigationSettings} from '../PinnedNavigationSettings';
import {
  DEFAULT_PINNED_NAVIGATION,
  normalizeExperienceOptions,
  useExperienceOptions,
} from '../../../store/useExperienceOptions';
import {normalizeWorkbenchPreferences} from '../../stellar/workbenchPreferences';

beforeEach(()=>{
  localStorage.clear();
  useExperienceOptions.setState({options:normalizeExperienceOptions({})});
});
afterEach(()=>cleanup());

describe('left drawer pinned navigation',()=>{
  it('uses five pinned defaults with other groups initially collapsed',()=>{
    const defaults=normalizeExperienceOptions({});
    expect(defaults.pinnedNavigation).toEqual(DEFAULT_PINNED_NAVIGATION);
    const workbench=normalizeWorkbenchPreferences({});
    expect(workbench.expandedGroups).toEqual({Trading:false,Research:false,System:false});
    expect(normalizeExperienceOptions({pinnedNavigation:['pcr','pcr','invalid']}))
      .toHaveProperty('pinnedNavigation',['pcr']);
  });

  it('allows independent changes and restore',()=>{
    const before=useExperienceOptions.getState().options;
    const desktop=[...before.desktopBookmarks];
    const mobile=[...before.mobileBarOrder];
    render(<PinnedNavigationSettings/>);
    fireEvent.click(screen.getByRole('button',{name:'Remove pinned pcr'}));
    expect(useExperienceOptions.getState().options.pinnedNavigation).not.toContain('pcr');
    fireEvent.change(screen.getByRole('combobox',{name:'Add pinned destination'}),
      {target:{value:'backtest'}});
    expect(useExperienceOptions.getState().options.pinnedNavigation.at(-1)).toBe('backtest');
    fireEvent.click(screen.getByRole('button',{name:'Move pinned backtest up'}));
    expect(useExperienceOptions.getState().options.pinnedNavigation.at(-2)).toBe('backtest');
    expect(useExperienceOptions.getState().options.desktopBookmarks).toEqual(desktop);
    expect(useExperienceOptions.getState().options.mobileBarOrder).toEqual(mobile);
    fireEvent.click(screen.getByRole('button',{name:'Restore pinned shortcuts'}));
    expect(useExperienceOptions.getState().options.pinnedNavigation).toEqual(DEFAULT_PINNED_NAVIGATION);
  });
});
