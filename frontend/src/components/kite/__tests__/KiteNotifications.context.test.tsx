import React from 'react';
import {render,screen,act,cleanup} from '@testing-library/react';
import {beforeEach,describe,it,expect,vi} from 'vitest';
import {KiteNotifications} from '../KiteNotifications';
import {notifyOrder,useKiteNotifications} from '../../../store/useKiteNotifications';
vi.mock('../../../hooks/useKite',()=>({useKiteStatus:()=>({data:{connected:false}}),useKiteOrderUpdates:()=>null}));
vi.mock('../../../studio/useStudioSurface',()=>({useStudioSurface:()=>({})}));
beforeEach(()=>{cleanup();useKiteNotifications.getState().clear();});
describe('notification context',()=>{
 it('keeps history failures visible without claiming an uncertain broker order',()=>{
  render(<KiteNotifications/>);
  act(()=>{notifyOrder({context:'history',kind:'error',title:'Historical Gamma load failed',message:'Historical option data unavailable.'});});
  expect(screen.getByText('Historical option data unavailable.')).toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'Open Orders'})).toBeNull();
  expect(screen.queryByText(/Check the order status/)).toBeNull();
  expect(screen.getByRole('button',{name:'Dismiss Historical Gamma load failed notification'})).toBeInTheDocument();
 });
 it('retains broker uncertainty guidance and Orders for an actual order error',()=>{
  render(<KiteNotifications/>);
  act(()=>{notifyOrder({kind:'error',title:'Order status uncertain',message:'Broker response interrupted.'});});
  expect(screen.getByText(/Check the order status before placing/)).toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Open Orders'})).toBeInTheDocument();
 });
});
