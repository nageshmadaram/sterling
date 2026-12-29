import React from 'react';
import {describe,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,within} from '@testing-library/react';
import {StrategyBoardFooter} from '../StrategyBoardFooter';

describe('strategy options recovery',()=>{
 for(const name of ['Gamma Unwind','Snapback','EMA Trend'])it(`preserves ${name} controls and returns focus without scanning`,()=>{
  const scan=vi.fn(),reset=vi.fn();
  render(<div className="stellar-app"><StrategyBoardFooter name={name} onReset={reset}>
   <div><button onClick={scan}>Scan now</button><span>Market closed</span><label>Mode<select aria-label="Review mode"><option>Swing</option><option>Intraday</option></select></label></div>
   <p role="alert">Coverage incomplete</p>
  </StrategyBoardFooter></div>);
  const trigger=screen.getByRole('button',{name:name==='Gamma Unwind'?'Gamma history and coverage':`${name} options`});
  expect(screen.queryByRole('button',{name:'Scan now'})).toBeNull();
  trigger.focus();fireEvent.click(trigger);
  const dialog=screen.getByRole('dialog');
  expect(within(dialog).getByRole('button',{name:'Scan now'})).toBeEnabled();
  expect(within(dialog).getByRole('combobox',{name:'Review mode'})).toBeInTheDocument();
  expect(within(dialog).getByRole('alert')).toHaveTextContent('Coverage incomplete');
  expect(scan).not.toHaveBeenCalled();expect(reset).not.toHaveBeenCalled();
  expect(document.querySelector('.stellar-app')).toHaveAttribute('inert');
  fireEvent.keyDown(document,{key:'Escape'});
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(document.querySelector('.stellar-app')).not.toHaveAttribute('inert');
  expect(trigger).toHaveFocus();expect(scan).not.toHaveBeenCalled();
 });
});
