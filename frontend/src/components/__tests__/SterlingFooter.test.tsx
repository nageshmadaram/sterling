import React from 'react';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {afterEach,expect,it,vi} from 'vitest';
import {SterlingFooter} from '../SterlingFooter';

afterEach(cleanup);

it('does not advertise KITE to a media-only user',()=>{
 const onNavigate=vi.fn(),onChoose=vi.fn();
 render(<SterlingFooter granted={['radio','tv']} onNavigate={onNavigate} onChoose={onChoose}/>);
 expect(screen.queryByRole('button',{name:'KITE workspace'})).toBeNull();
 expect(screen.getByRole('button',{name:'Echo Radio'})).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Space TV'}));
 expect(onNavigate).toHaveBeenCalledWith('tv');
 fireEvent.click(screen.getByRole('button',{name:'Change workspace'}));
 expect(onChoose).toHaveBeenCalledOnce();
});

it('shows KITE only when assigned',()=>{
 render(<SterlingFooter granted={['kite']} onNavigate={vi.fn()} onChoose={vi.fn()}/>);
 expect(screen.getByRole('button',{name:'KITE workspace'})).toBeVisible();
 expect(screen.queryByRole('button',{name:'Echo Radio'})).toBeNull();
});

it('keeps information links separate from sensitive account operations',()=>{
 render(<SterlingFooter granted={[]} onNavigate={vi.fn()} onChoose={vi.fn()}/>);
 expect(screen.getByRole('link',{name:'About Sterling'})).toHaveAttribute('href','/about');
 expect(screen.getByRole('link',{name:'Help & access'})).toHaveAttribute('href','/help');
});
