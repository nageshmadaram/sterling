import {useRef} from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup,act} from '@testing-library/react';
import {PullToRefresh} from '../PaneFreshness';
const refresh=vi.hoisted(()=>vi.fn(async()=>{}));
vi.mock('../RefreshScope',()=>({usePaneRefresh:()=>({refresh,updatedAt:0,fetching:false})}));
afterEach(()=>{cleanup();refresh.mockClear();});
function Surface(){const pane=useRef<HTMLDivElement>(null);return <div data-testid="page"><div ref={pane} data-testid="pane"><PullToRefresh target={pane}/><p>Rows</p><button>Action</button></div></div>;}
function touch(el:HTMLElement,type:string,x:number,y:number){const event=new Event(type,{bubbles:true,cancelable:true});Object.defineProperty(event,'touches',{value:[{clientX:x,clientY:y}]});fireEvent(el,event);return event;}
it('allows the outer page to scroll instead of refreshing a non-scrolling pane',()=>{
 render(<Surface/>);screen.getByTestId('page').scrollTop=200;const pane=screen.getByTestId('pane');touch(pane,'touchstart',0,0);const move=touch(pane,'touchmove',0,180);fireEvent.touchEnd(pane);expect(move.defaultPrevented).toBe(false);expect(refresh).not.toHaveBeenCalled();
});
it('leaves horizontal swipes and interactive controls alone',()=>{
 render(<Surface/>);const pane=screen.getByTestId('pane');touch(pane,'touchstart',0,0);expect(touch(pane,'touchmove',150,8).defaultPrevented).toBe(false);fireEvent.touchEnd(pane);const action=screen.getByRole('button');touch(action,'touchstart',0,0);expect(touch(action,'touchmove',0,180).defaultPrevented).toBe(false);fireEvent.touchEnd(action);expect(refresh).not.toHaveBeenCalled();
});
it('retains an intentional section refresh at the top',async()=>{
 render(<Surface/>);const pane=screen.getByTestId('pane');touch(pane,'touchstart',0,0);expect(touch(pane,'touchmove',0,180).defaultPrevented).toBe(true);await act(async()=>fireEvent.touchEnd(pane));expect(refresh).toHaveBeenCalledOnce();
});
it('allows pulling from passive signal row buttons marked data-pull-surface',async()=>{
 function CardSurface(){const pane=useRef<HTMLDivElement>(null);return <div ref={pane} data-testid="pane"><PullToRefresh target={pane}/><button type="button" data-pull-surface="true"><span>Signal row</span></button></div>;}
 render(<CardSurface/>);const span=screen.getByText('Signal row');touch(span,'touchstart',0,0);expect(touch(span,'touchmove',0,180).defaultPrevented).toBe(true);await act(async()=>fireEvent.touchEnd(span));expect(refresh).toHaveBeenCalledOnce();
});
