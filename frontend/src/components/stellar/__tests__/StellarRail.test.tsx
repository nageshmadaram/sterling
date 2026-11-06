import React from 'react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {StellarRail} from '../StellarRail';

const callbacks=()=>({onNavigate:vi.fn(),onOpenChooser:vi.fn()});
beforeEach(()=>vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
  matches:false,media:query,addEventListener:vi.fn(),removeEventListener:vi.fn(),
}))));
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

describe('Stellar primary rail',()=>{
  it('closes the modal across breakpoints and keeps focus on a visible destination',()=>{
    let narrow=true;
    let changed=()=>{};
    vi.stubGlobal('matchMedia',vi.fn(()=>({
      get matches(){return narrow;},
      addEventListener:(_event:string,callback:()=>void)=>{changed=callback;},
      removeEventListener:vi.fn(),
    })));
    const {container}=render(<StellarRail current="home" granted={['kite']} administrator={false} {...callbacks()}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open Stellar navigation'}));
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal','true');
    act(()=>{narrow=false;changed();});
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button',{name:'Home'})).toHaveFocus();
    expect(document.body.style.overflow).not.toBe('hidden');
    act(()=>{narrow=true;changed();});
    expect(screen.getByRole('button',{name:'Open Stellar navigation'})).toHaveAttribute('aria-expanded','false');
    expect(container.querySelector('.stellar-rail')).toHaveAttribute('inert');
  });
  it('renders only authorized workspaces and their true active state',()=>{
    const actions=callbacks();
    render(<StellarRail current="radio" granted={['radio','tv']} administrator={false}
      onNavigate={actions.onNavigate} onOpenChooser={actions.onOpenChooser}/>);
    const rail=screen.getByRole('complementary',{name:'Stellar application sidebar'});
    expect(rail).toBeInTheDocument();
    const nav=screen.getByRole('navigation',{name:'Accessible workspaces'});
    expect(nav).toHaveTextContent('Home');
    expect(nav).toHaveTextContent('Echo');
    expect(nav).toHaveTextContent('Space');
    expect(nav).not.toHaveTextContent('Kite');
    expect(nav).not.toHaveTextContent('Manage');
    expect(screen.getByRole('button',{name:'Echo'})).toHaveAttribute('aria-current','page');
    fireEvent.click(screen.getByRole('button',{name:'Space'}));
    expect(actions.onNavigate).toHaveBeenCalledWith('tv');
    fireEvent.click(screen.getByRole('button',{name:'Switch workspace'}));
    expect(actions.onOpenChooser).toHaveBeenCalledTimes(1);
  });

  it('routes administrator Home to the explicit hub without changing Management authority',()=>{
    const actions=callbacks();
    render(<StellarRail current="administration" granted={[]} administrator
      onNavigate={actions.onNavigate} onOpenChooser={actions.onOpenChooser}/>);
    expect(screen.getByRole('button',{name:'Manage'})).toHaveAttribute('aria-current','page');
    fireEvent.click(screen.getByRole('button',{name:'Home'}));
    expect(actions.onNavigate).toHaveBeenCalledWith('hub');
  });

  it('keeps the narrow drawer inert until opened, then restores it to inert after navigation',()=>{
    vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
      matches:true,media:query,addEventListener:vi.fn(),removeEventListener:vi.fn(),
    })));
    const actions=callbacks();
    const {container}=render(<StellarRail current="home" granted={['tv']} administrator={false}
      onNavigate={actions.onNavigate} onOpenChooser={actions.onOpenChooser}/>);
    const drawer=container.querySelector<HTMLElement>('.stellar-rail')!;
    expect(drawer).toHaveAttribute('aria-hidden','true');
    expect(drawer).toHaveAttribute('inert');
    expect(screen.queryByRole('navigation',{name:'Accessible workspaces'})).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Open Stellar navigation'}));
    expect(drawer).not.toHaveAttribute('aria-hidden','true');
    expect(drawer).not.toHaveAttribute('inert');
    expect(screen.getByRole('dialog',{name:'Stellar application sidebar'})).toHaveAttribute('aria-modal','true');
    expect(screen.getByRole('navigation',{name:'Accessible workspaces'})).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:'Kite'})).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Space'}));
    expect(actions.onNavigate).toHaveBeenCalledWith('tv');
    expect(drawer).toHaveAttribute('aria-hidden','true');
    expect(drawer).toHaveAttribute('inert');
  });

  it('closes the mobile rail on Escape and backdrop without navigating',()=>{
    vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
      matches:true,media:query,addEventListener:vi.fn(),removeEventListener:vi.fn(),
    })));
    const actions=callbacks();
    const {container}=render(<StellarRail current="home" granted={['kite']} administrator={false}
      onNavigate={actions.onNavigate} onOpenChooser={actions.onOpenChooser}/>);
    const trigger=screen.getByRole('button',{name:'Open Stellar navigation'});
    fireEvent.click(trigger);
    expect(screen.getByRole('button',{name:'Close Stellar navigation'})).toHaveFocus();
    fireEvent.keyDown(document,{key:'Escape'});
    expect(container.querySelector('.stellar-rail')).toHaveAttribute('inert');
    expect(trigger).toHaveFocus();
    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole('button',{name:'Dismiss Stellar navigation'}));
    expect(container.querySelector('.stellar-rail')).toHaveAttribute('inert');
    expect(actions.onNavigate).not.toHaveBeenCalled();
  });
});

it('isolates background controls and restores their previous accessibility state',()=>{
  vi.stubGlobal('matchMedia',vi.fn((query:string)=>({matches:true,media:query,addEventListener:vi.fn(),removeEventListener:vi.fn()})));
  render(<div className="workspace-shell"><StellarRail current="home" granted={['kite']} administrator={false} onNavigate={vi.fn()} onOpenChooser={vi.fn()}/><main data-testid="background"><button>Underlying action</button></main><section data-testid="already-inert" inert>Existing hidden area</section></div>);
  fireEvent.click(screen.getByRole('button',{name:'Open Stellar navigation'}));
  expect(screen.getByTestId('background')).toHaveAttribute('inert');
  expect(document.body.style.overflow).toBe('hidden');
  fireEvent.click(screen.getByRole('button',{name:'Close Stellar navigation'}));
  expect(screen.getByTestId('background')).not.toHaveAttribute('inert');
  expect(screen.getByTestId('already-inert')).toHaveAttribute('inert');
});
