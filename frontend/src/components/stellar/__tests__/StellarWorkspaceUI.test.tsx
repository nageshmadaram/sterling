import {useState} from 'react';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {StellarSectionTabs} from '../StellarWorkspaceUI';
import {StellarTradeDialog} from '../StellarTradeDialog';
import {stellarAmount} from '../StellarFundsOverview';
import {DEFAULT_APPEARANCE,useAppearance} from '../../../appearance/store';
import {useStore} from '../../../store/useStore';

beforeEach(() => {useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light'});useStore.getState().setTheme('light');});
afterEach(() => {cleanup();vi.restoreAllMocks();});
it('navigates sections with roving focus and exposes its controlled panel', () => {
  function Tabs() {const [value,setValue] = useState('one');return <><StellarSectionTabs label="Test sections" value={value} onChange={setValue} options={[{id:'one',label:'One'},{id:'two',label:'Two'},{id:'three',label:'Three'}]} panelId="panel"/><div id="panel" role="tabpanel" aria-label={value}>{value}</div></>;}
  render(<Tabs/>);const first=screen.getByRole('tab',{name:'One'});first.focus();fireEvent.keyDown(first,{key:'ArrowLeft'});
  expect(screen.getByRole('tab',{name:'Three'})).toHaveFocus();expect(screen.getByRole('tabpanel')).toHaveTextContent('three');
  fireEvent.keyDown(document.activeElement!,{key:'Home'});expect(first).toHaveFocus();expect(first).toHaveAttribute('aria-controls','panel');
  expect(screen.getByRole('tab',{name:'Two'})).toHaveAttribute('tabindex','-1');
});
it('portals Stellar transaction dialogs, traps focus and restores the opener on Escape', () => {
  function Dialog() {const [open,setOpen]=useState(false);return <div className="stellar-app"><button onClick={() => setOpen(true)}>Open form</button>{open && <StellarTradeDialog label="New alert" onClose={() => setOpen(false)} legacyStyle={{}}><button>First</button><button>Last</button></StellarTradeDialog>}</div>;}
  render(<Dialog/>);const opener=screen.getByRole('button',{name:'Open form'});opener.focus();fireEvent.click(opener);
  const dialog=screen.getByRole('dialog');expect(dialog.closest('.stellar-app')).toBeNull();expect(document.querySelector('.stellar-app')).toHaveAttribute('inert');
  expect(screen.getByRole('button',{name:'First'})).toHaveFocus();fireEvent.keyDown(document,{key:'Tab',shiftKey:true});expect(screen.getByRole('button',{name:'Last'})).toHaveFocus();
  fireEvent.keyDown(document,{key:'Escape'});expect(screen.queryByRole('dialog')).toBeNull();expect(document.querySelector('.stellar-app')).not.toHaveAttribute('inert');expect(opener).toHaveFocus();
});
it('retains classic transaction markup when Stellar is not active', () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'default',base:'light'});
  const close=vi.fn();const view=render(<StellarTradeDialog label="Test" onClose={close} legacyStyle={{width:380}}><button>Submit</button></StellarTradeDialog>);
  expect(screen.queryByRole('dialog')).toBeNull();expect(view.container).toHaveTextContent('Submit');expect(document.querySelector('.st-modal-backdrop')).toBeNull();
});
it.each([null,undefined,'', '  ',NaN,Infinity,'invalid',true,false])('does not turn missing margin value %s into zero', value => {expect(stellarAmount(value)).toBeNull();});
it.each([[0,0],['0',0],[-20,-20],['12.5',12.5]])('retains a valid reported margin %s', (value,expected) => {expect(stellarAmount(value)).toBe(expected);});
