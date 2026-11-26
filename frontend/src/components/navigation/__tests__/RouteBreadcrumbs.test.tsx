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
  expect([...path.querySelectorAll('.sx-route-breadcrumb__item')].map(item => item.textContent)).toEqual(['Home', 'PCR', 'Analysis', 'History']);
  expect(path.querySelectorAll('.sx-route-breadcrumb__separator')).toHaveLength(3);
  fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
  expect(b).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'PCR'}));
  expect(a).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'Home'}));
  expect(home).toHaveBeenCalledOnce();
  expect(screen.queryByRole('button',{name:'History'})).toBeNull();
  expect(path.querySelector('[aria-current="page"]')?.textContent).toBe('History');
});

it('renders an accessible icon-only-capable Home crumb and consistent route structure',()=>{
  const navigateHome=vi.fn();
  render(<RouteBreadcrumbs items={[
    {label:'Home',onSelect:navigateHome},
    {label:'PCR Desk'},
  ]} className="kite-route-breadcrumb-test"/>);
  const nav=screen.getByRole('navigation',{name:'Breadcrumb'});
  const home=screen.getByRole('button',{name:'Home'});
  expect(home.querySelector('.sx-route-breadcrumb__home-label')?.textContent).toBe('Home');
  expect(home.querySelector('svg')).not.toBeNull();
  expect(nav.querySelectorAll('.sx-route-breadcrumb__separator')).toHaveLength(1);
  expect(nav.querySelector('.sx-route-breadcrumb__current')?.textContent).toBe('PCR Desk');
  fireEvent.click(home);
  expect(navigateHome).toHaveBeenCalledOnce();
});

it('retains Home as an accessible current-page label when it is the only crumb',()=>{
  render(<RouteBreadcrumbs items={[{label:'Home'}]}/>);
  const current=screen.getByRole('navigation',{name:'Breadcrumb'})
    .querySelector('[aria-current="page"]');
  expect(current?.querySelector('.sx-route-breadcrumb__home-label')?.textContent).toBe('Home');
  expect(current?.querySelector('svg')).not.toBeNull();
});
