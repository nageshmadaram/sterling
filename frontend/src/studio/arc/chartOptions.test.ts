import {expect,it,vi} from 'vitest';
import {applyEditionChartChrome,resolveStudioChrome} from './chartOptions';
import {applyChartChrome,type ChartChrome} from '../../components/charts/chartChrome';
import type {IChartApi} from 'lightweight-charts';
const fallback:ChartChrome={bg:'#111111',surface:'#222222',border:'#333333',dim:'#aaaaaa',text:'#ffffff',fontFamily:'sans-serif'};
it('resolves a chart from its scoped surface instead of Current document tokens',()=>{
 const host=document.createElement('div');document.body.append(host);host.style.setProperty('--su-paper','#ffffff');host.style.setProperty('--su-ink','#161a18');host.style.setProperty('--su-grid','rgba(35, 51, 49, 0.095)');
 const chrome=resolveStudioChrome(host,fallback);expect(chrome.bg).toBe('#ffffff');expect(chrome.text).toBe('#161a18');expect(chrome.grid).toBe('rgba(35, 51, 49, 0.095)');host.remove();
});
it('repaints in place without resetting data or visible range',()=>{
 const applyOptions=vi.fn(),fitContent=vi.fn(),setData=vi.fn(),remove=vi.fn();const chart={applyOptions,fitContent,setData,remove} as unknown as IChartApi;
 applyChartChrome(chart,{...fallback,fontSize:12,grid:'rgba(35, 51, 49, 0.095)'});
 expect(applyOptions).toHaveBeenCalledWith(expect.objectContaining({layout:expect.objectContaining({fontSize:12}),grid:{vertLines:{color:'rgba(35, 51, 49, 0.095)'},horzLines:{color:'rgba(35, 51, 49, 0.095)'}}}));expect(fitContent).not.toHaveBeenCalled();expect(setData).not.toHaveBeenCalled();expect(remove).not.toHaveBeenCalled();
});

it('restores the original evidence-chart appearance after Studio without writing data or ranges',()=>{
 const source={layout:{background:{type:'solid',color:'#123456'},textColor:'#abcdef',fontSize:11},grid:{vertLines:{color:'#111111'},horzLines:{color:'#222222'}},crosshair:{mode:1,vertLine:{labelBackgroundColor:'#333333'},horzLine:{labelBackgroundColor:'#444444'}}};
 const applyOptions=vi.fn(),remove=vi.fn(),setData=vi.fn(),fitContent=vi.fn();const chart={options:()=>source,applyOptions,remove,setData,fitContent} as unknown as IChartApi;
 applyEditionChartChrome(chart,false,fallback);expect(applyOptions).not.toHaveBeenCalled();
 applyEditionChartChrome(chart,true,{...fallback,bg:'#ffffff'});expect(applyOptions).toHaveBeenCalledTimes(1);
 applyEditionChartChrome(chart,false,fallback);expect(applyOptions).toHaveBeenLastCalledWith(source);expect(remove).not.toHaveBeenCalled();expect(setData).not.toHaveBeenCalled();expect(fitContent).not.toHaveBeenCalled();
});
