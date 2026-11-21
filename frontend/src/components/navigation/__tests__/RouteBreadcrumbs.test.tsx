import {fireEvent,render,screen} from '@testing-library/react';
import {expect,it,vi} from 'vitest';
import {RouteBreadcrumbs} from '../RouteBreadcrumbs';

it('supports arbitrary ancestor depth with independent, text-only navigation',()=>{
  const home=vi.fn(),a=vi.fn(),b=vi.fn();
  render(<RouteBreadcrumbs items={[
    {label:'Home',onSelect:home},{label:'PCR',onSelect:a},
    {label:'Analysis',onSelect:b},{label:'History'},
  ]}/>);
  const path=screen.getByRole('navigation',{name:'Breadcrumb'});
  expect(Array.from(path.children, item => item.textContent?.trim())).toEqual(['Home','PCR','Analysis','History']);
  fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
  expect(b).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'PCR'}));
  expect(a).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'Home'}));
  expect(home).toHaveBeenCalledOnce();
  expect(screen.queryByRole('button',{name:'History'})).toBeNull();
  expect(path.querySelector('[aria-current="page"]')?.textContent?.trim()).toBe('History');
});
