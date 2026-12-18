import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {SignalBoard} from '../../components/kite/board/SignalBoard';
import type {BoardSignal} from '../../components/kite/board/boardTypes';
import {useEditionStore} from '../editionStore';
const now=Date.UTC(2026,11,18,4,0);
const row:BoardSignal={id:'identity-1',engine:'gamma_move',underlying:'NIFTY',instrument:{symbol:'NIFTY24DEC24000CE',exchange:'NFO',kind:'option',optionType:'CE',quoteKey:null},direction:'long',status:'running',atMs:now,levels:{ltp:150,entry:140,stop:130,trail:135,target:null,exit:null},sizing:{quantity:null,lots:null,atRiskInr:null,deployedInr:null},score:null,reason:null,sections:[]};
let original:PropertyDescriptor|undefined;
beforeEach(()=>{useEditionStore.getState().clear();original=Object.getOwnPropertyDescriptor(HTMLElement.prototype,'offsetWidth');Object.defineProperty(HTMLElement.prototype,'offsetWidth',{configurable:true,get:()=>390});});
afterEach(()=>{cleanup();useEditionStore.getState().clear();if(original)Object.defineProperty(HTMLElement.prototype,'offsetWidth',original);else delete (HTMLElement.prototype as {offsetWidth?:number}).offsetWidth;vi.restoreAllMocks();});
it('changes row presentation without remounting expanded owner content or submitting actions',()=>{
 const chart=vi.fn(),trade=vi.fn(),toggle=vi.fn();
 render(<div data-edition="studio"><SignalBoard signals={[row]} openId={row.id} nowMs={now} onToggle={toggle} renderDetail={()=><input aria-label="Retained owner draft" defaultValue="original"/>} renderChart={()=><button onClick={chart}>Source chart</button>} renderTrade={()=><button onClick={trade}>Review source order</button>}/></div>);
 const input=screen.getByLabelText('Retained owner draft');fireEvent.change(input,{target:{value:'keep this draft'}});
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 expect(screen.getByRole('article',{name:'NIFTY Open'})).toBeVisible();expect(screen.getByLabelText('Retained owner draft')).toBe(input);expect(input).toHaveValue('keep this draft');
 fireEvent.click(screen.getByRole('article'));expect(trade).not.toHaveBeenCalled();expect(toggle).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Source chart'}));expect(chart).toHaveBeenCalledTimes(1);expect(trade).not.toHaveBeenCalled();
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(screen.queryByRole('article')).toBeNull();expect(screen.getByLabelText('Retained owner draft')).toBe(input);expect(input).toHaveValue('keep this draft');
});
it('does not apply the new card renderer to archived strategy identities',()=>{
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 const view=render(<SignalBoard signals={[{...row,engine:'intraday'}]} openId={null} nowMs={now} onToggle={()=>{}}/>);
 expect(view.container.querySelector('.sb-row')).not.toBeNull();expect(screen.queryByRole('article')).toBeNull();
});
