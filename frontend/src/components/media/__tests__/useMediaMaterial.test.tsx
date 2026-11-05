import React,{useRef} from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {render,fireEvent,cleanup} from '@testing-library/react';
import {useMediaMaterial} from '../useMediaMaterial';
import {applyAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
function Frame(){const frame=useRef<HTMLIFrameElement>(null);const loaded=useMediaMaterial(frame);return <iframe onLoad={loaded} ref={frame} title="fixture"/>;}
afterEach(()=>{cleanup();applyAppearance(DEFAULT_APPEARANCE,'light','home');});
it('replays the material after document load and clears it when switching to classic',()=>{
  const view=render(<Frame/>);
  const frame=view.getByTitle('fixture') as HTMLIFrameElement;
  const post=vi.spyOn(frame.contentWindow!,'postMessage');
  applyAppearance({...DEFAULT_APPEARANCE,preset:'hallmark-ink'},'light','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({type:'sterling.media.material',preset:'hallmark-ink'}),'*');
  post.mockClear();fireEvent.load(frame);
  expect(post).toHaveBeenCalledTimes(1);
  expect(Object.keys(post.mock.calls[0][0].tokens)).toEqual(['hallmark-bg','hallmark-surface','hallmark-text','hallmark-border','text-muted']);
  applyAppearance(DEFAULT_APPEARANCE,'light','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({preset:'default',tokens:{}}),'*');
});
it('accepts readiness only from its own frame',()=>{
  applyAppearance({...DEFAULT_APPEARANCE,preset:'hallmark-ink'},'light','radio');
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
    tokens:expect.objectContaining({'hallmark-bg':'#f7f5f1','hallmark-surface':'#fffefa'}),
  }),'*');
  applyAppearance({...DEFAULT_APPEARANCE,preset:'stellar-dark'},'dark','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({
    type:'sterling.media.material',
    preset:'stellar-dark',
    tokens:expect.objectContaining({'hallmark-bg':'#0c0c0d','hallmark-surface':'#1c1b1d'}),
  }),'*');
  post.mockClear();
  applyAppearance(DEFAULT_APPEARANCE,'dark','radio');
  expect(post).toHaveBeenLastCalledWith(expect.objectContaining({
    type:'sterling.media.material',preset:'default',tokens:{},
  }),'*');
  expect(post.mock.calls.every(call => (call[0] as {type:string}).type==='sterling.media.material')).toBe(true);
});
