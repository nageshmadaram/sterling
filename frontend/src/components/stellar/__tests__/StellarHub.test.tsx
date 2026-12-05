import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
vi.mock('../../kite/ProfileMenu',()=>({useSterlingProfile:()=>({data:{display_name:'Tester'}})}));
vi.mock('../../../art/clay/ClayView',()=>({ClayView:({scene}:any)=><div data-testid="workspace-model" data-scene={scene.id}/> }));
import {StellarHub,hubIntroduction} from '../StellarHub';
import {DEFAULT_ICONS8_OPTIONS,useIcons8Experience} from '../../../store/useIcons8Experience';
const initialOptions=useIcons8Experience.getState().options;
import type {SessionPolicy} from '../../../pages/WorkspaceRouter';
beforeEach(()=>{useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS,enabled:true,illustrations:true}});});
afterEach(()=>{cleanup();useIcons8Experience.setState({options:initialOptions});});
const session:SessionPolicy={user_id:'test',username:'Tester',role:'user',administrator:false,features:{kite:true,radio:true,tv:true},visibility:{kite:true,radio:true,tv:true},policy_revision:1,account_type:'sterling_pro'};
it('shows real destinations, semantic previews and readable workflow guides without ordinal counters',()=>{
 const go=vi.fn();render(<StellarHub session={session} onNavigate={go}/>);
 expect(screen.getAllByTestId('workspace-model')).toHaveLength(3);expect(screen.queryByText('AVAILABLE WORKSPACES')).toBeNull();expect(screen.queryByText('01')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Open Arc'}));expect(go).toHaveBeenCalledWith('kite');
 const workflow=screen.getByRole('group',{name:'Arc workflow',hidden:true});fireEvent.click(within(workflow).getByRole('button',{name:'Authorize',hidden:true}));expect(screen.getByText(/Server-side permissions, safety controls/)).toBeInTheDocument();expect(go).toHaveBeenCalledTimes(1);
});
it('does not load previews or links for denied or hidden workspaces',()=>{
 render(<StellarHub session={{...session,features:{kite:false,radio:true,tv:true},visibility:{kite:true,radio:true,tv:false}}} onNavigate={vi.fn()}/>);expect(screen.getAllByTestId('workspace-model')).toHaveLength(1);expect(screen.queryByRole('button',{name:'Open Arc'})).toBeNull();expect(screen.queryByRole('button',{name:'Open Space'})).toBeNull();expect(screen.queryByRole('button',{name:'Request access to Arc'})).toBeNull();expect(screen.queryByRole('button',{name:'Open administration'})).toBeNull();
});

it('honours the illustration master switch without hiding destination actions',()=>{
 useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS,enabled:false}});
 const {container}=render(<StellarHub session={session} onNavigate={vi.fn()}/>);
 expect(screen.queryByTestId('workspace-model')).toBeNull();expect(container.querySelectorAll('.st-model-fallback')).toHaveLength(3);expect(screen.getByRole('button',{name:'Open Arc'})).toBeInTheDocument();
});

it('uses an entitlement-specific overview headline and never markets unassigned trading',()=>{
 const go=vi.fn();
 const {rerender}=render(<StellarHub session={{...session,features:{kite:false,radio:true,tv:false}}} onNavigate={go}/>);
 expect(screen.getByText('Your listening room and saved stations.')).toBeInTheDocument();
 expect(screen.queryByText(/Market research/)).toBeNull();
 expect(screen.queryByRole('button',{name:'Open Arc'})).toBeNull();
 rerender(<StellarHub session={{...session,features:{kite:false,radio:false,tv:true}}} onNavigate={go}/>);
 expect(screen.getByText('Your channels, programmes and viewing library.')).toBeInTheDocument();
 expect(screen.queryByText(/listening room|Market research/)).toBeNull();
 rerender(<StellarHub session={{...session,features:{kite:true,radio:false,tv:false}}} onNavigate={go}/>);
 expect(screen.getByText('Your assigned market research workspace.')).toBeInTheDocument();
 expect(screen.queryByText(/listening room|viewing library/)).toBeNull();
});

it('derives hero copy only from visible grants, including empty and mixed policy states',()=>{
 expect(hubIntroduction([])).toMatch(/administrator controls/);
 expect(hubIntroduction(['radio','tv'])).toMatch(/listening and viewing/);
 expect(hubIntroduction(['kite','radio'])).toMatch(/Market research/);
 expect(hubIntroduction(['radio'])).not.toMatch(/markets|trading|broker|KITE/i);
 expect(hubIntroduction(['tv'])).not.toMatch(/markets|trading|broker|KITE/i);
});

it('offers administration to an administrator with no assigned media or trading workspaces',()=>{
 const go=vi.fn();
 render(<StellarHub session={{...session,administrator:true,features:{kite:false,radio:false,tv:false}}} onNavigate={go}/>);
 expect(screen.getByRole('heading',{name:'No workspaces assigned'})).toBeVisible();
 expect(screen.getByText(/Use Administration to configure access/)).toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'Open Arc'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:/Open Administration/}));
 expect(go).toHaveBeenCalledWith('administration');
});
