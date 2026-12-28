import {cleanup,render} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {useArcPageTitle,useArcPageTitles} from './pageTitles';
function Owner({title}:{title:string}){useArcPageTitle('settings',title);return null;}
afterEach(()=>{cleanup();useArcPageTitles.setState({entries:{}});});
it('updates the displayed title and removes only its own metadata on unmount',()=>{
 const first=render(<Owner title="Gamma settings"/>);expect(useArcPageTitles.getState().entries.settings.title).toBe('Gamma settings');
 first.rerender(<Owner title="EMA settings"/>);expect(useArcPageTitles.getState().entries.settings.title).toBe('EMA settings');
 const second=render(<Owner title="Account"/>);first.unmount();expect(useArcPageTitles.getState().entries.settings.title).toBe('Account');second.unmount();expect(useArcPageTitles.getState().entries).toEqual({});
});
