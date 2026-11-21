// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {LegacyWorkspaceNavigation} from '../LegacyWorkspaceNavigation';

vi.mock('../../../hooks/useNavigationSwipe',()=>({useNavigationSwipe:()=>{}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../../hooks/useModalLayer',()=>({useModalLayer:()=>{}}));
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

it('routes Help and About through the authenticated handler',()=>{
  const {drawer,onInformation}=mount();
  fireEvent.click(within(drawer).getByRole('button',{name:'About SterlingHQ'}));
  expect(onInformation).toHaveBeenCalledWith('about');
  expect(drawer).not.toBeInTheDocument();
});
