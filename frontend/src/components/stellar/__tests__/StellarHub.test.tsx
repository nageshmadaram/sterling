import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
vi.mock('../../kite/ProfileMenu',()=>({useSterlingProfile:()=>({data:{display_name:'Tester'}})}));
vi.mock('../../../art/clay/ClayView',()=>({ClayView:({scene}:any)=><div data-testid="workspace-model" data-scene={scene.id}/> }));
import {StellarHub} from '../StellarHub';
import {useIcons8Experience} from '../../../store/useIcons8Experience';
const initialOptions=useIcons8Experience.getState().options;
import type {SessionPolicy} from '../../../pages/WorkspaceRouter';
afterEach(()=>{cleanup();useIcons8Experience.setState({options:initialOptions});});
const session:SessionPolicy={user_id:'test',username:'Tester',role:'user',administrator:false,features:{kite:true,radio:true,tv:true},visibility:{kite:true,radio:true,tv:true},policy_revision:1,account_type:'sterling_pro'};
it('shows real destinations, semantic previews and readable workflow guides without ordinal counters',()=>{
 const go=vi.fn();render(<StellarHub session={session} onNavigate={go}/>);
 expect(screen.getAllByTestId('workspace-model')).toHaveLength(3);expect(screen.queryByText('AVAILABLE WORKSPACES')).toBeNull();expect(screen.queryByText('01')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Open Kite'}));expect(go).toHaveBeenCalledWith('kite');
 const workflow=screen.getByRole('group',{name:'Kite workflow',hidden:true});fireEvent.click(within(workflow).getByRole('button',{name:'Authorize',hidden:true}));expect(screen.getByText(/Server-side permissions, safety controls/)).toBeInTheDocument();expect(go).toHaveBeenCalledTimes(1);
});
it('does not load previews or links for denied or hidden workspaces',()=>{
 render(<StellarHub session={{...session,features:{kite:false,radio:true,tv:true},visibility:{kite:true,radio:true,tv:false}}} onNavigate={vi.fn()}/>);expect(screen.getAllByTestId('workspace-model')).toHaveLength(1);expect(screen.queryByRole('button',{name:'Open Kite'})).toBeNull();expect(screen.queryByRole('button',{name:'Open Space'})).toBeNull();expect(screen.getByRole('button',{name:'Request access to Kite'})).toBeInTheDocument();expect(screen.queryByRole('button',{name:'Open administration'})).toBeNull();
});

it('honours the illustration master switch without hiding destination actions',()=>{
 useIcons8Experience.setState({options:{...initialOptions,enabled:false}});
 const {container}=render(<StellarHub session={session} onNavigate={vi.fn()}/>);
 expect(screen.queryByTestId('workspace-model')).toBeNull();expect(container.querySelectorAll('.st-model-fallback')).toHaveLength(3);expect(screen.getByRole('button',{name:'Open Kite'})).toBeInTheDocument();
});
