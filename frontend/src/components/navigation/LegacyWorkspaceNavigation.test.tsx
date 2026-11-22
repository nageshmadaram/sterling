// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {LegacyWorkspaceNavigation} from './LegacyWorkspaceNavigation';

vi.mock('../../hooks/useNavigationSwipe',()=>({useNavigationSwipe:()=>{}}));
vi.mock('../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../hooks/useModalLayer',()=>({useModalLayer:()=>{}}));
afterEach(cleanup);

function mount(overrides:Partial<React.ComponentProps<typeof LegacyWorkspaceNavigation>>={}){
  const onNavigate=vi.fn((_:string)=>true);
  const onInformation=vi.fn((_:string)=>true);
  render(<LegacyWorkspaceNavigation current="radio"
    granted={{kite:false,radio:true,tv:true}}
    administrator={false} githubAllowed={false}
    onChoose={vi.fn()} onNavigate={onNavigate}
    onInformation={onInformation} {...overrides}/>);
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  return {drawer:screen.getByRole('dialog',{name:'SterlingHQ navigation'}),onNavigate,onInformation};
}

it('provides a visible toggle and filters inaccessible workspaces and admin links',()=>{
  const {drawer}=mount();
  expect(within(drawer).getByRole('button',{name:'Echo'})).toHaveAttribute('aria-current','page');
  expect(within(drawer).getByRole('button',{name:'Space'})).toBeInTheDocument();
  expect(within(drawer).queryByRole('button',{name:'Arc'})).toBeNull();
  expect(within(drawer).queryByRole('button',{name:'Administration'})).toBeNull();
  expect(within(drawer).queryByRole('button',{name:'Releases'})).toBeNull();
});

it('does not dismiss a guarded destination on rejection',()=>{
  const rejected=vi.fn(()=>false);
  const {drawer}=mount({onNavigate:rejected});
  fireEvent.click(within(drawer).getByRole('button',{name:'Space'}));
  expect(rejected).toHaveBeenCalledWith('tv');
  expect(drawer).toBeInTheDocument();
});

it('keeps direct workspace destinations without a redundant chooser or account links',()=>{
  const {drawer}=mount({githubAllowed:true,administrator:true,granted:{kite:true,radio:true,tv:true}});
  const nav=within(drawer).getByRole('navigation',{name:'SterlingHQ destinations'});
  expect(nav).toHaveClass('sterling-legacy-nav-scroll');
  expect(within(nav).getByRole('button',{name:'Arc'})).toBeVisible();
  expect(within(nav).getByRole('button',{name:'Echo'})).toHaveAttribute('aria-current','page');
  expect(within(nav).getByRole('button',{name:'Space'})).toBeVisible();
  expect(within(nav).getByRole('button',{name:'Releases'})).toBeVisible();
  expect(within(nav).getByRole('button',{name:'Administration'})).toBeVisible();
  expect(within(nav).queryByText('Choose workspace')).toBeNull();
  expect(within(nav).queryByText('Help & access')).toBeNull();
  expect(within(nav).queryByText('About SterlingHQ')).toBeNull();
});

it('blocks wheel scroll chaining outside the drawer and at scroll boundaries',()=>{
  const {drawer}=mount();
  const nav=within(drawer).getByRole('navigation',{name:'SterlingHQ destinations'}) as HTMLElement;
  const backdrop=drawer.parentElement!;
  expect(backdrop.dispatchEvent(new WheelEvent('wheel',{
    bubbles:true,cancelable:true,deltaY:100
  }))).toBe(false);
  Object.defineProperty(nav,'scrollHeight',{configurable:true,value:850});
  Object.defineProperty(nav,'clientHeight',{configurable:true,value:200});
  Object.defineProperty(nav,'scrollTop',{configurable:true,writable:true,value:40});
  expect(nav.dispatchEvent(new WheelEvent('wheel',{
    bubbles:true,cancelable:true,deltaY:90
  }))).toBe(true);
  nav.scrollTop=650;
  expect(nav.dispatchEvent(new WheelEvent('wheel',{
    bubbles:true,cancelable:true,deltaY:90
  }))).toBe(false);
});

it('prevents touch scroll chaining to the media surface at drawer edges',()=>{
  const {drawer}=mount();
  const nav=within(drawer).getByRole('navigation',{name:'SterlingHQ destinations'}) as HTMLElement;
  Object.defineProperty(nav,'scrollHeight',{configurable:true,value:800});
  Object.defineProperty(nav,'clientHeight',{configurable:true,value:200});
  Object.defineProperty(nav,'scrollTop',{configurable:true,writable:true,value:20});
  const send=(target:Element,type:string,y:number)=>{
    const event=new Event(type,{bubbles:true,cancelable:true});
    Object.defineProperty(event,'touches',{value:[{clientY:y}]});
    return target.dispatchEvent(event);
  };
  expect(send(nav,'touchstart',200)).toBe(true);
  expect(send(nav,'touchmove',150)).toBe(true);
  nav.scrollTop=600;
  expect(send(nav,'touchstart',200)).toBe(true);
  expect(send(nav,'touchmove',150)).toBe(false);
  expect(send(drawer.parentElement!,'touchmove',100)).toBe(false);
});
