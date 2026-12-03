import React from 'react';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';

const state=vi.hoisted(()=>({unread:45,critical:45,safe:true}));
vi.mock('../../../hooks/useKite',()=>({useKiteStatus:()=>({data:{connected:true}})}));
vi.mock('../../../hooks/useAlertCentre',()=>({useAlertList:()=>({data:{
  items:[],unacknowledged:state.unread,critical_unacknowledged:state.critical,
},isError:false})}));
vi.mock('../../../hooks/useLiveStatus',()=>({
  useLiveStatus:()=>({data:{available:true,status:{killSwitch:false}}}),
  safeModeEngaged:()=>state.safe,
  recoveryNeedsAttention:()=>false,
}));
vi.mock('../../../store/useKiteNotifications',()=>({useKiteNotifications:()=>0}));

import {MobileFooterToggle} from '../MobileFooterToggle';

beforeEach(()=>{state.unread=45;state.critical=45;state.safe=true;});
afterEach(cleanup);

it('exposes 45 pending acknowledgements even when the footer is collapsed',()=>{
  const toggle=vi.fn();
  render(<MobileFooterToggle expanded={false} onToggle={toggle}/>);
  const button=screen.getByRole('button',{name:'Show status'});
  expect(screen.getByTestId('mobile-footer-unread')).toHaveTextContent('45');
  expect(button).toHaveAttribute('data-health','error');
  expect(button).toHaveAttribute('aria-description',expect.stringContaining('45 pending alert acknowledgements'));
  fireEvent.click(button);
  expect(toggle).toHaveBeenCalledTimes(1);
});

it('clears only the notification count after acknowledgement; safe mode remains red',()=>{
  const toggle=vi.fn();
  const {rerender}=render(<MobileFooterToggle expanded={false} onToggle={toggle}/>);
  state.unread=0;state.critical=0;
  rerender(<MobileFooterToggle expanded={true} onToggle={toggle}/>);
  expect(screen.queryByTestId('mobile-footer-unread')).toBeNull();
  const button=screen.getByRole('button',{name:'Hide status'});
  expect(button).toHaveAttribute('data-health','error');
  expect(button).toHaveAttribute('aria-description','Safe mode engaged');
});

it('caps the visual count without losing the accessible exact number',()=>{
  state.unread=145;state.critical=145;
  render(<MobileFooterToggle expanded={false} onToggle={()=>{}}/>);
  expect(screen.getByTestId('mobile-footer-unread')).toHaveTextContent('99+');
  expect(screen.getByRole('button',{name:'Show status'})).toHaveAttribute('aria-description',expect.stringContaining('145 pending alert acknowledgements'));
});
