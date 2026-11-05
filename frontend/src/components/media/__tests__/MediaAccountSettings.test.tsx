import {afterEach, describe, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {MediaAccountSettings} from '../MediaAccountSettings';
import {MediaHeaderControls} from '../MediaHeaderControls';

afterEach(()=>{cleanup();vi.unstubAllGlobals();});

describe('mobile media appearance moved to the hamburger',()=>{
  it.each(['tv','radio'] as const)('keeps search in the header and removes the sun for %s',kind=>{
    render(<MediaHeaderControls kind={kind} theme="spotify" query=""
      onTheme={()=>{}} onQuery={()=>{}} settingsInAccountMenu/>);
    expect(screen.getByRole('button',{name:kind==='tv'?'Search TV channels':'Search radio stations'})).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:kind==='tv'?'TV display settings':'Radio display settings'})).toBeNull();
  });

  it.each(['tv','radio'] as const)('preserves appearance and player actions for %s',async kind=>{
    const order:string[]=[];const closed=()=>order.push('closed');window.addEventListener('sterling-close-account-menu',closed);
    const change=vi.fn(),features=vi.fn(()=>order.push('features')),command=vi.fn((_event:Event)=>order.push('command'));
    window.addEventListener(`sterling-${kind}-command`,command);
    try{
      render(<MediaAccountSettings kind={kind} theme="spotify" onTheme={change} onFeatures={features}/>);
      expect(screen.getByRole('group',{name:'Player interface'})).toBeInTheDocument();
      expect(screen.getByRole('button',{name:'Library'})).toHaveAttribute('aria-pressed','true');
      // Sterling's own skin names only; no third-party product names in the player chrome.
      expect(screen.getByRole('group',{name:'Player interface'}).textContent).not.toMatch(/Spotify|YouTube|Netflix/);
      fireEvent.click(screen.getByRole('button',{name:'Stream'}));
      await waitFor(()=>expect(change).toHaveBeenCalledWith('youtube'));
      fireEvent.click(screen.getByRole('button',{name:kind==='tv'?'Default channel':'Default station'}));
      fireEvent.click(screen.getByRole('button',{name:kind==='tv'?'Channel sources':'Station sources'}));
      await waitFor(()=>expect(command.mock.calls.map(call=>(call[0] as CustomEvent).detail)).toEqual([{action:'startup'},{action:'sources'}]));
      fireEvent.click(screen.getByRole('button',{name:'Player tools & preferences'}));
      await waitFor(()=>expect(features).toHaveBeenCalledOnce());
      expect(order).toEqual(['closed','closed','closed','command','command','closed','features']);
    }finally{window.removeEventListener(`sterling-${kind}-command`,command);window.removeEventListener('sterling-close-account-menu',closed);}
  });
});
