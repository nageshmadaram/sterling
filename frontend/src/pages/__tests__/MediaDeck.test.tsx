import {act,cleanup,render,screen,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {MediaDeck} from '../MediaDeck';
import type {SessionPolicy} from '../WorkspaceRouter';
vi.mock('../MediaWorkspace',()=>({default:({feature,active}:{feature:string;active:boolean})=><div data-testid={feature} data-active={String(active)}/> }));
beforeEach(()=>{document.documentElement.dataset.startup='ready';});
afterEach(cleanup);
const session:SessionPolicy={user_id:'one',username:'one',role:'user',administrator:false,policy_revision:0,features:{radio:true,tv:true,kite:true}};
it('prepares granted media after readiness and retains their DOM across switches',async()=>{
 const {rerender}=render(<MediaDeck current="radio" session={session}/>);
 const radio=await screen.findByTestId('radio');expect(screen.queryByTestId('tv')).toBeNull();
 act(()=>{document.documentElement.dataset.startup='ready';window.dispatchEvent(new Event('sterling-startup-ready'));});
 const tv=await screen.findByTestId('tv',{}, {timeout:4000});expect(tv).toHaveAttribute('data-active','false');expect(tv.closest('[inert]')).not.toBeNull();
 rerender(<MediaDeck current="tv" session={session}/>);
 expect(screen.getByTestId('radio')).toBe(radio);expect(screen.getByTestId('tv')).toBe(tv);expect(tv).toHaveAttribute('data-active','true');
 rerender(<MediaDeck current="kite" session={session}/>);
 expect(radio).toHaveAttribute('data-active','false');expect(tv).toHaveAttribute('data-active','false');
 expect(document.querySelector('[data-testid=kite]')).toBeNull();
});
it('immediately disposes revoked or hidden cached media',async()=>{
 const {rerender}=render(<MediaDeck current="radio" session={session}/>);await screen.findByTestId('radio');
 act(()=>{document.documentElement.dataset.startup='ready';window.dispatchEvent(new Event('sterling-startup-ready'));});await screen.findByTestId('tv',{}, {timeout:4000});
 rerender(<MediaDeck current="radio" session={{...session,features:{...session.features,tv:false}}}/>);
 expect(screen.queryByTestId('tv')).toBeNull();
 rerender(<MediaDeck current="radio" session={{...session,visibility:{radio:false,tv:false,kite:true}}}/>);
 await waitFor(()=>expect(screen.queryByTestId('radio')).toBeNull());
});

it('does not boot unused media while working in Kite or administration',async()=>{
 const {rerender}=render(<MediaDeck current="kite" session={session}/>);
 act(()=>{document.documentElement.dataset.startup='ready';window.dispatchEvent(new Event('sterling-startup-ready'));});
 expect(screen.queryByTestId('radio')).toBeNull();expect(screen.queryByTestId('tv')).toBeNull();
 rerender(<MediaDeck current="administration" session={session}/>);
 expect(screen.queryByTestId('radio')).toBeNull();expect(screen.queryByTestId('tv')).toBeNull();
});

it('mounts only the active granted player on a touch screen, never an inert standby iframe',async()=>{
 const previous=window.matchMedia;
 Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:()=>({
   matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn()
 })});
 try{
  const {rerender}=render(<MediaDeck current="radio" session={session}/>);
  const radio=await screen.findByTestId('radio');
  expect(radio.closest('[inert]')).toBeNull();
  expect(screen.queryByTestId('tv')).toBeNull();
  act(()=>{window.dispatchEvent(new Event('sterling-startup-ready'));});
  await new Promise(resolve=>setTimeout(resolve,80));
  expect(screen.queryByTestId('tv')).toBeNull();
  rerender(<MediaDeck current="tv" session={session}/>);
  const tv=await screen.findByTestId('tv');
  expect(tv.closest('[inert]')).toBeNull();
  expect(screen.queryByTestId('radio')).toBeNull();
  expect(tv).not.toBe(radio);
  expect(document.querySelectorAll('.workspace-media-layer')).toHaveLength(1);
  rerender(<MediaDeck current="radio" session={session}/>);
  const restored=await screen.findByTestId('radio');
  expect(restored).not.toBe(radio);
  expect(restored.closest('[inert]')).toBeNull();
  expect(screen.queryByTestId('tv')).toBeNull();
  rerender(<MediaDeck current="kite" session={session}/>);
  expect(screen.queryByTestId('radio')).toBeNull();
  expect(document.querySelectorAll('.workspace-media-layer')).toHaveLength(0);
 } finally{
  Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:previous});
 }
});
it('does not mount media on touch devices when access is revoked',async()=>{
 const previous=window.matchMedia;
 Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:()=>({
   matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn()
 })});
 try{
  const {rerender}=render(<MediaDeck current="tv" session={session}/>);
  await screen.findByTestId('tv');
  rerender(<MediaDeck current="tv" session={{...session,features:{...session.features,tv:false}}}/>);
  expect(screen.queryByTestId('tv')).toBeNull();
  rerender(<MediaDeck current="radio" session={{...session,visibility:{radio:false,tv:true,kite:true}}}/>);
  expect(screen.queryByTestId('radio')).toBeNull();
 }finally{
  Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:previous});
 }
});
