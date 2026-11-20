import React from 'react';
import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { RadioWorkspace } from '../RadioWorkspace';
vi.mock('../../../hooks/useProtectedMediaDocument', () => ({ useProtectedMediaDocument: () => ({ url: '/api/v1/media/radio/document', error: '' }) }));

beforeEach(() => localStorage.clear());
afterEach(() => {cleanup();localStorage.clear();vi.restoreAllMocks();});
function fromFrame(type:string,extra:Record<string,unknown>={},origin='null'){
  const frame=screen.getByTitle('SterlingHQ Radio player') as HTMLIFrameElement;
  act(()=>window.dispatchEvent(new MessageEvent('message',{
    data:{type,...extra},source:frame.contentWindow,origin,
  })));
}
describe('Radio workspace isolation', () => {
  it('does not permit same-origin access to Kite credentials', () => {
    render(<RadioWorkspace />);
    const frame=screen.getByTitle('SterlingHQ Radio player');
    expect(frame).toHaveAttribute('src','/api/v1/media/radio/document');
    expect(frame).toHaveAttribute('referrerpolicy','no-referrer');
    expect(frame.getAttribute('sandbox')).not.toContain('allow-same-origin');
    expect(frame.getAttribute('sandbox')).not.toContain('allow-top-navigation');
  });
  it('hydrates only Radio preference keys on load', () => {
    localStorage.setItem('sterling.radio.omnicast_v11_liked','["FM"]');
    localStorage.setItem('sterling.auth.token','SECRET');
    render(<RadioWorkspace />);
    const frame=screen.getByTitle('SterlingHQ Radio player') as HTMLIFrameElement;
    const post=vi.spyOn(frame.contentWindow!,'postMessage');
    fireEvent.load(frame);
    expect(post).toHaveBeenCalledWith(expect.objectContaining({type:'sterling.radio.hydrate',hostHeader:true,appearance:expect.any(String),
      values:{omnicast_v11_liked:'["FM"]'}}),'*');
    fromFrame('sterling.radio.ready');
    expect(screen.queryByText('Loading Radio…')).toBeNull();
  });
  it('ignores unauthorized frame messages and nonallowlisted keys', () => {
    render(<RadioWorkspace />);
    fireEvent.load(screen.getByTitle('SterlingHQ Radio player'));
    fromFrame('sterling.radio.save',{key:'sterling.auth.token',value:'STOLEN'});
    fromFrame('sterling.radio.save',{key:'omnicast_v11_liked',value:'["FM"]'},'https://evil.example');
    expect(localStorage.getItem('sterling.radio.omnicast_v11_liked')).toBeNull();
    fromFrame('sterling.radio.save',{key:'omnicast_v11_liked',value:'["FM"]'});
    expect(localStorage.getItem('sterling.radio.omnicast_v11_liked')).toBe('["FM"]');
  });
  it('acknowledges repeated ready signals and recovers after a missed initial signal',()=>{
    vi.useFakeTimers();
    render(<RadioWorkspace />);
    const frame=screen.getByTitle('SterlingHQ Radio player') as HTMLIFrameElement;
    const post=vi.spyOn(frame.contentWindow!,'postMessage');
    act(()=>vi.advanceTimersByTime(15000));
    expect(screen.getByRole('alert')).toBeInTheDocument();
    fromFrame('sterling.radio.ready');
    expect(screen.getByRole('alert')).toBeInTheDocument();
    fromFrame('sterling.radio.painted');
    expect(screen.queryByRole('alert')).toBeNull();
    expect(post).toHaveBeenCalledWith({type:'sterling.radio.ack'},'*');
    vi.useRealTimers();
  });
  it('queues commands until ready and migrates a legacy skin id in player state to library',()=>{
    const state=vi.fn();render(<RadioWorkspace onState={state} />);
    const frame=screen.getByTitle('SterlingHQ Radio player') as HTMLIFrameElement;
    const post=vi.spyOn(frame.contentWindow!,'postMessage');
    // A legacy skin id from an older host is normalised to the single Library skin.
    fireEvent(window,new CustomEvent('sterling-radio-command',{detail:{action:'theme',value:'ytmusic'}}));
    expect(post).not.toHaveBeenCalled();
    fromFrame('sterling.radio.ready');
    expect(post).toHaveBeenCalledWith({type:'sterling.radio.command',action:'theme',value:'library'},'*');
    fromFrame('sterling.radio.state',{theme:'library',query:'BBC'});
    expect(state).toHaveBeenCalledWith({theme:'library',query:'BBC'});
    fromFrame('sterling.radio.state',{theme:'netflix',query:'News'}); // legacy migration
    expect(state).toHaveBeenLastCalledWith({theme:'library',query:'News'});
    fromFrame('sterling.radio.state',{theme:'bogus',query:'BBC'});
    expect(state).toHaveBeenCalledTimes(2);
  });
  it('reloads from Radio header command',()=>{
    render(<RadioWorkspace />);
    const oldFrame=screen.getByTitle('SterlingHQ Radio player');
    fireEvent(window,new Event('sterling-radio-reload'));
    expect(screen.getByTitle('SterlingHQ Radio player')).not.toBe(oldFrame);
  });
});

it('persists source URLs inside the allowlisted config and hydrates them on remount',()=>{
 const config=JSON.stringify({catalogSources:[{id:'personal',name:'Personal stations',url:'https://example.com/radio.m3u',kind:'m3u',enabled:true}],catalogFilters:{language:'telugu'}});
 render(<RadioWorkspace/>);fireEvent.load(screen.getByTitle('SterlingHQ Radio player'));
 fromFrame('sterling.radio.save',{key:'omnicast_v11_config',value:config});
 expect(localStorage.getItem('sterling.radio.omnicast_v11_config')).toBe(config);
 cleanup();render(<RadioWorkspace/>);
 const frame=screen.getByTitle('SterlingHQ Radio player') as HTMLIFrameElement,post=vi.spyOn(frame.contentWindow!,'postMessage');
 fireEvent.load(frame);
 expect(post).toHaveBeenCalledWith(expect.objectContaining({type:'sterling.radio.hydrate',hostHeader:true,appearance:expect.any(String),values:{omnicast_v11_config:config}}),'*');
});

it('hydrates standby silently and activates the same sandbox without navigation',()=>{
 const {rerender}=render(<RadioWorkspace active={false}/>);
 const frame=screen.getByTitle('SterlingHQ Radio player') as HTMLIFrameElement;
 const post=vi.spyOn(frame.contentWindow!,'postMessage');
 fireEvent.load(frame);
 expect(post).toHaveBeenCalledWith(expect.objectContaining({type:'sterling.radio.hydrate',active:false}),'*');
 rerender(<RadioWorkspace active/>);
 expect(screen.getByTitle('SterlingHQ Radio player')).toBe(frame);
 expect(post).toHaveBeenCalledWith({type:'sterling.radio.activate',active:true},'*');
 rerender(<RadioWorkspace active={false}/>);
 expect(post).toHaveBeenCalledWith({type:'sterling.radio.activate',active:false},'*');
});
