import React from 'react';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {afterEach,expect,it,vi} from 'vitest';
import {SterlingFooter} from '../SterlingFooter';

afterEach(cleanup);

it('does not advertise KITE to a media-only user',()=>{
 const onNavigate=vi.fn(),onChoose=vi.fn();
 render(<SterlingFooter granted={['radio','tv']} onNavigate={onNavigate} onChoose={onChoose}/>);
 expect(screen.queryByRole('button',{name:'Arc workspace'})).toBeNull();
 expect(screen.getByRole('button',{name:'Echo Radio'})).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Space TV'}));
 expect(onNavigate).toHaveBeenCalledWith('tv');
 fireEvent.click(screen.getByRole('button',{name:'Change workspace'}));
 expect(onChoose).toHaveBeenCalledOnce();
});

it('shows KITE only when assigned',()=>{
 render(<SterlingFooter granted={['kite']} onNavigate={vi.fn()} onChoose={vi.fn()}/>);
 expect(screen.getByRole('button',{name:'Arc workspace'})).toBeVisible();
 expect(screen.queryByRole('button',{name:'Echo Radio'})).toBeNull();
});

it('keeps information links separate from sensitive account operations',()=>{
 const information=vi.fn();
 window.addEventListener('sterling-open-information',information);
 try{
 render(<SterlingFooter granted={[]} onNavigate={vi.fn()} onChoose={vi.fn()}/>);
 fireEvent.click(screen.getByRole('button',{name:'About SterlingHQ'}));
 fireEvent.click(screen.getByRole('button',{name:'Help & access'}));
 expect(information.mock.calls.map(([event])=>(event as CustomEvent).detail)).toEqual(['about','help']);
 }finally{window.removeEventListener('sterling-open-information',information);}
});

it('keeps administration and delivery tools in the footer only for authorized accounts',()=>{
 const navigate=vi.fn();
 const {rerender}=render(<SterlingFooter granted={['radio']} onNavigate={navigate} onChoose={vi.fn()}/>);
 expect(screen.queryByRole('region',{name:'Management'})).toBeNull();
 expect(screen.queryByRole('button',{name:'Administration'})).toBeNull();
 expect(screen.queryByRole('button',{name:'GitHub delivery'})).toBeNull();
 rerender(<SterlingFooter granted={['radio']} administrator githubAllowed onNavigate={navigate} onChoose={vi.fn()}/>);
 fireEvent.click(screen.getByRole('button',{name:'Administration'}));
 fireEvent.click(screen.getByRole('button',{name:'GitHub delivery'}));
 expect(navigate).toHaveBeenNthCalledWith(1,'administration');
 expect(navigate).toHaveBeenNthCalledWith(2,'github');
});

it('moves appearance into the account footer without opening a broker workspace',()=>{
 const callback=vi.fn();
 window.addEventListener('sterling-open-profile',callback);
 try{
  render(<SterlingFooter granted={['tv']} onNavigate={vi.fn()} onChoose={vi.fn()}/>);
  fireEvent.click(screen.getByRole('button',{name:'Appearance'}));
  expect((callback.mock.calls[0][0] as CustomEvent).detail).toEqual({section:'appearance'});
  expect(screen.queryByRole('button',{name:'Arc workspace'})).toBeNull();
 }finally{window.removeEventListener('sterling-open-profile',callback);}
});
