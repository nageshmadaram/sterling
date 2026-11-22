// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {LegacyWorkspaceNavigation} from '../LegacyWorkspaceNavigation';

const props={
  current:'radio',granted:{kite:true,radio:true,tv:true},
  githubAllowed:true,administrator:false,onNavigate:vi.fn(),
};
beforeEach(()=>{
  props.onNavigate.mockReset();
  vi.stubGlobal('matchMedia',vi.fn(()=>({
    matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
});
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

const open=()=>{
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  return screen.getByRole('dialog',{name:'SterlingHQ navigation'});
};

it('uses a unified workspace-only drawer without a redundant selector or account links',()=>{
  render(<LegacyWorkspaceNavigation {...props}/>);
  const drawer=open();
  const nav=within(drawer).getByRole('navigation',{name:'SterlingHQ destinations'});
  expect(drawer).toHaveClass('sterling-legacy-nav-drawer');
  expect(nav).toHaveClass('sterling-legacy-nav-main');
  expect(within(drawer).getByText('SterlingHQ')).toBeInTheDocument();
  expect(within(nav).getByRole('button',{name:'Echo'})).toHaveAttribute('aria-current','page');
  for(const label of ['Overview','Arc','Echo','Space','Releases'])
    expect(within(nav).getByRole('button',{name:label})).toBeInTheDocument();
  for(const label of ['Choose workspace','Help & access','About SterlingHQ'])
    expect(within(drawer).queryByRole('button',{name:label})).toBeNull();
  fireEvent.click(within(nav).getByRole('button',{name:'Space'}));
  expect(props.onNavigate).toHaveBeenCalledWith('tv');
  expect(screen.queryByRole('dialog',{name:'SterlingHQ navigation'})).toBeNull();
});

it('does not expose ungranted workspaces or administration',()=>{
  render(<LegacyWorkspaceNavigation {...props}
    granted={{kite:false,radio:true,tv:false}} githubAllowed={false}/>);
  const nav=within(open()).getByRole('navigation',{name:'SterlingHQ destinations'});
  expect(within(nav).getByRole('button',{name:'Echo'})).toBeInTheDocument();
  expect(within(nav).queryByRole('button',{name:'Arc'})).toBeNull();
  expect(within(nav).queryByRole('button',{name:'Space'})).toBeNull();
  expect(within(nav).queryByRole('button',{name:'Releases'})).toBeNull();
  expect(within(nav).queryByRole('button',{name:'Administration'})).toBeNull();
});

it('blocks background wheel/overscroll but allows scrolling the drawer content',()=>{
  render(<LegacyWorkspaceNavigation {...props}/>);
  const drawer=open();
  const nav=within(drawer).getByRole('navigation',{name:'SterlingHQ destinations'});
  const backdrop=drawer.parentElement!;
  Object.defineProperties(nav,{
    scrollHeight:{configurable:true,value:800},
    clientHeight:{configurable:true,value:250},
    scrollTop:{configurable:true,writable:true,value:0},
  });
  const background=new WheelEvent('wheel',{bubbles:true,cancelable:true,deltaY:60});
  backdrop.dispatchEvent(background);
  expect(background.defaultPrevented).toBe(true);
  const inside=new WheelEvent('wheel',{bubbles:true,cancelable:true,deltaY:60});
  nav.dispatchEvent(inside);
  expect(inside.defaultPrevented).toBe(false);
  nav.scrollTop=550;
  const atBottom=new WheelEvent('wheel',{bubbles:true,cancelable:true,deltaY:60});
  nav.dispatchEvent(atBottom);
  expect(atBottom.defaultPrevented).toBe(true);
  const scrollUp=new WheelEvent('wheel',{bubbles:true,cancelable:true,deltaY:-60});
  nav.dispatchEvent(scrollUp);
  expect(scrollUp.defaultPrevented).toBe(false);

  // The actual Android/iOS regression is touch-scroll leaking to the
  // underlying media iframe. Contain vertical movement at scroll boundaries.
  const touch=(target:Element,type:string,x:number,y:number)=>{
    const event=new Event(type,{bubbles:true,cancelable:true});
    Object.defineProperty(event,'touches',{value:[{clientX:x,clientY:y}]});
    target.dispatchEvent(event);
    return event;
  };
  nav.scrollTop=550;
  touch(nav,'touchstart',30,220);
  expect(touch(nav,'touchmove',30,160).defaultPrevented).toBe(true);
  touch(nav,'touchstart',30,220);
  // A horizontal swipe still belongs to the drawer close gesture.
  expect(touch(nav,'touchmove',150,212).defaultPrevented).toBe(false);
  nav.scrollTop=0;
  touch(nav,'touchstart',30,220);
  expect(touch(nav,'touchmove',30,160).defaultPrevented).toBe(false);
  touch(backdrop,'touchstart',320,220);
  expect(touch(backdrop,'touchmove',320,160).defaultPrevented).toBe(true);
});
