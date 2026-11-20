// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {DesktopBookmarksSettings} from '../DesktopBookmarksSettings';
import {
  DEFAULT_DESKTOP_BOOKMARKS,
  DEFAULT_MOBILE_BAR_VISIBLE,
  MOBILE_BAR_ITEMS,
  normalizeExperienceOptions,
  useExperienceOptions,
} from '../../../store/useExperienceOptions';
import {groupPrimaryNavigation} from '../navigationDensity';

beforeEach(()=>{
  localStorage.clear();
  useExperienceOptions.setState({options:normalizeExperienceOptions({})});
});
afterEach(()=>cleanup());

describe('desktop horizontal bookmarks',()=>{
  it('migrates legacy preferences to the five independent bookmarks',()=>{
    const options=normalizeExperienceOptions({
      navHidden:['pcr'],mobileBarOrder:['signals','dashboard','watchlist'],
    });
    expect(options.desktopBookmarks).toEqual(DEFAULT_DESKTOP_BOOKMARKS);
    expect(options.mobileBarOrder[0]).toBe('signals');
    expect(options.mobileBarOrder.filter(id=>!options.mobileBarHidden.includes(id))).toEqual(
      ['signals','dashboard','watchlist'],
    );
    expect(normalizeExperienceOptions({desktopBookmarks:['pcr','pcr','not-a-route']}))
      .toHaveProperty('desktopBookmarks',['pcr']);
    expect(normalizeExperienceOptions({desktopBookmarks:[]})).toHaveProperty('desktopBookmarks',[]);
  });

  it('supports removing, adding, reordering and restoring without changing mobile shortcuts',()=>{
    const mobileBefore=[...useExperienceOptions.getState().options.mobileBarOrder];
    const mobileHiddenBefore=[...useExperienceOptions.getState().options.mobileBarHidden];
    render(<DesktopBookmarksSettings/>);
    expect(screen.getByRole('list',{name:'Desktop bookmarked destinations'})
      .querySelectorAll('[role="listitem"]')).toHaveLength(5);

    fireEvent.click(screen.getByRole('button',{name:'Remove desktop pcr'}));
    expect(useExperienceOptions.getState().options.desktopBookmarks).not.toContain('pcr');

    fireEvent.change(screen.getByRole('combobox',{name:'Add desktop bookmark'}),
      {target:{value:'backtest'}});
    expect(useExperienceOptions.getState().options.desktopBookmarks.at(-1)).toBe('backtest');
    fireEvent.click(screen.getByRole('button',{name:'Move desktop backtest up'}));
    expect(useExperienceOptions.getState().options.desktopBookmarks.at(-2)).toBe('backtest');

    expect(useExperienceOptions.getState().options.mobileBarOrder).toEqual(mobileBefore);
    expect(useExperienceOptions.getState().options.mobileBarHidden).toEqual(mobileHiddenBefore);

    fireEvent.click(screen.getByRole('button',{name:'Restore desktop bookmarks'}));
    expect(useExperienceOptions.getState().options.desktopBookmarks).toEqual(DEFAULT_DESKTOP_BOOKMARKS);
    const persisted=JSON.parse(localStorage.getItem('sterling.experience.options.v1')!);
    expect(persisted.desktopBookmarks).toEqual(DEFAULT_DESKTOP_BOOKMARKS);
  });

  it('retains the same primary icon row selectors while moving other pages to Tools',()=>{
    const items=['dashboard','pcr','orders','holdings','positions','more','backtest'].map(id=>({id}));
    const {primary,overflow}=groupPrimaryNavigation(items,DEFAULT_DESKTOP_BOOKMARKS);
    expect(primary.map(x=>x.id)).toEqual(DEFAULT_DESKTOP_BOOKMARKS);
    expect(overflow.map(x=>x.id)).toEqual(['more','backtest']);
    expect(MOBILE_BAR_ITEMS.map(([id])=>id)).toContain('signals');
  });
});
