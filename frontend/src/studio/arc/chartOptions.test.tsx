import {useRef,type CSSProperties} from 'react';
import {act,cleanup,render,screen} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {useEditionStore} from '../editionStore';
import {useStudioChartChrome} from './chartOptions';
const fallback={bg:'#fff',surface:'#fff',border:'#eee',text:'#111',dim:'#777'};
function Host({visible}:{visible:boolean}){
 const ref=useRef<HTMLDivElement>(null),chrome=useStudioChartChrome(ref,fallback);
 return <>{visible&&<div data-testid="native-host" ref={ref} style={{'--su-paper':'#112211','--su-font':'Inter'} as CSSProperties}/>}<output data-testid="chrome">{chrome.bg}|{chrome.fontFamily}</output></>;
}
afterEach(()=>{cleanup();useEditionStore.getState().clear();});
it('resolves the chart surface when its host appears after a pending read',()=>{
 act(()=>useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio',tone:'dark'}})));const view=render(<Host visible={false}/>);expect(screen.getByTestId('chrome')).toHaveTextContent('#fff');view.rerender(<Host visible/>);expect(screen.getByTestId('chrome')).toHaveTextContent('#112211|Inter');
});
it('repaints typography after the appearance tokens are applied without replacing the host',()=>{
 act(()=>useEditionStore.setState(state=>({pref:{...state.pref,edition:'studio',tone:'light'}})));render(<Host visible/>);const node=screen.getByTestId('native-host');act(()=>{node.style.setProperty('--su-font','Georgia');document.documentElement.dispatchEvent(new Event('sterling-appearance-change'));});expect(screen.getByTestId('native-host')).toBe(node);expect(screen.getByTestId('chrome')).toHaveTextContent('Georgia');
});
