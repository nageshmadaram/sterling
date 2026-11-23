vi.mock('../../../hooks/useProtectedMediaDocument',()=>({useProtectedMediaDocument:(kind:string)=>({url:'/api/v1/media/'+kind+'/document',error:''})}));
import {act,cleanup,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import '@testing-library/jest-dom/vitest';
import {TvWorkspace} from '../../tv/TvWorkspace';
import {RadioWorkspace} from '../../radio/RadioWorkspace';

afterEach(()=>{cleanup();vi.restoreAllMocks();vi.useRealTimers();});
it.each(['tv','radio'] as const)('queues only the latest valid %s suggestion request and retains its correlation',kind=>{
 const Workspace=kind==='tv'?TvWorkspace:RadioWorkspace;render(<Workspace/>);
 const frame=screen.getByTitle(kind==='tv'?'SterlingHQ TV player':'SterlingHQ Radio player') as HTMLIFrameElement;
 const post=vi.spyOn(frame.contentWindow!,'postMessage');
 const command=(detail:unknown)=>act(()=>{window.dispatchEvent(new CustomEvent(`sterling-${kind}-command`,{detail}));});
 const receive=(type:string,data:Record<string,unknown>={})=>act(()=>{window.dispatchEvent(new MessageEvent('message',{source:frame.contentWindow,origin:'null',data:{type,...data}}));});
 command({action:'explore',token:'must-not-cross'});
 command({action:'suggest',value:'News',requestId:'request-old'});
 command({action:'suggest',value:'News',requestId:'request-new',token:'must-not-cross'});
 command({action:'suggest',value:'x'.repeat(201),requestId:'invalid'});
 receive(`sterling.${kind}.ready`);
 expect(post.mock.calls.map(call=>call[0])).toContainEqual({type:`sterling.${kind}.command`,action:'explore'});
 const suggestions=post.mock.calls.map(call=>call[0]).filter(message=>message.action==='suggest');
 expect(suggestions).toEqual([{type:`sterling.${kind}.command`,action:'suggest',value:'News',requestId:'request-new'}]);
 const relayed=vi.fn();window.addEventListener(`sterling-${kind}-suggestions`,relayed);
 try {
  receive(`sterling.${kind}.suggestions`,{query:'News',requestId:'request-new',items:[{id:'news',label:'News'}]});
  expect(relayed.mock.calls[0][0].detail).toMatchObject({query:'News',requestId:'request-new',items:[{id:'news',label:'News'}]});
  receive(`sterling.${kind}.suggestions`,{query:'News',requestId:{bad:true},items:[]});
  expect(relayed).toHaveBeenCalledTimes(1);
 } finally {window.removeEventListener(`sterling-${kind}-suggestions`,relayed);}
});

it('keeps the TV initialization deadline stable across callback changes and uses the newest callback',()=>{
 vi.useFakeTimers();const first=vi.fn(),latest=vi.fn();
 const {rerender}=render(<TvWorkspace onState={first}/>);
 act(()=>vi.advanceTimersByTime(10000));
 rerender(<TvWorkspace onState={latest}/>);
 act(()=>vi.advanceTimersByTime(5000));
 expect(screen.getByRole('alert')).toBeInTheDocument();
 const frame=screen.getByTitle('SterlingHQ TV player') as HTMLIFrameElement;
 act(()=>{
  for(const data of [{type:'sterling.tv.ready'},{type:'sterling.tv.painted'},{type:'sterling.tv.state',theme:'library',query:'News'}])window.dispatchEvent(new MessageEvent('message',{source:frame.contentWindow,origin:'null',data}));
 });
 expect(screen.queryByRole('alert')).toBeNull();
 expect(first).not.toHaveBeenCalled();expect(latest).toHaveBeenCalledWith({theme:'library',query:'News'});
});

it.each(['tv','radio'] as const)('same-owner preference retry retains %s iframe; owner change refreshes it',kind=>{
 const Workspace=kind==='tv'?TvWorkspace:RadioWorkspace;
 render(<Workspace/>);
 const title=kind==='tv'?'SterlingHQ TV player':'SterlingHQ Radio player';
 const original=screen.getByTitle(title) as HTMLIFrameElement;
 const emit=(ownerChanged:boolean)=>act(()=>window.dispatchEvent(new CustomEvent('sterling-preferences-hydrated',{detail:{ownerChanged}})));
 emit(false);
 expect(screen.getByTitle(title)).toBe(original);
 emit(true);
 expect(screen.getByTitle(title)).not.toBe(original);
});
it('clears a prior TV failure while reloading hydrated preferences',()=>{
 vi.useFakeTimers();render(<TvWorkspace/>);
 act(()=>vi.advanceTimersByTime(15000));expect(screen.getByRole('alert')).toBeInTheDocument();
 act(()=>window.dispatchEvent(new Event('sterling-preferences-hydrated')));
 expect(screen.queryByRole('alert')).toBeNull();expect(screen.getByTestId('sterling-tv-workspace')).toHaveAttribute('aria-busy','true');
});

it.each([
 ['radio','library'],
 ['tv','guide'],
] as const)('relays allowlisted %s contextual navigation only to its own ready media frame', (kind,destination)=>{
 const Workspace=kind==='tv'?TvWorkspace:RadioWorkspace;
 render(<Workspace/>);
 const frame=screen.getByTitle(kind==='tv'?'SterlingHQ TV player':'SterlingHQ Radio player') as HTMLIFrameElement;
 const post=vi.spyOn(frame.contentWindow!,'postMessage');
 const command=(detail:unknown)=>act(()=>window.dispatchEvent(new CustomEvent(`sterling-${kind}-command`,{detail})));
 command({action:'section',value:'https://unsafe.example/',token:'private'});
 command({action:'section',value:destination,token:'private'});
 expect(post.mock.calls.map(call=>call[0]).filter(item=>item?.action==='section')).toEqual([]);
 act(()=>window.dispatchEvent(new MessageEvent('message',{
  source:frame.contentWindow,origin:'null',data:{type:`sterling.${kind}.ready`}
 })));
 expect(post.mock.calls.map(call=>call[0]).filter(item=>item?.action==='section')).toEqual([
  {type:`sterling.${kind}.command`,action:'section',value:destination}
 ]);
});
