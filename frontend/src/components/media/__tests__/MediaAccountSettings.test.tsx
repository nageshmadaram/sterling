import {afterEach, describe, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {MediaAccountSettings} from '../MediaAccountSettings';
import {MediaHeaderControls} from '../MediaHeaderControls';

afterEach(()=>{cleanup();vi.unstubAllGlobals();});

describe('mobile media appearance moved to the hamburger',()=>{
  it.each(['tv','radio'] as const)('keeps search in the header and removes the sun for %s',kind=>{
    render(<MediaHeaderControls kind={kind} query=""
      onQuery={()=>{}} settingsInAccountMenu/>);
    expect(screen.getByRole('button',{name:kind==='tv'?'Search TV channels':'Search radio stations'})).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:kind==='tv'?'TV display settings':'Radio display settings'})).toBeNull();
  });

  it.each(['tv','radio'] as const)('keeps player actions and offers no skin switcher for %s',async kind=>{
    const order:string[]=[];const closed=()=>order.push('closed');window.addEventListener('sterling-close-account-menu',closed);
    const features=vi.fn(()=>order.push('features')),command=vi.fn((_event:Event)=>order.push('command'));
    window.addEventListener(`sterling-${kind}-command`,command);
    try{
      render(<MediaAccountSettings kind={kind} onFeatures={features}/>);
      // One player skin: there is nothing to switch between.
      expect(screen.queryByRole('group',{name:'Player interface'})).toBeNull();
      for(const name of ['Library','Stream','Cinema'])expect(screen.queryByRole('button',{name})).toBeNull();
      fireEvent.click(screen.getByRole('button',{name:kind==='tv'?'Default channel':'Default station'}));
      fireEvent.click(screen.getByRole('button',{name:kind==='tv'?'Channel sources':'Station sources'}));
      await waitFor(()=>expect(command.mock.calls.map(call=>(call[0] as CustomEvent).detail)).toEqual([{action:'startup'},{action:'sources'}]));
      fireEvent.click(screen.getByRole('button',{name:'Player tools & preferences'}));
      await waitFor(()=>expect(features).toHaveBeenCalledOnce());
      expect(order).toEqual(['closed','closed','command','command','closed','features']);
    }finally{window.removeEventListener(`sterling-${kind}-command`,command);window.removeEventListener('sterling-close-account-menu',closed);}
  });
});
