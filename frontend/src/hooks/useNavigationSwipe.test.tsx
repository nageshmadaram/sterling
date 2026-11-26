// @vitest-environment jsdom
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {useRef} from 'react';
import {useNavigationSwipe} from './useNavigationSwipe';

afterEach(cleanup);

function Harness({open=false,onOpen,onClose}:{
  open?:boolean;onOpen:()=>void;onClose:()=>void;
}) {
  const ref=useRef<HTMLElement>(null);
  useNavigationSwipe(true,open,ref,onOpen,onClose);
  return <div>
    <div data-testid="surface">Workspace content</div>
    <aside ref={ref} aria-modal={open?'true':undefined} data-testid="drawer">
      <div data-testid="horizontal-scroller" style={{width:120,overflowX:'auto'}}>
        <div style={{width:600}}>Wide navigation content</div>
      </div>
      <button type="button">Drawer action</button>
    </aside>
    <canvas data-testid="chart"/>
  </div>;
}
type Position={x:number;y:number};
function swipe(target:Element,from:Position,to:Position,via?:Position) {
  const touch=(p:Position)=>({identifier:7,clientX:p.x,clientY:p.y});
  fireEvent.touchStart(target,{touches:[touch(from)],changedTouches:[touch(from)]});
  if(via)fireEvent.touchMove(target,{touches:[touch(via)],changedTouches:[touch(via)]});
  fireEvent.touchEnd(target,{touches:[],changedTouches:[touch(to)]});
}

describe('passive navigation gestures',()=>{
  it('opens only from the safe left-side strip and closes from drawer background',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    const view=render(<Harness onOpen={onOpen} onClose={onClose}/>);
    swipe(screen.getByTestId('surface'),{x:48,y:150},{x:172,y:155});
    expect(onOpen).toHaveBeenCalledOnce();
    view.rerender(<Harness open onOpen={onOpen} onClose={onClose}/>);
    swipe(screen.getByTestId('drawer'),{x:220,y:150},{x:90,y:155});
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('does not compete with Android Back, vertical scrolling or chart gestures',()=>{
    const onOpen=vi.fn(),onClose=vi.fn();
    render(<Harness onOpen={onOpen} onClose={onClose}/>);
    const surface=screen.getByTestId('surface');
    swipe(surface,{x:8,y:150},{x:148,y:155});
    swipe(surface,{x:48,y:100},{x:150,y:210});
    swipe(screen.getByTestId('chart'),{x:48,y:150},{x:190,y:155});
    expect(onOpen).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('keeps the drawer open while its horizontally scrollable content swipes',()=>{
    const onClose=vi.fn();
    render(<Harness open onOpen={vi.fn()} onClose={onClose}/>);
    const scroller=screen.getByTestId('horizontal-scroller');
    Object.defineProperties(scroller,{
      clientWidth:{configurable:true,value:120},
      scrollWidth:{configurable:true,value:600},
    });
    swipe(scroller,{x:220,y:150},{x:70,y:155});
    expect(onClose).not.toHaveBeenCalled();
  });

  it('does not steal touches from interactive drawer controls',()=>{
    const onClose=vi.fn();
    render(<Harness open onOpen={vi.fn()} onClose={onClose}/>);
    swipe(screen.getByRole('button',{name:'Drawer action'}),
      {x:220,y:150},{x:70,y:155});
    expect(onClose).not.toHaveBeenCalled();
  });

  it('does not turn a vertical scroll into a horizontal close when Y returns',()=>{
    const onClose=vi.fn();
    render(<Harness open onOpen={vi.fn()} onClose={onClose}/>);
    swipe(screen.getByTestId('drawer'),
      {x:220,y:150},{x:70,y:150},{x:216,y:260});
    expect(onClose).not.toHaveBeenCalled();
  });

  it('retains touchend handling when native scrolling cancels a pointer',()=>{
    const onOpen=vi.fn();
    render(<Harness onOpen={onOpen} onClose={vi.fn()}/>);
    const surface=screen.getByTestId('surface');
    const point=(x:number)=>({identifier:7,clientX:x,clientY:150});
    fireEvent.touchStart(surface,{touches:[point(48)],changedTouches:[point(48)]});
    fireEvent.pointerCancel(surface,{pointerType:'touch',pointerId:7});
    fireEvent.touchEnd(surface,{touches:[],changedTouches:[point(180)]});
    expect(onOpen).toHaveBeenCalledOnce();
  });

  it('does not claim a swipe while another modal owns the surface',()=>{
    const onOpen=vi.fn();
    render(<Harness onOpen={onOpen} onClose={vi.fn()}/>);
    const modal=document.createElement('div');
    modal.setAttribute('aria-modal','true');
    document.body.append(modal);
    try{
      swipe(screen.getByTestId('surface'),{x:48,y:150},{x:180,y:150});
      expect(onOpen).not.toHaveBeenCalled();
    }finally{modal.remove();}
  });

  it('ignores a touch cancelled by the browser',()=>{
    const onOpen=vi.fn();
    render(<Harness onOpen={onOpen} onClose={vi.fn()}/>);
    const surface=screen.getByTestId('surface');
    const point=(x:number)=>({identifier:7,clientX:x,clientY:150});
    fireEvent.touchStart(surface,{touches:[point(48)],changedTouches:[point(48)]});
    fireEvent.touchCancel(surface,{touches:[],changedTouches:[point(48)]});
    fireEvent.touchEnd(surface,{touches:[],changedTouches:[point(180)]});
    expect(onOpen).not.toHaveBeenCalled();
  });
});
