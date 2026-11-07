import {useRef,useState} from 'react';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {StellarActionMenu} from '../StellarActionMenu';

function Harness({select=()=>{},initialFocus='first'}: {select?: () => void; initialFocus?: 'first'|'last'}) {
  const anchor=useRef<HTMLButtonElement>(null);const [open,setOpen]=useState(false);
  return <div className="stellar-app"><button>Before</button><button ref={anchor} onClick={()=>setOpen(value=>!value)}>Actions</button><input aria-label="After"/>
    {open&&<StellarActionMenu id="test-actions" label="Test row actions" anchorRef={anchor} initialFocus={initialFocus} onClose={()=>setOpen(false)} actions={[
      {id:'exit',label:'Exit',icon:'activity',onSelect:select},
      {id:'disabled',label:'Unavailable',icon:'layers',disabled:true,onSelect:select},
      {id:'info',label:'Info',icon:'info',onSelect:select},
    ]}/>}</div>;
}
beforeEach(()=>{vi.stubGlobal('innerWidth',1440);vi.stubGlobal('innerHeight',960);window.history.replaceState({},'','/');});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();window.history.replaceState({},'','/');});
const open=()=>{const button=screen.getByRole('button',{name:'Actions'});button.focus();fireEvent.click(button);return button;};
it('portals the menu and skips disabled actions while wrapping arrow focus',()=>{
  const select=vi.fn();render(<Harness select={select}/>);const anchor=open();const menu=screen.getByRole('menu');
  expect(menu.closest('.stellar-app')).toBeNull();expect(screen.getByRole('menuitem',{name:'Exit'})).toHaveFocus();
  fireEvent.keyDown(menu,{key:'ArrowDown'});expect(screen.getByRole('menuitem',{name:'Info'})).toHaveFocus();
  fireEvent.keyDown(menu,{key:'ArrowDown'});expect(screen.getByRole('menuitem',{name:'Exit'})).toHaveFocus();
  expect(select).not.toHaveBeenCalled();fireEvent.keyDown(menu,{key:'Escape'});expect(anchor).toHaveFocus();expect(screen.queryByRole('menu')).toBeNull();
});
it('supports last-item opening and Tab moves to the next outside control',()=>{
  render(<Harness initialFocus="last"/>);open();const menu=screen.getByRole('menu');expect(screen.getByRole('menuitem',{name:'Info'})).toHaveFocus();
  fireEvent.keyDown(menu,{key:'Tab'});expect(screen.queryByRole('menu')).toBeNull();expect(screen.getByRole('textbox',{name:'After'})).toHaveFocus();
  open();fireEvent.keyDown(screen.getByRole('menu'),{key:'Tab',shiftKey:true});expect(screen.getByRole('button',{name:'Before'})).toHaveFocus();
});
it('restores the anchor before invoking a domain callback and never invokes disabled actions',()=>{
  let atSelection:Element|null=null;const select=vi.fn(()=>{atSelection=document.activeElement;});render(<Harness select={select}/>);const anchor=open();
  fireEvent.click(screen.getByRole('menuitem',{name:'Unavailable'}));expect(select).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('menuitem',{name:'Info'}));expect(select).toHaveBeenCalledOnce();expect(atSelection).toBe(anchor);expect(screen.queryByRole('menu')).toBeNull();
});
it('does not steal focus when another control receives focus',()=>{
  render(<Harness/>);open();const target=screen.getByRole('textbox',{name:'After'});act(()=>target.focus());
  expect(screen.queryByRole('menu')).toBeNull();expect(target).toHaveFocus();
});
it('flips above a bottom-edge row and clamps within a narrow viewport',()=>{
  vi.stubGlobal('innerWidth',390);vi.stubGlobal('innerHeight',780);
  vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockImplementation(function(this:HTMLElement){
    return this.getAttribute('role')==='menu' ? {x:0,y:0,top:0,left:0,right:230,bottom:420,width:230,height:420,toJSON(){}} : {x:356,y:728,top:728,left:356,right:390,bottom:760,width:34,height:32,toJSON(){}};
  });
  render(<Harness/>);open();const menu=screen.getByRole('menu');expect(menu).toHaveStyle({left:'152px',top:'302px',maxHeight:'764px',maxWidth:'374px'});
});
it('repositions on outside scrolling, keeps internal scrolling open and dismisses an offscreen anchor',()=>{
  let top=50;
  vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockImplementation(function(this:HTMLElement){
    return this.getAttribute('role')==='menu' ? {x:0,y:0,top:0,left:0,right:230,bottom:200,width:230,height:200,toJSON(){}} : {x:300,y:top,top,left:300,right:334,bottom:top+32,width:34,height:32,toJSON(){}};
  });
  render(<Harness/>);open();let menu=screen.getByRole('menu');expect(menu).toHaveStyle({top:'88px'});
  top=100;fireEvent.scroll(window);expect(menu).toHaveStyle({top:'138px'});fireEvent.scroll(menu);expect(screen.getByRole('menu')).toBe(menu);
  top=1100;fireEvent.scroll(window);expect(screen.queryByRole('menu')).toBeNull();
});
it('dismisses with mobile Back without selecting an action',()=>{
  vi.stubGlobal('innerWidth',390);const select=vi.fn();render(<Harness select={select}/>);open();expect(window.history.state.sterlingLayer).toMatch(/^stellar-actions:/);
  act(()=>{window.history.replaceState({},'','/');window.dispatchEvent(new PopStateEvent('popstate',{state:{}}));});
  expect(screen.queryByRole('menu')).toBeNull();expect(select).not.toHaveBeenCalled();
});

it('constrains its scrollable surface to the visual viewport',()=>{
  const viewport=Object.assign(new EventTarget(),{width:300,height:260,offsetTop:0,offsetLeft:0});vi.stubGlobal('visualViewport',viewport);
  vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockImplementation(function(this:HTMLElement){return this.getAttribute('role')==='menu' ? {x:0,y:0,top:0,left:0,right:230,bottom:420,width:230,height:420,toJSON(){}} : {x:260,y:50,top:50,left:260,right:294,bottom:82,width:34,height:32,toJSON(){}};});
  render(<Harness/>);open();const menu=screen.getByRole('menu');expect(menu).toHaveStyle({maxHeight:'244px',maxWidth:'284px',top:'8px'});
  act(()=>{viewport.height=220;viewport.dispatchEvent(new Event('resize'));});expect(menu).toHaveStyle({maxHeight:'204px'});
});

it('dismisses on an outside pointer without invoking an action',()=>{
  const select=vi.fn();render(<Harness select={select}/>);open();fireEvent.pointerDown(document.body);expect(screen.queryByRole('menu')).toBeNull();expect(select).not.toHaveBeenCalled();
});

it('dismisses when its owning view becomes hidden',()=>{
  render(<Harness/>);open();document.querySelector('.stellar-app')!.setAttribute('hidden','');fireEvent.scroll(window);expect(screen.queryByRole('menu')).toBeNull();
});
