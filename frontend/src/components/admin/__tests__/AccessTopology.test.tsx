import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {AccessTopology,type TopologyUser} from '../AccessTopology';

const users:TopologyUser[]=[
 {id:'owner',role:'admin',active:true,features:{kite:true,radio:true,tv:true}},
 {id:'media',role:'user',tier:'basic',active:true,features:{kite:false,radio:true,tv:true}},
 {id:'research',role:'user',tier:'pro',active:true,features:{kite:true,radio:true,tv:true}},
 {id:'editor',role:'user',tier:'pro_plus',active:true,features:{kite:true,radio:true,tv:true}},
 {id:'legacy',role:'user',active:false,features:{kite:false,radio:false,tv:false}},
];
afterEach(cleanup);
describe('account architecture visualization',()=>{
 it('shows authority and actual account counts without inferring trading approval',()=>{
  render(<AccessTopology users={users} selected="all" onSelect={()=>{}}/>);
  expect(screen.getByText('Single active admin')).toBeInTheDocument();
  expect(screen.getByText('Tier-classified users')).toBeInTheDocument();
  expect(screen.getByText(/Reported Kite grants \(not trading approval\)/)).toBeInTheDocument();
  expect(screen.getByText(/without authoritative tier metadata/)).toBeInTheDocument();
 });
 it('filters by clicking or keyboard-activating meaningful tier buttons',()=>{
  const select=vi.fn();
  render(<AccessTopology users={users} selected="all" onSelect={select}/>);
  fireEvent.click(screen.getByRole('button',{name:/Sterling Pro\+/}));
  expect(select).toHaveBeenCalledWith('pro_plus');
  fireEvent.click(screen.getByRole('button',{name:/without authoritative tier metadata/}));
  expect(select).toHaveBeenCalledWith('unknown');
  fireEvent.click(screen.getByRole('button',{name:'All accounts'}));
  expect(select).toHaveBeenCalledWith('all');
 });
 it('makes 3D presentation optional without mutating access data',()=>{
  render(<AccessTopology users={users} selected="all" onSelect={()=>{}}/>);
  const control=screen.getByRole('button',{name:'Flatten view'});
  fireEvent.click(control);
  expect(screen.getByRole('button',{name:'Explore depth'})).toHaveAttribute('aria-pressed','false');
  expect(screen.getByText('The diagram is informational.',{exact:false})).toBeInTheDocument();
 });
});
