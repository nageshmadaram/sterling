// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {normalizeExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';
import {DesktopBookmarksSettings} from '../DesktopBookmarksSettings';
import {PinnedNavigationSettings} from '../PinnedNavigationSettings';
import {moveVisibleShortcut} from '../moveVisibleShortcut';

const saved=['dashboard','options-intelligence','positions','orders'];

beforeEach(()=>{
  useExperienceOptions.setState({options:normalizeExperienceOptions({
    desktopBookmarks:saved,pinnedNavigation:saved,extendedVersionEnabled:false,
  })});
});
afterEach(cleanup);

it('moves two visible neighbours without moving a feature-gated saved slot',()=>{
  expect(moveVisibleShortcut(saved,['dashboard','positions','orders'],'positions',-1))
    .toEqual(['positions','options-intelligence','dashboard','orders']);
  expect(moveVisibleShortcut(saved,['dashboard','positions','orders'],'dashboard',-1)).toBeNull();
});

it('reorders the desktop bookmark row across hidden saved entries without altering docks',()=>{
  render(<DesktopBookmarksSettings/>);
  fireEvent.click(screen.getByRole('button',{name:'Move desktop positions up'}));
  expect(useExperienceOptions.getState().options.desktopBookmarks)
    .toEqual(['positions','options-intelligence','dashboard','orders']);
  expect(screen.getByRole('button',{name:'Move desktop positions up'})).toBeDisabled();
});

it('reorders pinned destinations across hidden saved entries without changing desktop bookmarks',()=>{
  render(<PinnedNavigationSettings/>);
  fireEvent.click(screen.getByRole('button',{name:'Move pinned positions up'}));
  expect(useExperienceOptions.getState().options.pinnedNavigation)
    .toEqual(['positions','options-intelligence','dashboard','orders']);
  expect(useExperienceOptions.getState().options.desktopBookmarks).toEqual(saved);
});
