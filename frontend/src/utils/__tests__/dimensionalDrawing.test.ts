import {afterEach,describe,expect,it,vi} from 'vitest';
import {applyDrawingFrame,drawingHtml,escapeDrawingText,measureDrawing,renderDrawing,type DrawingSpec} from '../dimensionalDrawing';
afterEach(()=>{document.body.innerHTML='';vi.restoreAllMocks();});
function specimen(){
  const element=document.createElement('div');
  element.style.cssText='width:200px;height:100px;padding:12px 14px 16px 18px;row-gap:8px;border:1px solid black;border-top-left-radius:12px;box-shadow:rgb(0,0,0) 0px 4px 10px -2px';
  vi.spyOn(element,'getBoundingClientRect').mockReturnValue({x:20,y:30,left:20,top:30,width:400,height:200,right:420,bottom:230,toJSON(){}});
  const button=document.createElement('button');button.textContent='PRIVATE CONTENT';button.value='DO NOT EXPORT';
  vi.spyOn(button,'getBoundingClientRect').mockReturnValue({x:56,y:54,left:56,top:54,width:160,height:44,right:216,bottom:98,toJSON(){}});
  element.append(button);document.body.append(element);return element;
}
const meta={id:'UI-CARD-001',title:'Card',source:'src/Card.tsx',theme:'light'};
function spec():DrawingSpec{return measureDrawing(specimen(),meta);}
describe('dimensional drawing measurement',()=>{
 it('uses computed CSS px, strips document zoom and derives border/shadow geometry',()=>{
  const s=spec();expect(s.values).toMatchObject({W:200,H:100,S1:12,S2:14,S3:16,S4:18,G:8,B:1,R1:12,R2:11,Y:4,BL:10,SP:-2,E1:4,E2:8,E3:12,V1:null});
  expect(s.slots[0]).toEqual({x:18,y:12,width:80,height:22,label:'CONTROL · HUG'});
 });
 it('does not invent asymmetric-border, percent-radius or complex-shadow values',()=>{
  const e=specimen();e.style.borderLeftWidth='2px';e.style.borderTopLeftRadius='50%';e.style.boxShadow='inset 0px 2px 3px black, 0px 4px 8px black';
  const s=measureDrawing(e,meta);for(const code of ['B','R1','R2','BL','E1'])expect(s.values[code]).toBeNull();
 });
 it('refuses elements without layout boxes',()=>{
  const e=specimen();vi.mocked(e.getBoundingClientRect).mockReturnValue({width:0,height:0} as DOMRect);
  expect(()=>measureDrawing(e,meta)).toThrow('layout box');
 });
 it('replaces copy with slots and escapes source strings in exports',()=>{
  const s=spec();s.title='<script>injected</script>';s.source='x" onload="bad';
  const svg=renderDrawing(s);expect(svg).not.toContain('PRIVATE CONTENT');expect(svg).not.toContain('DO NOT EXPORT');
  expect(svg).not.toContain('<script>');expect(svg).toContain('[TBD]');expect(escapeDrawingText('<&"')).toBe('&lt;&amp;&quot;');
  expect(drawingHtml(s)).toContain('window.renderDimensionalDrawing');
  expect(drawingHtml(s)).not.toContain('<script>injected');
 });
 it('sets every frame from time alone, including backward seeking',()=>{
  const host=document.createElement('div');host.innerHTML=renderDrawing(spec());const svg=host.querySelector('svg')!;
  applyDrawingFrame(svg,1.2);const first=svg.outerHTML;
  applyDrawingFrame(svg,7);expect(svg.outerHTML).not.toBe(first);
  applyDrawingFrame(svg,1.2);expect(svg.outerHTML).toBe(first);
  applyDrawingFrame(svg,11);const end=svg.outerHTML;applyDrawingFrame(svg,NaN);expect(svg.outerHTML).toBe(end);
 });
});
