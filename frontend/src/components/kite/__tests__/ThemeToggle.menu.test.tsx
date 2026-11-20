import React from 'react';
import {it,expect,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {ThemeToggle} from '../ThemeToggle';
import {useAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
import {useStore} from '../../../store/useStore';
afterEach(()=>{cleanup();useAppearance.getState().replace(DEFAULT_APPEARANCE);});
it('opens with exactly the Sterling themes',()=>{
 render(<ThemeToggle/>);
 fireEvent.click(screen.getByRole('button',{name:'Choose theme'}));
 expect(screen.getAllByRole('menuitemradio').map(el=>el.textContent?.replace('✓','').trim())).toEqual(['SterlingHQ Control','SterlingHQ Control Dark','LightV2','☀ Light','☾ Dark','◈ Europe','✦ Magic','✦ Magic Dark','◈ Stellar','◈ Stellar Dark','◐ Meridian','◐ Meridian Dark']);
});

it('navigates built-in themes by keyboard and restores trigger focus',()=>{
 render(<ThemeToggle/>);
 const trigger=screen.getByRole('button',{name:'Choose theme'});
 fireEvent.click(trigger);
 fireEvent.keyDown(document,{key:'Home'});
 expect(screen.getByRole('menuitemradio',{name:/^SterlingHQ Control$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^SterlingHQ Control Dark$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^LightV2$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^☀ Light/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^☾ Dark/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/Europe/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^Magic$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^Magic Dark$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^◈ Stellar$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^◈ Stellar Dark$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^Meridian$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^Meridian Dark$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^SterlingHQ Control$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^SterlingHQ Control Dark$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^LightV2$/})).toHaveFocus();
 fireEvent.keyDown(document,{key:'ArrowDown'});
 expect(screen.getByRole('menuitemradio',{name:/^☀ Light/})).toHaveFocus();
 expect(screen.queryByRole('menuitemradio',{name:/GPT/})).toBeNull();
 fireEvent.click(screen.getByRole('menuitemradio',{name:/^☾ Dark/}));
 expect(useAppearance.getState().settings.preset).toBe('');
 expect(useStore.getState().theme).toBe('dark');
 expect(trigger).toHaveFocus();
});


it('selects and restores LightV2 independently of stock Light',()=>{
 render(<ThemeToggle/>);
 const trigger=screen.getByRole('button',{name:'Choose theme'});
 fireEvent.click(trigger);
 fireEvent.click(screen.getByRole('menuitemradio',{name:'LightV2'}));
 expect(useAppearance.getState().settings.preset).toBe('lightv2');
 expect(useStore.getState().theme).toBe('light');
 fireEvent.click(trigger);
 expect(screen.getByRole('menuitemradio',{name:'LightV2'})).toHaveAttribute('aria-checked','true');
 fireEvent.click(screen.getByRole('menuitemradio',{name:/^☀ Light/}));
 expect(useAppearance.getState().settings.preset).toBe('');
});

it('shows Europe as a built-in theme and applies it without a favourite',()=>{
 render(<ThemeToggle/>);
 const trigger=screen.getByRole('button',{name:'Choose theme'});
 fireEvent.click(trigger);
 const europe=screen.getByRole('menuitemradio',{name:/Europe/});
 expect(europe).toBeTruthy();
 fireEvent.click(europe);
 expect(useAppearance.getState().settings.preset).toBe('europe');
 expect(useAppearance.getState().settings.base).toBe('light');
 expect(useStore.getState().theme).toBe('light');
 expect(screen.queryByRole('menu')).toBeNull();
 expect(trigger).toHaveFocus();
});


it('has exactly one theme selector with Light, Dark and Europe as checked options',()=>{
 useAppearance.getState().update({preset:'',base:'light',accent:''});
 useStore.getState().setTheme('light');
 render(<ThemeToggle/>);
 expect(screen.queryByRole('button',{name:'Europe theme'})).toBeNull();
 const trigger=screen.getByRole('button',{name:'Choose theme'});
 fireEvent.click(trigger);
 const light=screen.getByRole('menuitemradio',{name:/^☀ Light/});
 const dark=screen.getByRole('menuitemradio',{name:/^☾ Dark/});
 const europe=screen.getByRole('menuitemradio',{name:/Europe/});
 expect(light).toHaveAttribute('aria-checked','true');
 expect(light.textContent).toContain('✓');
 expect(dark).toHaveAttribute('aria-checked','false');
 expect(europe).toHaveAttribute('aria-checked','false');
 fireEvent.click(dark);
 fireEvent.click(trigger);
 expect(screen.getByRole('menuitemradio',{name:/^☾ Dark/})).toHaveAttribute('aria-checked','true');
 expect(screen.getByRole('menuitemradio',{name:/^☾ Dark/}).textContent).toContain('✓');
 expect(screen.getByRole('menuitemradio',{name:/^☀ Light/})).toHaveAttribute('aria-checked','false');
 fireEvent.click(screen.getByRole('menuitemradio',{name:/Europe/}));
 fireEvent.click(trigger);
 expect(screen.getByRole('menuitemradio',{name:/Europe/})).toHaveAttribute('aria-checked','true');
 expect(screen.getByRole('menuitemradio',{name:/Europe/}).textContent).toContain('✓');
 expect(screen.getByRole('menuitemradio',{name:/^☾ Dark/})).toHaveAttribute('aria-checked','false');
 fireEvent.click(screen.getByRole('menuitemradio',{name:/^☀ Light/}));
 fireEvent.click(trigger);
 expect(screen.getByRole('menuitemradio',{name:/^☀ Light/})).toHaveAttribute('aria-checked','true');
});

it.each([['Magic','magic','light'],['Magic Dark','magic-dark','dark'],['◈ Stellar','stellar','light'],['◈ Stellar Dark','stellar-dark','dark']] as const)('applies built-in %s and marks it checked',(label,preset,base)=>{
 render(<ThemeToggle/>);
 const trigger=screen.getByRole('button',{name:'Choose theme'});
 fireEvent.click(trigger);
 const item=screen.getByRole('menuitemradio',{name:new RegExp('^'+label+'$')});
 expect(item).toHaveAttribute('aria-checked','false');
 fireEvent.click(item);
 expect(useAppearance.getState().settings).toMatchObject({preset,base,accent:''});
 expect(useStore.getState().theme).toBe(base);
 expect(trigger).toHaveFocus();
 fireEvent.click(trigger);
 const checked=screen.getByRole('menuitemradio',{name:new RegExp('^'+label+'$')});
 expect(checked).toHaveAttribute('aria-checked','true');
 expect(checked.textContent).toContain('✓');
 for(const other of screen.getAllByRole('menuitemradio').filter(el=>el!==checked))expect(other).toHaveAttribute('aria-checked','false');
});
