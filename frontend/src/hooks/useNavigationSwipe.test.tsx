// @vitest-environment jsdom
import {beforeEach,afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render} from '@testing-library/react';
import {useRef} from 'react';
import {useNavigationSwipe} from './useNavigationSwipe';

beforeEach(() => {
  if (!window.PointerEvent) vi.stubGlobal('PointerEvent', class extends MouseEvent {
    constructor(type: string, init: PointerEventInit) {
      super(type, init);
      Object.assign(this, {pointerId:init.pointerId, pointerType:init.pointerType, isPrimary:init.isPrimary});
    }
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
function Harness({open=false,onOpen,onClose}:{
  open?:boolean;onOpen:()=>void;onClose:()=>void;
}) {
  const ref=useRef<HTMLDivElement>(null);
  useNavigationSwipe(true,open,ref,onOpen,onClose);
  return <div ref={ref} data-testid="drawer"><button type="button">Drawer action</button></div>;
}
function swipe(target:Element,fromX:number,toX:number,fromY=150,toY=155) {
  fireEvent.pointerDown(target,{pointerType:'touch',isPrimary:true,pointerId:7,clientX:fromX,clientY:fromY});
  fireEvent.pointerUp(target,{pointerType:'touch',isPrimary:true,pointerId:7,clientX:toX,clientY:toY});
}
describe('passive navigation gestures',()=>{
  it('opens only from the safe left-side strip and closes from inside the drawer',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    const view=render(<Harness onOpen={onOpen} onClose={onClose}/>);
    swipe(document.body,48,172);
    expect(onOpen).toHaveBeenCalledOnce();
    view.rerender(<Harness open onOpen={onOpen} onClose={onClose}/>);
    const drawer=view.getByTestId('drawer');
    swipe(drawer,220,100);
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('does not compete with Android edge Back, vertical scroll or chart interaction',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    const view=render(<><Harness onOpen={onOpen} onClose={onClose}/><canvas data-testid="chart"/></>);
    swipe(document.body,8,148);
    swipe(document.body,48,150,100,210);
    swipe(view.getByTestId('chart'),48,190);
    expect(onOpen).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('ignores pointer cancel before release',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    render(<Harness onOpen={onOpen} onClose={onClose}/>);
    fireEvent.pointerDown(document.body,{pointerType:'touch',isPrimary:true,pointerId:7,clientX:48,clientY:150});
    fireEvent.pointerCancel(document.body,{pointerType:'touch',isPrimary:true,pointerId:7});
    fireEvent.pointerUp(document.body,{pointerType:'touch',isPrimary:true,pointerId:7,clientX:180,clientY:150});
    expect(onOpen).not.toHaveBeenCalled();
  });
});
