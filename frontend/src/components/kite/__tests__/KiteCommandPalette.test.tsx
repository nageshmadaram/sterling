import {afterEach,beforeEach,it,expect,vi} from 'vitest';
import {render,fireEvent,screen,cleanup} from '@testing-library/react';
import {KiteCommandPalette} from '../KiteCommandPalette';
import {readExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';
beforeEach(()=>{localStorage.clear();useExperienceOptions.setState({options:{...readExperienceOptions(),navHidden:['astro']}});});
afterEach(cleanup);
it('can find a hidden shortcut through authorized command search',()=>{
  const navigate=vi.fn();render(<KiteCommandPalette open onClose={vi.fn()} onNavClick={navigate}/>);
  const search=screen.getByRole('textbox');fireEvent.change(search,{target:{value:'Astrology'}});
  fireEvent.keyDown(search,{key:'Enter'});
  expect(navigate).toHaveBeenCalledWith('astro');
  fireEvent.change(search,{target:{value:'Orders'}});fireEvent.keyDown(search,{key:'Enter'});
  expect(navigate).toHaveBeenCalledWith('orders');
});

it('closes on Escape before delayed input focus and offers a touch close control',()=>{
  const close=vi.fn();render(<KiteCommandPalette open onClose={close} onNavClick={vi.fn()}/>);
  fireEvent.keyDown(document,{key:'Escape'});expect(close).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'Close command palette'}));expect(close).toHaveBeenCalledTimes(2);
});

it('lets the input method handle Enter and Escape while composing a search', () => {
  const close = vi.fn();
  const navigate = vi.fn();
  render(<KiteCommandPalette open onClose={close} onNavClick={navigate}/>);
  const search = screen.getByRole('textbox');
  fireEvent.change(search, {target: {value: 'Orders'}});
  fireEvent.keyDown(search, {key: 'Enter', isComposing: true});
  fireEvent.keyDown(search, {key: 'Escape', keyCode: 229});
  expect(close).not.toHaveBeenCalled();
  expect(navigate).not.toHaveBeenCalled();
  fireEvent.keyDown(search, {key: 'Enter'});
  expect(navigate).toHaveBeenCalledWith('orders');
});

it('offers symbol results only when selecting one can open its chart', () => {
  const close = vi.fn();
  const props = {open: true, onClose: close, onNavClick: vi.fn()};
  const ui = render(<KiteCommandPalette {...props}/>);
  const search = screen.getByRole('textbox');
  expect(search).toHaveFocus();
  fireEvent.change(search, {target: {value: 'NSE:TCS'}});
  expect(screen.getByRole('status')).toHaveTextContent('No matching commands');
  const chart = vi.fn();
  ui.rerender(<KiteCommandPalette {...props} onOpenChart={chart}/>);
  fireEvent.keyDown(search, {key: 'Enter'});
  expect(chart).toHaveBeenCalledWith('NSE:TCS');
  expect(close).toHaveBeenCalledOnce();
});

it('scrolls the keyboard-selected result into view while search retains focus', () => {
  render(<KiteCommandPalette open onOpenChart={vi.fn()} onClose={vi.fn()} onNavClick={vi.fn()}/>);
  const search = screen.getByRole('textbox');
  const result = screen.getByRole('button', {name: /NSE:NIFTY BANK/});
  result.scrollIntoView = vi.fn();
  fireEvent.keyDown(search, {key: 'ArrowDown'});
  expect(result.scrollIntoView).toHaveBeenCalledWith({block: 'nearest'});
  expect(result).toHaveAttribute('data-active', 'true');
  expect(search).toHaveFocus();
});
