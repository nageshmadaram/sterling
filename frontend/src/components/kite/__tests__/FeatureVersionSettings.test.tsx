// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {useExperienceOptions,normalizeExperienceOptions,readExperienceOptions,EXPERIENCE_KEY} from '../../../store/useExperienceOptions';
import {FeatureVersionSettings,PcrVersionSelector} from '../FeatureVersionSettings';
describe('PCR-only Feature Versions',()=>{
 beforeEach(()=>{localStorage.removeItem(EXPERIENCE_KEY);useExperienceOptions.setState({options:normalizeExperienceOptions({})});});
 afterEach(cleanup);
 it('shows only the two PCR choices and explanatory note',()=>{
  render(<FeatureVersionSettings/>);
  expect(screen.getAllByRole('combobox')).toHaveLength(1);
  expect(screen.getAllByRole('option').map(x=>x.textContent)).toEqual(['Default PCR','Extended PCR']);
  expect(screen.queryByRole('checkbox')).toBeNull();
  expect(screen.queryByText(/Commercial Use|F&O instrument discovery|Futures positioning/)).toBeNull();
  expect(screen.getByText(/six-principle/)).toBeTruthy();
 });
 it('keeps the compact workspace selector free of the settings description',()=>{
  render(<PcrVersionSelector compact/>);
  expect(screen.getByRole('combobox',{name:'PCR version'})).toBeTruthy();
  expect(screen.queryByText(/six-principle/)).toBeNull();
 });
 it('shares the same persisted PCR selection across both entry points',()=>{
  render(<><FeatureVersionSettings/><PcrVersionSelector/></>);
  const [settings,workspace]=screen.getAllByRole('combobox') as HTMLSelectElement[];
  fireEvent.change(settings,{target:{value:'extended'}});
  expect(workspace.value).toBe('extended');expect(readExperienceOptions().pcrVersion).toBe('extended');
  fireEvent.change(workspace,{target:{value:'default'}});
  expect(settings.value).toBe('default');expect(readExperienceOptions().pcrVersion).toBe('default');
 });
});
