import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import MediaWorkspace from '../MediaWorkspace';
import {MediaDeck} from '../MediaDeck';
import type {SessionPolicy} from '../WorkspaceRouter';

vi.mock('../../components/tv/TvWorkspace', () => ({
  TvWorkspace: () => <div>TV mock player</div>,
}));
vi.mock('../../components/radio/RadioWorkspace', () => ({
  RadioWorkspace: () => <div>Radio mock player</div>,
}));

afterEach(() => {
  cleanup();
  document.getElementById('workspace-toolbar')?.remove();
  document.getElementById('sterling-media-account-settings')?.parentElement?.remove();
});

describe('media hamburger appearance host', () => {
  it.each(['tv', 'radio'] as const)(
    'mounts %s settings even when the dialog host commits after the media page',
    async feature => {
      render(<MediaWorkspace feature={feature} />);
      // The media route can commit before its outer, asynchronously loaded
      // AccountMenu. The settings must recover when the host is added later.
      const toolbar = document.createElement('div');
      toolbar.id = 'workspace-toolbar';
      document.body.appendChild(toolbar);
      const dialog = document.createElement('div');
      const portal = document.createElement('div');
      portal.id = 'sterling-media-account-settings';
      dialog.appendChild(portal);
      document.body.appendChild(dialog);
      act(() => window.dispatchEvent(new Event('sterling-media-menu-open')));
      await waitFor(() => expect(portal.querySelector('.media-account-settings')).not.toBeNull());
      // One player skin: the hamburger carries player actions, not a skin picker.
      expect(screen.queryByRole('group', { name: 'Player interface' })).toBeNull();
      expect(screen.getByRole('button', { name: feature === 'tv' ? 'Default channel' : 'Default station' })).toBeInTheDocument();
      expect(screen.getByRole('button', {
        name: feature === 'tv' ? 'Search TV channels' : 'Search radio stations',
      })).toBeInTheDocument();
      expect(screen.queryByRole('button', {
        name: feature === 'tv' ? 'TV display settings' : 'Radio display settings',
      })).toBeNull();
    },
  );
});

it('keeps only active controls and reattaches them after returning from Kite',async()=>{
 const toolbar=document.createElement('div');toolbar.id='workspace-toolbar';document.body.appendChild(toolbar);
 const {rerender}=render(<MediaWorkspace feature="radio" active={false}/>);
 expect(toolbar.children).toHaveLength(0);
 rerender(<MediaWorkspace feature="radio"/>);
 await waitFor(()=>expect(toolbar.querySelector('[aria-label="Search radio stations"]')).not.toBeNull());
 rerender(<MediaWorkspace feature="radio" active={false}/>);toolbar.remove();
 const replacement=document.createElement('div');replacement.id='workspace-toolbar';document.body.appendChild(replacement);
 rerender(<MediaWorkspace feature="radio"/>);
 await waitFor(()=>expect(replacement.querySelector('[aria-label="Search radio stations"]')).not.toBeNull());
 expect(replacement.querySelectorAll('[aria-label="Search radio stations"]')).toHaveLength(1);
});

it('uses the real lazy TV/Radio workspace within one React renderer',async()=>{
  // A duplicated React dispatcher crashes immediately at MediaWorkspace's
  // first useState; don't mock the lazy MediaWorkspace itself in this test.
  const original=window.matchMedia;
  Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:()=>({
    matches:true,addEventListener(){},removeEventListener(){},
  })});
  const session:SessionPolicy={user_id:'demo',username:'demo',role:'user',
    administrator:false,policy_revision:1,features:{kite:true,tv:true,radio:true}};
  try{
    const view=render(<MediaDeck current="tv" session={session}/>);
    expect(await screen.findByText('TV mock player')).toBeInTheDocument();
    view.rerender(<MediaDeck current="radio" session={session}/>);
    expect(await screen.findByText('Radio mock player')).toBeInTheDocument();
    expect(screen.queryByText('TV mock player')).toBeNull();
  }finally{
    Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:original});
  }
});
