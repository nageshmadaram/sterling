import {useCallback,useLayoutEffect,useMemo,useRef,useState,type RefObject} from 'react';
import type {ChartChrome} from '../../components/charts/chartChrome';
import {applyChartChrome} from '../../components/charts/chartChrome';
import type {IChartApi} from 'lightweight-charts';
import {useEditionStore} from '../editionStore';
import {useStudioTone} from '../StudioBoundary';
import {useAppearance} from '../../appearance/store';

function captureChrome(chart:IChartApi){
 const options=chart.options();
 return {layout:{...options.layout,background:{...options.layout.background}},grid:{vertLines:{...options.grid.vertLines},horzLines:{...options.grid.horzLines}},crosshair:{...options.crosshair,vertLine:{...options.crosshair.vertLine},horzLine:{...options.crosshair.horzLine}}};
}
const originals=new WeakMap<IChartApi,ReturnType<typeof captureChrome>>();
/** Evidence charts retain their exact Current options; series and range are untouched. */
export function applyEditionChartChrome(chart:IChartApi,studio:boolean,chrome:ChartChrome){
 if(studio){if(!originals.has(chart))originals.set(chart,captureChrome(chart));applyChartChrome(chart,chrome);}
 else {const original=originals.get(chart);if(original){chart.applyOptions(original);originals.delete(chart);}}
}

/** Resolve from the chart's owned surface; the document's Current palette is separate. */
export function resolveStudioChrome(host:HTMLElement,fallback:ChartChrome):ChartChrome {
 const css=getComputedStyle(host);
 const value=(name:string,otherwise:string)=>css.getPropertyValue(`--su-${name}`).trim()||otherwise;
 return {bg:value('paper',fallback.bg),surface:value('paper',fallback.surface),surfaceHover:value('well',fallback.surfaceHover||fallback.surface),border:value('edge',fallback.border),text:value('ink',fallback.text),dim:value('muted',fallback.dim),fontFamily:value('font',fallback.fontFamily||'Inter, system-ui, sans-serif'),fontSize:12,grid:value('grid',fallback.border+'66')};
}
export function useStudioChartChrome(host:RefObject<HTMLElement|null>,fallback:ChartChrome):ChartChrome {
 const studio=useEditionStore(s=>s.pref.edition==='studio');const tone=useStudioTone();const font=useAppearance(s=>s.settings.font);
 const [resolved,setResolved]=useState<ChartChrome|null>(null);
 const latest=useRef({studio,fallback});latest.current={studio,fallback};
 const previous=useRef<{studio:boolean;tone:string;font:string;fallback:ChartChrome;node:HTMLElement|null}|null>(null);
 const resolve=useCallback(()=>{
  if(!latest.current.studio||!host.current)return;
  const next=resolveStudioChrome(host.current,latest.current.fallback);
  setResolved(value=>JSON.stringify(value)===JSON.stringify(next)?value:next);
 },[host]);
 // The chart host can appear after a query resolves, or change with the grid layout.
 useLayoutEffect(()=>{
  const next={studio,tone,font,fallback,node:host.current},last=previous.current;
  if(!last||last.studio!==studio||last.tone!==tone||last.font!==font||last.fallback!==fallback||last.node!==host.current)resolve();
  previous.current=next;
 });
 // Appearance applies CSS tokens in its own layout effect; repaint after that hand-off.
 useLayoutEffect(()=>{
  if(!studio)return;
  const root=document.documentElement;root.addEventListener('sterling-appearance-change',resolve);
  return()=>root.removeEventListener('sterling-appearance-change',resolve);
 },[studio,resolve]);
 return useMemo(()=>studio&&resolved?resolved:fallback,[studio,resolved,fallback]);
}
