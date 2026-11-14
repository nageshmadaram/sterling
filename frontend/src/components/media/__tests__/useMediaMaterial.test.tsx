import React,{useRef} from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {render,fireEvent,cleanup} from '@testing-library/react';
import {useMediaMaterial} from '../useMediaMaterial';
import {applyAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
function Frame(){const frame=useRef<HTMLIFrameElement>(null);const loaded=useMediaMaterial(frame);return <iframe onLoad={loaded} ref={frame} title="fixture"/>;}
afterEach(()=>{cleanup();applyAppearance({...DEFAULT_APPEARANCE,preset:''},'light','home');});
it('replays the material after document load and clears it when switching to classic',()=>{
  const view=render(<Frame/>);
  const frame=view.getByTitle('fixture') as HTMLIFrameElement;
  const post=vi.spyOn(frame.contentWindow!,'postMessage');
  applyAppearance({...DEFAULT_APPEARANCE,preset:'stellar'},'light','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({type:'sterling.media.material',preset:'stellar'}),'*');
  post.mockClear();fireEvent.load(frame);
  expect(post).toHaveBeenCalledTimes(1);
  expect(Object.keys(post.mock.calls[0][0].tokens)).toEqual(['sm-bg','sm-surface','sm-text','sm-border','text-muted']);
  applyAppearance({...DEFAULT_APPEARANCE,preset:''},'light','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({preset:'default',tokens:{}}),'*');
});
it('accepts readiness only from its own frame',()=>{
  applyAppearance({...DEFAULT_APPEARANCE,preset:'stellar'},'light','radio');
  const view=render(<Frame/>),frame=view.getByTitle('fixture') as HTMLIFrameElement;
  const post=vi.spyOn(frame.contentWindow!,'postMessage');
  fireEvent(window,new MessageEvent('message',{source:window,data:{type:'sterling.radio.ready'}}));
  expect(post).not.toHaveBeenCalled();
  fireEvent(window,new MessageEvent('message',{source:frame.contentWindow,data:{type:'sterling.radio.ready'}}));
  expect(post).toHaveBeenCalledTimes(1);
});

it('Stellar media materials propagate across variants and clear without affecting playback commands',()=>{
  const view=render(<Frame/>);
  const frame=view.getByTitle('fixture') as HTMLIFrameElement;
  const post=vi.spyOn(frame.contentWindow!,'postMessage');
  applyAppearance({...DEFAULT_APPEARANCE,preset:'stellar'},'light','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({
    type:'sterling.media.material',
    preset:'stellar',
    tokens:expect.objectContaining({'sm-bg':'#f6f7f6','sm-surface':'#ffffff'}),
  }),'*');
  applyAppearance({...DEFAULT_APPEARANCE,preset:'stellar-dark'},'dark','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({
    type:'sterling.media.material',
    preset:'stellar-dark',
    tokens:expect.objectContaining({'sm-bg':'#0b1018','sm-surface':'#141d29'}),
  }),'*');
  post.mockClear();
  applyAppearance({...DEFAULT_APPEARANCE,preset:''},'dark','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({
    type:'sterling.media.material',preset:'default',tokens:{},
  }),'*');
  expect(post.mock.calls.every(call => (call[0] as {type:string}).type==='sterling.media.material')).toBe(true);
});
