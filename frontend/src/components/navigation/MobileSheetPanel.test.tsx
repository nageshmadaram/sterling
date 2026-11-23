// @vitest-environment jsdom
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {useRef} from 'react';
import {MobileSheetPanel,nearestSheetSnap,snapHeight,obscuredViewportBottom,shouldDismissSheetFromPeek,measureSheetHeaderClearance} from './MobileSheetPanel';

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

  it('never exceeds tiny visible viewport height under browser chrome or keyboard',()=>{
    for(const remaining of [0,40,100,120,148,149]){
      for(const snap of ['peek','medium','expanded'] as const){
        expect(snapHeight(snap,remaining)).toBeGreaterThanOrEqual(0);
        expect(snapHeight(snap,remaining)).toBeLessThanOrEqual(
          Math.max(0,remaining-8));
      }
    }
    expect(snapHeight('peek',320)).toBe(150);
  });

  it('uses the actual header bottom even when a wrapped header exceeds 108px',()=>{
    const header=document.createElement('div');
    header.className='sterling-header-row';
    header.getBoundingClientRect=()=>({
      x:0,y:0,left:0,top:0,right:390,bottom:180,width:390,height:180,
      toJSON:()=>({}),
    });
    document.body.appendChild(header);
    try{
      expect(measureSheetHeaderClearance()).toBeGreaterThan(108);
      expect(measureSheetHeaderClearance()).toBeGreaterThanOrEqual(180);
    }finally{
      header.remove();
    }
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
    // Even an exceptionally long downward drag from Medium/Expanded only
    // collapses to Peek. Dismiss is reserved for a second pull from Peek.
    expect(shouldDismissSheetFromPeek(snapHeight('medium',800),600,800)).toBe(false);
    expect(shouldDismissSheetFromPeek(snapHeight('expanded',800),600,800)).toBe(false);
    expect(shouldDismissSheetFromPeek(snapHeight('peek',800),116,800)).toBe(true);
  });

  it('provides keyboard snapping without unmounting account form content',()=>{
    const view=render(<Fixture/>);
    const handle=screen.getByRole('slider',{name:'Resize account sheet'});
    const form=screen.getByRole('textbox',{name:'Name'});
    expect(handle).toHaveAttribute('aria-valuenow','100');
    expect(handle).toHaveAttribute('aria-valuetext','Fits content');
    // End is a deliberate resize even when the initial snap is expanded.
    fireEvent.keyDown(handle,{key:'End'});
    expect(handle).toHaveAttribute('aria-valuetext','expanded');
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

  it('collapses an expanded sheet first; only a second long pull from Peek can request dismissal',()=>{
    const dismiss=vi.fn();
    render(<Fixture onDismiss={dismiss}/>);
    const handle=screen.getByRole('slider',{name:'Resize account sheet'});
    const form=screen.getByRole('textbox',{name:'Name'});
    expect(handle).toHaveAttribute('aria-valuenow','100');
    // A long initial drag must resize rather than invoke the close guard.
    fireEvent.pointerDown(handle,{pointerId:7,pointerType:'touch',clientY:120});
    fireEvent.pointerMove(handle,{pointerId:7,pointerType:'touch',clientY:600});
    fireEvent.pointerUp(handle,{pointerId:7,pointerType:'touch',clientY:600});
    expect(dismiss).not.toHaveBeenCalled();
    expect(handle).toHaveAttribute('aria-valuenow','33');
    expect(screen.getByRole('textbox',{name:'Name'})).toBe(form);
    // The deliberate follow-up gesture from Peek may request dismissal.
    fireEvent.pointerDown(handle,{pointerId:8,pointerType:'touch',clientY:120});
    fireEvent.pointerMove(handle,{pointerId:8,pointerType:'touch',clientY:280});
    fireEvent.pointerUp(handle,{pointerId:8,pointerType:'touch',clientY:280});
    expect(dismiss).toHaveBeenCalledTimes(1);
  });

  it('does not mutate dismissal state on ordinary content clicks',()=>{
    const dismiss=vi.fn();
    render(<Fixture onDismiss={dismiss}/>);
    fireEvent.click(screen.getByRole('textbox',{name:'Name'}));
    expect(dismiss).not.toHaveBeenCalled();
  });
});
