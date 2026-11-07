// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {KiteActivityRail} from './KiteActivityRail';
import {normalizeExperienceOptions,useExperienceOptions} from '../../store/useExperienceOptions';

describe('Classic KITE rail vs Extended collapsible navigation',()=>{
  beforeEach(()=>{
    localStorage.removeItem('sterling:kite:rail-expanded');
    useExperienceOptions.setState({options:normalizeExperienceOptions({})});
  });
  afterEach(()=>cleanup());

  it('keeps original nine-item Classic rail with no Extended navigation toggle',()=>{
    const view=render(<KiteActivityRail activeNav="dashboard"
      onNavClick={()=>{}} onOpenCommandPalette={()=>{}}
      onOpenCustomizeLayout={()=>{}}/>);
    expect(view.container.querySelector('aside')?.style.width).toBe('48px');
    expect(screen.getByRole('button',{name:'Main Dashboard'})).toBeTruthy();
    expect(screen.getByRole('button',{name:'More'})).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Options Intelligence'})).toBeNull();
    expect(screen.queryByRole('button',{name:'Expand Kite navigation'})).toBeNull();
    expect(screen.queryByRole('button',{name:'Collapse Kite navigation'})).toBeNull();
  });

  it('shows full navigation and its reversible expand control only in Extended',()=>{
    const onNav=vi.fn();
    const view=render(<KiteActivityRail activeNav="dashboard"
      onNavClick={onNav} onOpenCommandPalette={()=>{}}
      onOpenCustomizeLayout={()=>{}}/>);
    act(()=>{useExperienceOptions.getState().update({extendedVersionEnabled:true});})
    expect(screen.getByRole('button',{name:'Options Intelligence'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Expand Kite navigation'}));
    expect(view.container.querySelector('aside')?.style.width).toBe('230px');
    fireEvent.click(screen.getByRole('button',{name:'Options Intelligence'}));
    expect(onNav).toHaveBeenCalledWith('options-intelligence');
    act(()=>{useExperienceOptions.getState().update({extendedVersionEnabled:false});})
    expect(view.container.querySelector('aside')?.style.width).toBe('48px');
    expect(screen.queryByRole('button',{name:'Options Intelligence'})).toBeNull();
    expect(screen.queryByRole('button',{name:'Collapse Kite navigation'})).toBeNull();
    act(()=>{useExperienceOptions.getState().update({extendedVersionEnabled:true});})
    expect(view.container.querySelector('aside')?.style.width).toBe('230px');
  });
});
