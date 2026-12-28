import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {useEditionStore} from '../editionStore';
import {StudioSettingsSection} from './StudioSettingsSection';
afterEach(()=>{cleanup();useEditionStore.getState().clear();});
it('keeps the same native preference owner and input while navigating and switching editions',()=>{
 act(()=>useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio',tone:'light'}})));
 const view=render(<StudioSettingsSection active><input aria-label="Native preference" defaultValue="source"/></StudioSettingsSection>);const field=screen.getByLabelText('Native preference');fireEvent.change(field,{target:{value:'retained'}});
 view.rerender(<StudioSettingsSection active={false}><input aria-label="Native preference" defaultValue="source"/></StudioSettingsSection>);expect(field).not.toBeVisible();expect(screen.getByLabelText('Native preference')).toBe(field);
 act(()=>useEditionStore.setState(state=>({pref:{...state.pref,edition:'current'}})));expect(field).toBeVisible();expect(field).toHaveValue('retained');
 act(()=>useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio'}})));expect(field).not.toBeVisible();view.rerender(<StudioSettingsSection active><input aria-label="Native preference" defaultValue="source"/></StudioSettingsSection>);expect(field).toBeVisible();expect(field).toHaveValue('retained');
});
