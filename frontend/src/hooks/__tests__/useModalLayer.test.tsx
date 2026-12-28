import {useRef, useState} from 'react';
import {fireEvent, render, screen} from '@testing-library/react';
import {expect, it} from 'vitest';
import {useModalLayer} from '../useModalLayer';

function DisclosureDialog() {
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  useModalLayer(open, panel, () => setOpen(false));
  return <>
    <button onClick={() => setOpen(true)}>Open dialog</button>
    {open && <div role="dialog" tabIndex={-1} ref={panel}>
      <div inert><button>Inactive</button></div>
      <fieldset disabled><button tabIndex={0}>Disabled</button></fieldset>
      <details><summary>More</summary><button>Inside</button></details>
      <button>Last</button>
    </div>}
  </>;
}

it('includes the disclosure summary in the focus loop and restores the opener on Escape', () => {
  render(<DisclosureDialog/>);
  const opener = screen.getByRole('button', {name: 'Open dialog'});
  opener.focus();
  fireEvent.click(opener);
  expect(screen.getByText('More')).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, {key: 'Tab', shiftKey: true});
  expect(screen.getByText('Last')).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, {key: 'Tab'});
  expect(screen.getByText('More')).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, {key: 'Escape'});
  expect(opener).toHaveFocus();
});

function ModalPair({parent, child}: {parent:boolean; child:boolean}) {
  const outer = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  useModalLayer(parent, outer, () => {});
  useModalLayer(child, inner, () => {});
  return <>
    <button>Workspace action</button>
    {parent && <div ref={outer} role="dialog"><button>Parent action</button></div>}
    {child && <div ref={inner} role="dialog"><button>Child action</button></div>}
  </>;
}

it('keeps child focus when the parent disappears and restores the original opener on final close', () => {
  const ui = render(<ModalPair parent={false} child={false}/>);
  const opener = screen.getByText('Workspace action');
  opener.focus();
  ui.rerender(<ModalPair parent child={false}/>);
  expect(screen.getByText('Parent action')).toHaveFocus();
  ui.rerender(<ModalPair parent child/>);
  ui.rerender(<ModalPair parent={false} child/>);
  expect(screen.getByText('Child action')).toHaveFocus();
  expect(document.body.style.overflow).toBe('hidden');
  ui.rerender(<ModalPair parent={false} child={false}/>);
  expect(opener).toHaveFocus();
});

it('preserves the active layer and restores the shared container style on final close', () => {
  const ui = render(<ModalPair parent={false} child={false}/>);
  ui.container.style.setProperty('z-index', '17', 'important');
  ui.rerender(<ModalPair parent child={false}/>);
  ui.rerender(<ModalPair parent child/>);
  const childZ = ui.container.style.zIndex;
  ui.rerender(<ModalPair parent={false} child/>);
  expect(ui.container.style.zIndex).toBe(childZ);
  ui.rerender(<ModalPair parent={false} child={false}/>);
  expect(ui.container.style.zIndex).toBe('17');
  expect(ui.container.style.getPropertyPriority('z-index')).toBe('important');
});

function RadioDialog() {
  const panel = useRef<HTMLDivElement>(null);
  useModalLayer(true, panel, () => {});
  return <div role="dialog" ref={panel}>
    <label><input type="radio" name="mode"/>List</label>
    <label><input type="radio" name="mode" defaultChecked/>Grid</label>
    <button>Done</button>
  </div>;
}

it('uses the selected radio as the group tab stop when opening and wrapping', () => {
  render(<RadioDialog/>);
  const selected = screen.getByRole('radio', {name: 'Grid'});
  expect(selected).toHaveFocus();
  fireEvent.keyDown(selected, {key: 'Tab', shiftKey: true});
  const done = screen.getByRole('button', {name: 'Done'});
  expect(done).toHaveFocus();
  fireEvent.keyDown(done, {key: 'Tab'});
  expect(selected).toHaveFocus();
});

function FoldedMenuDialog(){
 const [open,setOpen]=useState(false),panel=useRef<HTMLDivElement>(null),menu=useRef<HTMLDetailsElement>(null);
 useModalLayer(open,panel,()=>setOpen(false));
 return <><details open ref={menu}><summary>Page actions</summary><button onClick={()=>setOpen(true)}>Edit from menu</button></details>{open&&<div role="dialog" ref={panel}><button onClick={()=>{menu.current!.open=false;}}>Fold menu</button></div>}</>;
}
it('returns to the visible menu summary if the action menu folded while its dialog was open',()=>{
 render(<FoldedMenuDialog/>);const opener=screen.getByRole('button',{name:'Edit from menu'});opener.focus();fireEvent.click(opener);fireEvent.click(screen.getByRole('button',{name:'Fold menu'}));fireEvent.keyDown(document,{key:'Escape'});expect(screen.getByText('Page actions')).toHaveFocus();
});
