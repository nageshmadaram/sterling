import React,{useState} from 'react';
import {fireEvent,render,screen} from '@testing-library/react';
import {expect,it,vi} from 'vitest';
import '@testing-library/jest-dom/vitest';
import {KiteSheetFrame,KiteSheetGrip} from '../KiteExpandableSheet';

// jsdom 24 has no PointerEvent, so fireEvent.pointer* would dispatch a plain
// Event without clientY/pointerId. Browsers provide it; mirror that here.
if(typeof window.PointerEvent==='undefined'){
  class TestPointerEvent extends MouseEvent{
    pointerId:number;pointerType:string;
    constructor(type:string,init:PointerEventInit={}){super(type,init);this.pointerId=init.pointerId??0;this.pointerType=init.pointerType??'';}
  }
  window.PointerEvent=TestPointerEvent as unknown as typeof PointerEvent;
}

function Adjustable(){
  const [height,setHeight]=useState(72);
  return <KiteSheetFrame title="Test" label="Test sheet" closeLabel="Close sheet"
    height={height} onHeightChange={setHeight} onClose={()=>{}}>
      <p>Long scrollable contents</p>
  </KiteSheetFrame>;
}
it('matches Wind Down height controls with keyboard and double-click expansion',()=>{
  render(<Adjustable/>);
  const dialog=screen.getByRole('dialog',{name:'Test sheet'});
  const backdrop=dialog.closest('.kite-sheet-backdrop') as HTMLElement;
  expect(backdrop.style.getPropertyValue('--kite-sheet-top-clearance')).toMatch(/^[0-9]+px$/);
  const grip=screen.getByRole('slider',{name:'Test window height'});
  expect(grip).toHaveAttribute('aria-valuenow','72');
  expect(dialog.style.getPropertyValue('--kite-sheet-height')).toBe('72dvh');
  fireEvent.keyDown(grip,{key:'ArrowUp'});
  expect(grip).toHaveAttribute('aria-valuenow','82');
  fireEvent.keyDown(grip,{key:'End'});
  expect(grip).toHaveAttribute('aria-valuenow','100');
  expect(dialog.style.getPropertyValue('--kite-sheet-height')).toBe('100dvh');
  fireEvent.doubleClick(grip);
  expect(grip).toHaveAttribute('aria-valuenow','72');
  fireEvent.keyDown(grip,{key:'Home'});
  expect(grip).toHaveAttribute('aria-valuenow','40');
  expect(dialog.querySelector('.kite-sheet-body')).toBeInTheDocument();
});
it('supports pointer-based sheet resizing without click-through',()=>{
  const change=vi.fn();
  render(<KiteSheetGrip height={72} onHeightChange={change} label="Drag window"/>);
  const grip=screen.getByRole('slider',{name:'Drag window'});
  fireEvent.pointerDown(grip,{pointerId:4,clientY:500,pointerType:'touch'});
  fireEvent.pointerMove(grip,{pointerId:4,clientY:350,pointerType:'touch'});
  expect(change).toHaveBeenCalled();
  expect(change.mock.calls.at(-1)?.[0]).toBeGreaterThan(72);
  fireEvent.pointerUp(grip,{pointerId:4,clientY:350});
});
