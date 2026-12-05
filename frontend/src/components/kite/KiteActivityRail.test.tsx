// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {KiteActivityRail} from './KiteActivityRail';
import {normalizeExperienceOptions,useExperienceOptions} from '../../store/useExperienceOptions';
describe('Independent collapsible navigation',()=>{
 beforeEach(()=>{localStorage.removeItem('sterling:kite:rail-expanded');useExperienceOptions.setState({options:normalizeExperienceOptions({})});});
 afterEach(cleanup);
 it('keeps navigation and its expansion independent of PCR selection',()=>{
   const onNav=vi.fn();
   const view=render(<KiteActivityRail activeNav="dashboard" onNavClick={onNav} onOpenCommandPalette={()=>{}} onOpenCustomizeLayout={()=>{}}/>);
   expect(view.container.querySelector('aside')?.style.width).toBe('48px');
   expect(screen.getByRole('button',{name:'Options Intelligence'})).toBeTruthy();
   fireEvent.click(screen.getByRole('button',{name:'Expand Kite navigation'}));
   expect(view.container.querySelector('aside')?.style.width).toBe('230px');
   act(()=>useExperienceOptions.getState().update({pcrVersion:'extended'}));
   expect(view.container.querySelector('aside')?.style.width).toBe('230px');
   fireEvent.click(screen.getByRole('button',{name:'Options Intelligence'}));
   expect(onNav).toHaveBeenCalledWith('options-intelligence');
   fireEvent.click(screen.getByRole('button',{name:'Collapse Kite navigation'}));
   expect(view.container.querySelector('aside')?.style.width).toBe('48px');
 });
});
