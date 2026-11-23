// @vitest-environment jsdom
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render} from '@testing-library/react';
import {useRef} from 'react';
import {useNavigationSwipe} from './useNavigationSwipe';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
function Harness({open=false,onOpen,onClose}:{
  open?:boolean;onOpen:()=>void;onClose:()=>void;
}) {
  const ref=useRef<HTMLDivElement>(null);
  useNavigationSwipe(true,open,ref,onOpen,onClose);
  return <div ref={ref} data-testid="drawer"><button type="button">Drawer action</button></div>;
}
function point(target:Element,clientX:number,clientY:number,identifier=7) {
  return {identifier,target,clientX,clientY};
}
function start(target:Element,x:number,y=150) {
  const touch=point(target,x,y);
  fireEvent.touchStart(target,{touches:[touch],changedTouches:[touch]});
}
function end(target:Element,x:number,y=155) {
  fireEvent.touchEnd(target,{touches:[],changedTouches:[point(target,x,y)]});
}
function swipe(target:Element,fromX:number,toX:number,fromY=150,toY=155) {
  start(target,fromX,fromY);
  end(target,toX,toY);
}

describe('passive native-touch navigation gestures',()=>{
  it('opens only from the safe left-side strip and closes from inside the drawer',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    const view=render(<Harness onOpen={onOpen} onClose={onClose}/>);
    swipe(document.body,48,172);
    expect(onOpen).toHaveBeenCalledOnce();
    view.rerender(<Harness open onOpen={onOpen} onClose={onClose}/>);
    swipe(view.getByTestId('drawer'),220,100);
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

  it('keeps touchend active when browser pointer capture cancels',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    render(<Harness onOpen={onOpen} onClose={onClose}/>);
    start(document.body,48);
    fireEvent.pointerCancel(document.body,{pointerType:'touch',pointerId:7});
    end(document.body,180,150);
    expect(onOpen).toHaveBeenCalledOnce();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('ignores touch cancellation before release',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    render(<Harness onOpen={onOpen} onClose={onClose}/>);
    start(document.body,48);
    fireEvent.touchCancel(document.body,{touches:[],changedTouches:[point(document.body,48,150)]});
    end(document.body,180,150);
    expect(onOpen).not.toHaveBeenCalled();
  });

  it('respects an already-open modal and does not claim its touch gesture',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    render(<Harness onOpen={onOpen} onClose={onClose}/>);
    const modal=document.createElement('div');
    modal.setAttribute('aria-modal','true');
    document.body.append(modal);
    try{
      swipe(document.body,48,180);
      expect(onOpen).not.toHaveBeenCalled();
    }finally{modal.remove();}
  });
});
