// @vitest-environment jsdom
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {useRef} from 'react';
import {MobileSheetPanel,nearestSheetSnap,snapHeight,obscuredViewportBottom,shouldDismissSheetFromPeek} from './MobileSheetPanel';

// jsdom lacks PointerEvent in some environments; preserve clientY/pointerId.
if(typeof window.PointerEvent==='undefined'){
  class TestPointerEvent extends MouseEvent{
    pointerId:number;pointerType:string;
    constructor(type:string,init:PointerEventInit={}){
      super(type,init);
      this.pointerId=init.pointerId??0;
      this.pointerType=init.pointerType??'';
    }
  }
  window.PointerEvent=TestPointerEvent as unknown as typeof PointerEvent;
}

afterEach(cleanup);

function Fixture({onDismiss=()=>{return undefined;},mobile=true}:{
  onDismiss?:()=>void|boolean;mobile?:boolean;
}) {
  const panelRef=useRef<HTMLDivElement>(null);
  return <MobileSheetPanel panelRef={panelRef} mobile={mobile}
    onDismiss={onDismiss} className="profile-panel" label="account">
    <label htmlFor="account-name">Name</label>
    <input id="account-name" defaultValue="kept" />
  </MobileSheetPanel>;
}
describe('shared mobile sheet geometry',()=>{
  it('maps viewport-relative snap points and clamps to a valid position',()=>{
    const viewport=800;
    expect(snapHeight('peek',viewport)).toBeLessThan(snapHeight('medium',viewport));
    expect(snapHeight('medium',viewport)).toBeLessThan(snapHeight('expanded',viewport));
    expect(nearestSheetSnap(snapHeight('expanded',viewport),viewport)).toBe('expanded');
    expect(snapHeight('expanded',viewport)).toBe(viewport-8);
    expect(nearestSheetSnap(snapHeight('peek',viewport),viewport)).toBe('peek');
  });

  it('computes bottom inset using visual viewport occlusion, not focused input state',()=>{
    expect(obscuredViewportBottom(800,500,0)).toBe(300);
    expect(obscuredViewportBottom(800,500,40)).toBe(260);
    expect(obscuredViewportBottom(800,800,0)).toBe(0);
    expect(obscuredViewportBottom(500,800,0)).toBe(0);
  });

  it('allows deliberate Peek dismissal on short screens even at the height clamp',()=>{
    expect(snapHeight('peek',320)).toBe(150);
    expect(shouldDismissSheetFromPeek(150,125,320)).toBe(true);
    expect(shouldDismissSheetFromPeek(150,95,320)).toBe(false);
    expect(shouldDismissSheetFromPeek(snapHeight('medium',800),150,800)).toBe(false);
  });

  it('provides keyboard snapping without unmounting account form content',()=>{
    const view=render(<Fixture/>);
    const handle=screen.getByRole('slider',{name:'Resize account sheet'});
    const form=screen.getByRole('textbox',{name:'Name'});
    expect(handle).toHaveAttribute('aria-valuenow','100');
    fireEvent.keyDown(handle,{key:'ArrowUp'});
    expect(handle).toHaveAttribute('aria-valuenow','100');
    fireEvent.keyDown(handle,{key:'Home'});
    expect(handle).toHaveAttribute('aria-valuenow','33');
    fireEvent.keyDown(handle,{key:'End'});
    expect(handle).toHaveAttribute('aria-valuenow','100');
    expect(screen.getByRole('textbox',{name:'Name'})).toBe(form);
    expect(view.container.querySelector('.sterling-mobile-sheet-panel')).toBeInTheDocument();
  });

  it('preserves the original desktop panel with no gesture handle',()=>{
    const view=render(<Fixture mobile={false}/>);
    expect(screen.queryByRole('slider',{name:'Resize account sheet'})).toBeNull();
    expect(view.container.querySelector('.sterling-mobile-sheet-panel')).toBeNull();
    expect(screen.getByRole('textbox',{name:'Name'})).toBeVisible();
  });

  it('collapses rather than dismissing on the first fast pull from Expanded',()=>{
    const dismiss=vi.fn();
    render(<Fixture onDismiss={dismiss}/>);
    const handle=screen.getByRole('slider',{name:'Resize account sheet'});
    fireEvent.pointerDown(handle,{pointerId:7,pointerType:'touch',clientY:100});
    fireEvent.pointerMove(handle,{pointerId:7,pointerType:'touch',clientY:340});
    fireEvent.pointerUp(handle,{pointerId:7,pointerType:'touch',clientY:340});
    expect(dismiss).not.toHaveBeenCalled();
  });

  it('does not mutate dismissal state on ordinary content clicks',()=>{
    const dismiss=vi.fn();
    render(<Fixture onDismiss={dismiss}/>);
    fireEvent.click(screen.getByRole('textbox',{name:'Name'}));
    expect(dismiss).not.toHaveBeenCalled();
  });
});
