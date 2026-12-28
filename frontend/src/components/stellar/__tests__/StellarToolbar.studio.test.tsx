import {act,cleanup,render,screen} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {StellarToolbar} from '../StellarWorkspaceUI';
import {useEditionStore} from '../../../studio/editionStore';
afterEach(()=>{cleanup();useEditionStore.getState().clear();});
it('keeps the caller’s primary action visible and puts secondary actions in the named menu',()=>{
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 render(<StellarToolbar title="Alerts"><input aria-label="Search alerts"/><button className="st-button st-button-primary">New alert</button><button>Export</button></StellarToolbar>);
 expect(screen.getByRole('button',{name:'New alert'})).toBeVisible();expect(screen.getByRole('textbox',{name:'Search alerts'})).toBeVisible();expect(screen.getByRole('button',{name:'New alert'}).closest('details')).toBeNull();const menu=screen.getByRole('button',{name:'Alerts actions'});expect(menu).toHaveAttribute('aria-expanded','false');expect(screen.getByRole('button',{name:'Export'}).closest('details')).toBe(menu.closest('details'));
});
it('keeps Current toolbar actions in their existing layout',()=>{
 render(<StellarToolbar title="Alerts"><button className="st-button st-button-primary">New alert</button><button>Export</button></StellarToolbar>);expect(screen.getByRole('button',{name:'Export'})).toBeVisible();expect(screen.queryByRole('button',{name:'Alerts actions'})).toBeNull();
});
