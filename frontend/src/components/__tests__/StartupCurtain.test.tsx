import {act,cleanup,render} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useEffect} from 'react';
import {StartupCurtain,useStartupPending} from '../StartupCurtain';
beforeEach(()=>{vi.useFakeTimers();vi.stubGlobal('requestAnimationFrame',(f:FrameRequestCallback)=>setTimeout(()=>f(performance.now()),16));vi.stubGlobal('cancelAnimationFrame',clearTimeout);document.body.innerHTML='<div id="sterling-startup" role="status" aria-label="Loading Sterling"><svg/></div><div id="root"></div>';});
afterEach(()=>{cleanup();vi.useRealTimers();vi.unstubAllGlobals();document.body.innerHTML='';});
function Stage({busy,onMount}:{busy:boolean;onMount?:()=>void}){useStartupPending(busy);useEffect(()=>{onMount?.();},[onMount]);return <button>Built workspace</button>;}
it('keeps one icon through stage handoff and reveals the already-built UI once',async()=>{
 const mounted=vi.fn();const tree=(stage:number)=><><Stage key={stage===1?'session':'workspace'} busy={stage!==3} onMount={mounted}/><StartupCurtain/></>;
 const ui=render(tree(1),{container:document.getElementById('root')!});
 expect(document.documentElement.dataset.startup).toBe('loading');expect(document.getElementById('root')).toHaveAttribute('inert');
 ui.rerender(tree(2));await act(()=>vi.advanceTimersByTimeAsync(100));
 expect(document.documentElement.dataset.startup).toBe('loading');
 expect(document.querySelectorAll('#sterling-startup')).toHaveLength(1);expect(document.getElementById('sterling-startup')).toHaveTextContent('');
 ui.rerender(tree(3));await act(()=>vi.advanceTimersByTimeAsync(32));
 expect(document.documentElement.dataset.startup).toBe('ready');expect(document.getElementById('root')).not.toHaveAttribute('inert');
 expect(mounted).toHaveBeenCalledTimes(2);
});
it('releases the curtain for a real error so recovery controls remain available',async()=>{
 const ui=render(<><Stage busy/><StartupCurtain/></>,{container:document.getElementById('root')!});
 ui.rerender(<><Stage busy={false}/><p role="alert">Connection unavailable</p><StartupCurtain/></>);
 await act(()=>vi.advanceTimersByTimeAsync(32));expect(document.documentElement.dataset.startup).toBe('ready');
 expect(document.querySelector('[role=alert]')).toHaveTextContent('Connection unavailable');
});

it('keeps the verified shell usable during media switches but still masks fresh authentication',async()=>{
 function Media({busy}:{busy:boolean}){useStartupPending(busy,true);return <button>Player navigation</button>;}
 const tree=(media:boolean,auth=false)=><><Media busy={media}/><Stage busy={auth}/><StartupCurtain/></>;
 const ui=render(tree(false),{container:document.getElementById('root')!});
 await act(()=>vi.advanceTimersByTimeAsync(32));expect(document.documentElement.dataset.startup).toBe('ready');
 ui.rerender(tree(true));await act(()=>vi.advanceTimersByTimeAsync(32));
 expect(document.documentElement.dataset.startup).toBe('ready');expect(document.getElementById('root')).not.toHaveAttribute('inert');
 ui.rerender(tree(true,true));expect(document.documentElement.dataset.startup).toBe('loading');expect(document.getElementById('root')).toHaveAttribute('inert');
});

it('on first load also waits for the first data to settle, capped so a stream cannot hold it', async () => {
  const { QueryClient } = await import('@tanstack/react-query');
  const client = new QueryClient();
  document.documentElement.dataset.startup = 'loading'; // as index.html ships
  let finish!: (v: number) => void;
  void client.fetchQuery({ queryKey: ['pcr'], queryFn: () => new Promise<number>(r => { finish = r; }) });
  render(<StartupCurtain queryClient={client} />, { container: document.getElementById('root')! });
  await act(() => vi.advanceTimersByTimeAsync(1000));
  expect(document.documentElement.dataset.startup).toBe('loading');
  finish(1);
  await act(() => vi.advanceTimersByTimeAsync(400));
  expect(document.documentElement.dataset.startup).toBe('ready');
});
it('lifts after the cap even if a query never settles', async () => {
  const { QueryClient } = await import('@tanstack/react-query');
  const client = new QueryClient();
  document.documentElement.dataset.startup = 'loading'; // as index.html ships
  void client.fetchQuery({ queryKey: ['stream'], queryFn: () => new Promise(() => {}) });
  render(<StartupCurtain queryClient={client} />, { container: document.getElementById('root')! });
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(document.documentElement.dataset.startup).toBe('loading');
  await act(() => vi.advanceTimersByTimeAsync(1200));
  expect(document.documentElement.dataset.startup).toBe('ready');
});
