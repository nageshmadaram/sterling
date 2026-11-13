import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {runInNewContext} from 'node:vm';
import {describe,expect,it} from 'vitest';

const frontend=process.cwd();
const root=resolve(frontend,'..');
const noZoom=readFileSync(resolve(frontend,'public/media/mobile-no-zoom.js'),'utf8');

type Gesture={
 cancelable:boolean;touches?:unknown[];ctrlKey?:boolean;preventDefault():void;
};
function harness(mobile:boolean){
 const listeners=new Map<string,{handler:(e:Gesture)=>void;options:{capture?:boolean;passive?:boolean}}>();
 const viewport={content:'',setAttribute(_name:string,value:string){this.content=value;}};
 const styles=new Map<string,string>();
 const attrs=new Map<string,string>();
 const viewHandlers=new Map<string,()=>void>();
 const visualViewport={width:390,height:844,addEventListener:(name:string,handler:()=>void)=>viewHandlers.set(name,handler)};
 const zoomWindow:{
   matchMedia:(query:string)=>{matches:boolean};
   innerWidth:number;innerHeight:number;visualViewport:typeof visualViewport;
   addEventListener:(name:string,handler:()=>void)=>void;
   SterlingMediaZoom?:{setAllowed:(value:boolean)=>void;getAllowed:()=>boolean};
 }={
  matchMedia:query=>({matches:mobile&&query==='(max-width: 1023px)'}),
  innerWidth:390,innerHeight:844,visualViewport,addEventListener:()=>{}
 };
 const document={
  querySelector:(selector:string)=>selector==='meta[name="viewport"]'?viewport:null,
  documentElement:{setAttribute:(name:string,value:string)=>attrs.set(name,value),
    style:{setProperty:(key:string,value:string)=>styles.set(key,value)}},
  addEventListener:(event:string,handler:(e:Gesture)=>void,options:{capture?:boolean;passive?:boolean})=>
    listeners.set(event,{handler,options})
 };
 // The script detects iPadOS desktop-mode Safari from navigator; a bare vm context has none.
 runInNewContext(noZoom,{window:zoomWindow,document,navigator:{userAgent:'',platform:'',maxTouchPoints:0}});
 function dispatch(type:string,data:Partial<Gesture>={}){
  let prevented=false;
  const event={cancelable:true,preventDefault:()=>{prevented=true;},...data};
  const listener=listeners.get(type);if(!listener)throw Error('Missing '+type+' listener');
  listener.handler(event);return prevented;
 }
 return {dispatch,listeners,viewport,zoom:zoomWindow.SterlingMediaZoom!,visualViewport,viewHandlers,styles,attrs};
}

describe('TV and Radio mobile zoom isolation',()=>{
 it.each(['tv','radio'] as const)('%s declares shared viewport policy and per-player Zoom option',kind=>{
  const html=readFileSync(resolve(root,`backend/app/media_templates/${kind}.html`),'utf8');
  const extras=readFileSync(resolve(frontend,'media/extras.js'),'utf8');
  expect(html).toContain('<script src="/media/mobile-no-zoom.js"></script>');
  expect(html).toContain('maximum-scale=1, user-scalable=no');
  expect(html.indexOf('/media/mobile-no-zoom.js')).toBeLessThan(html.indexOf('</head>'));
  expect(extras).toContain('data-mx-allow-zoom');
  expect(extras).toContain('SterlingMediaZoom?.setAllowed');
 });
 it('blocks zoom by default but retains ordinary one-finger scrolling',()=>{
  const app=harness(true);
  expect(app.zoom.getAllowed()).toBe(false);
  expect(app.dispatch('touchstart',{touches:[{}]})).toBe(false);
  expect(app.dispatch('touchmove',{touches:[{}]})).toBe(false);
  expect(app.dispatch('touchstart',{touches:[{},{}]})).toBe(true);
  expect(app.dispatch('touchmove',{touches:[{},{}]})).toBe(true);
  for(const name of ['gesturestart','gesturechange','gestureend','dblclick'])
   expect(app.dispatch(name)).toBe(true);
  expect(app.dispatch('wheel',{ctrlKey:true})).toBe(true);
  expect(app.dispatch('wheel',{ctrlKey:false})).toBe(false);
 });
 it('turns on native zoom and restores the default when turned off',()=>{
  const app=harness(true);
  app.zoom.setAllowed(true);
  expect(app.zoom.getAllowed()).toBe(true);
  expect(app.attrs.get('data-media-zoom')).toBe('on');
  expect(app.viewport.content).toContain('viewport-fit=cover');
  expect(app.viewport.content).not.toContain('user-scalable=no');
  expect(app.dispatch('touchstart',{touches:[{},{}]})).toBe(false);
  expect(app.dispatch('gesturestart')).toBe(false);
  expect(app.dispatch('dblclick')).toBe(false);
  expect(app.dispatch('wheel',{ctrlKey:true})).toBe(false);
  app.zoom.setAllowed(false);
  expect(app.viewport.content).toContain('maximum-scale=1, user-scalable=no');
  expect(app.dispatch('touchmove',{touches:[{},{}]})).toBe(true);
 });
 it('recalculates the visible height on iOS/Android browser viewport resize',()=>{
  const app=harness(true);
  expect(app.styles.get('--media-viewport-height')).toBe('844px');
  expect(app.styles.get('--media-viewport-width')).toBe('390px');
  app.visualViewport.height=560;
  app.visualViewport.width=360;
  app.viewHandlers.get('resize')?.();
  expect(app.styles.get('--media-viewport-height')).toBe('560px');
  expect(app.styles.get('--media-viewport-width')).toBe('360px');
 });
 it('preserves desktop interactions and noncancelable events',()=>{
  const desktop=harness(false);
  expect(desktop.dispatch('touchstart',{touches:[{},{}]})).toBe(false);
  expect(desktop.dispatch('gesturestart')).toBe(false);
  expect(desktop.dispatch('dblclick')).toBe(false);
  expect(desktop.dispatch('wheel',{ctrlKey:true})).toBe(false);
  const mobile=harness(true);
  expect(mobile.dispatch('touchstart',{touches:[{},{}],cancelable:false})).toBe(false);
  for(const type of ['touchstart','touchmove','gesturestart','gesturechange','gestureend','dblclick','wheel'])
   expect(mobile.listeners.get(type)?.options).toEqual({capture:true,passive:false});
 });
});
