import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {createStudioPortal} from './StudioPortal';
import {useEditionStore} from './editionStore';
afterEach(()=>{cleanup();useEditionStore.getState().clear();});
it('retains the native portal, draft, focus and callbacks through edition and palette changes',()=>{
 const close=vi.fn();render(createStudioPortal(<section role="dialog" aria-label="Native editor"><input aria-label="Draft" defaultValue="source"/><button onClick={close}>Close</button></section>,document.body));
 const input=screen.getByLabelText('Draft'),dialog=screen.getByRole('dialog');fireEvent.change(input,{target:{value:'retained'}});input.focus();
 for(const tone of ['dark','light'] as const){act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio',tone}})));expect(screen.getByLabelText('Draft')).toBe(input);expect(input).toHaveValue('retained');expect(input).toHaveFocus();expect(dialog).toHaveAttribute('data-tone',tone);}
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));expect(dialog).not.toHaveAttribute('data-edition');expect(screen.getByLabelText('Draft')).toBe(input);expect(close).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Close'}));expect(close).toHaveBeenCalledTimes(1);
});
it('preserves fragment roots and an explicitly owned surface without adding layout elements',()=>{
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio',tone:'dark'}})));
 const host=document.createElement('div');document.body.append(host);render(createStudioPortal(<><div role="status">Status</div><div data-edition="current" role="note">Owned</div></>,host));expect(host.children).toHaveLength(2);expect(screen.getByRole('status')).toHaveAttribute('data-edition','studio');expect(screen.getByRole('note')).toHaveAttribute('data-edition','current');host.remove();
});
