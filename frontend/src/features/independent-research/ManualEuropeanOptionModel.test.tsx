// @vitest-environment jsdom
import {afterEach,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {ManualEuropeanOptionModel} from './ManualEuropeanOptionModel';
afterEach(cleanup);
const set=(name:string,value:string)=>fireEvent.change(screen.getByLabelText(name),{target:{value}});
function fill(){
  set('Model option type','call');set('Model spot price (₹/unit)','100');set('Model strike (₹)','100');
  set('Remaining calendar days','365');set('Annual continuously compounded rate (%)','5');
  set('Annual continuous yield (%)','0');set('Annual volatility (%)','20');
}
const calculate=()=>fireEvent.click(screen.getByRole('button',{name:'Calculate manual model'}));
it('starts without assumed market data or rates and requires every explicit input including zero yield',()=>{
  render(<ManualEuropeanOptionModel/>);
  expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
  expect(screen.getByLabelText('Annual continuous yield (%)')).toHaveValue('');
  calculate();expect(screen.getByRole('alert')).toBeTruthy();
  expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
  fill();set('Annual continuous yield (%)','');calculate();
  expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
  set('Annual continuous yield (%)','0');calculate();
  expect(screen.getByRole('region',{name:'Manual model results'})).toBeTruthy();
  expect(screen.getByText('Model-derived · manual, unverified assumptions')).toBeTruthy();
});
it('shows unit-labelled Greeks and clears all stale output on edits, option-side or input-basis changes',()=>{
  render(<ManualEuropeanOptionModel/>);fill();calculate();
  const results=screen.getByRole('region',{name:'Manual model results'});
  expect(within(results).getByText('Vega (₹ per 1 percentage point volatility)')).toBeTruthy();
  expect(within(results).getByText('Theta (₹ per calendar day)')).toBeTruthy();
  expect(within(results).getByText('10.45058357')).toBeTruthy();
  for(const [name,value]of [['Model spot price (₹/unit)','101'],['Model option type','put'],['Annual continuously compounded rate (%)','0']]){
    set(name,value);expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();calculate();
    expect(screen.getByRole('region',{name:'Manual model results'})).toBeTruthy();
  }
  set('Model input basis','premium');
  expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
  expect(screen.getByLabelText('Manual option premium (₹/unit)')).toHaveValue('');
});
it('estimates IV from an explicit premium and refuses boundary premiums without output or Greeks',()=>{
  render(<ManualEuropeanOptionModel/>);fill();set('Annual continuously compounded rate (%)','0');
  set('Model input basis','premium');set('Manual option premium (₹/unit)','7.96556746');calculate();
  const results=screen.getByRole('region',{name:'Manual model results'});
  expect(within(results).getByText('Estimated annual IV (%)')).toBeTruthy();
  expect(within(results).getByText('IV premium residual (₹)')).toBeTruthy();
  for(const premium of ['0','100','101','100.000000000000001']){
    set('Manual option premium (₹/unit)',premium);calculate();
    expect(screen.getByRole('alert')).toBeTruthy();
    expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
  }
});
it('refuses unsupported precision and never silently rounds a manual strike',()=>{
  render(<ManualEuropeanOptionModel/>);fill();set('Model strike (₹)','100.000000000000001');calculate();
  expect(screen.getByRole('alert')).toBeTruthy();
  expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
});
