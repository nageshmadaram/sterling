// @vitest-environment jsdom
import {afterEach,describe,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {IndependentExpiryPayoffWorkbench} from './IndependentExpiryPayoffWorkbench';

afterEach(()=>cleanup());

function configureOneCall(){
  fireEvent.change(screen.getByRole('textbox',{name:'Strategy underlying'}),{
    target:{value:'NIFTY'},
  });
  fireEvent.change(screen.getByLabelText('Strategy expiry date'),{
    target:{value:'2026-12-31'},
  });
  fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 strike'}),{
    target:{value:'100'},
  });
  fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 premium'}),{
    target:{value:'10'},
  });
  fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 contracts'}),{
    target:{value:'1'},
  });
  fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 lot size'}),{
    target:{value:'1'},
  });
  fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 entry fee'}),{
    target:{value:'0'},
  });
}

describe('Standalone Sterling independent expiry payoff workbench',()=>{
  it('starts empty and does not claim live prices, contracts or risk',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    expect(screen.getByRole('heading',{name:'Expiry payoff laboratory'})).toBeTruthy();
    expect(screen.getByText(/Enter a valid underlying and common expiry/)).toBeTruthy();
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
    expect(screen.queryByRole('img',{name:/Expiry payoff in Indian rupees/})).toBeNull();
    expect(screen.getByRole('textbox',{name:'Strategy underlying'}).getAttribute('value')).toBe('');
  });
  it('shows analytic tail risk only when all manual values and common expiry are present',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    expect(screen.getByText('Unbounded +∞')).toBeTruthy();
    expect(screen.getByText('₹110.00')).toBeTruthy();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Payoff chart maximum price'}),{
      target:{value:'150'},
    });
    expect(screen.getByRole('img',{name:/Expiry payoff in Indian rupees/})).toBeTruthy();
    fireEvent.change(screen.getByRole('combobox',{name:'Leg 1 position'}),{
      target:{value:'short'},
    });
    expect(screen.getByText('Unbounded −∞')).toBeTruthy();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Scenario expiry price'}),{
      target:{value:'150'},
    });
    expect(screen.getByText('-₹40.00')).toBeTruthy();
  });
  it('rejects invalid entered premiums and disables results when a new leg is incomplete',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 premium'}),{
      target:{value:'-1'},
    });
    expect(screen.getByRole('alert')).toBeTruthy();
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 premium'}),{
      target:{value:'10'},
    });
    expect(screen.getByText('Unbounded +∞')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Add option leg'}));
    expect(screen.getByText(/Enter a valid underlying and common expiry/)).toBeTruthy();
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
  });
  it('presents only explicitly entered scenario prices with per-leg attribution',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.change(screen.getByRole('textbox',{name:'Scenario matrix expiry prices'}),{
      target:{value:'90,110,150'},
    });
    expect(screen.getByRole('table')).toBeTruthy();
    expect(screen.getByText('₹90.00')).toBeTruthy();
    expect(screen.getByText('₹150.00')).toBeTruthy();
    expect(screen.getByRole('row',{name:/₹150.00/})).toBeTruthy();
    fireEvent.change(screen.getByRole('textbox',{name:'Scenario matrix expiry prices'}),{
      target:{value:'90,invalid'},
    });
    expect(screen.getByRole('alert')).toBeTruthy();
    expect(screen.queryByRole('table')).toBeNull();
  });
  it('refuses whitespace-only underlying and does not silently infer an instrument',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.change(screen.getByRole('textbox',{name:'Strategy underlying'}),{
      target:{value:'   '},
    });
    expect(screen.getByText(/Enter a valid underlying and common expiry/)).toBeTruthy();
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
  });
  it('does not round away a sub-paise loss in the displayed risk envelope',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 premium'}),{
      target:{value:'0.00000001'},
    });
    expect(screen.getByText('-₹0.00000001')).toBeTruthy();
  });
  it('builds only empty direction skeletons without inventing prices, quantities or fees',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    fireEvent.change(screen.getByRole('combobox',{name:'Select option leg pattern'}),{
      target:{value:'put-call-condor'},
    });
    fireEvent.click(screen.getByRole('button',{name:'Create empty leg pattern'}));
    expect(screen.getAllByRole('spinbutton',{name:/strike/})).toHaveLength(4);
    expect(screen.getByRole('spinbutton',{name:'Leg 4 strike'}).getAttribute('value')).toBe('');
    expect(screen.getByRole('spinbutton',{name:'Leg 1 premium'}).getAttribute('value')).toBe('');
    expect(screen.getByRole('spinbutton',{name:'Leg 4 lot size'}).getAttribute('value')).toBe('');
    expect(screen.getByRole('combobox',{name:'Leg 1 option type'})).toHaveProperty('value','put');
    expect(screen.getByRole('combobox',{name:'Leg 2 position'})).toHaveProperty('value','short');
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
  });
  it('requires confirm before a leg template can overwrite entered values',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.change(screen.getByRole('combobox',{name:'Select option leg pattern'}),{
      target:{value:'long-straddle'},
    });
    fireEvent.click(screen.getByRole('button',{name:'Create empty leg pattern'}));
    expect(screen.getByRole('group',{name:'Confirm replacement of entered legs'})).toBeTruthy();
    expect(screen.getByRole('spinbutton',{name:'Leg 1 strike'}).getAttribute('value')).toBe('100');
    fireEvent.click(screen.getByRole('button',{name:'Cancel replacement'}));
    expect(screen.queryByRole('group',{name:'Confirm replacement of entered legs'})).toBeNull();
    expect(screen.getByRole('spinbutton',{name:'Leg 1 strike'}).getAttribute('value')).toBe('100');
    fireEvent.click(screen.getByRole('button',{name:'Create empty leg pattern'}));
    fireEvent.click(screen.getByRole('button',{name:'Confirm replace legs'}));
    expect(screen.getAllByRole('spinbutton',{name:/strike/})).toHaveLength(2);
    expect(screen.getByRole('spinbutton',{name:'Leg 1 strike'}).getAttribute('value')).toBe('');
    expect(screen.getByRole('textbox',{name:'Strategy underlying'}).getAttribute('value')).toBe('NIFTY');
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
  });
  it('requires explicit common contract expiry instead of silently mixing legs',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.change(screen.getByLabelText('Strategy expiry date'),{
      target:{value:''},
    });
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
  });
  it('exports validated manual assumptions and confirms import replacement',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.click(screen.getByRole('button',{name:'Prepare configuration JSON'}));
    const text=(screen.getByRole('textbox',{name:'Research configuration JSON'}) as HTMLTextAreaElement).value;
    expect(JSON.parse(text).provenance).toBe('manual-unverified');
    expect(screen.getByRole('link',{name:'Download validated assumptions JSON'})).toBeTruthy();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Leg 1 strike'}),{target:{value:'200'}});
    fireEvent.click(screen.getByRole('button',{name:'Import manual configuration'}));
    expect(screen.getByRole('spinbutton',{name:'Leg 1 strike'})).toHaveProperty('value','200');
    fireEvent.click(screen.getByRole('button',{name:'Cancel import'}));
    expect(screen.getByRole('spinbutton',{name:'Leg 1 strike'})).toHaveProperty('value','200');
    fireEvent.click(screen.getByRole('button',{name:'Import manual configuration'}));
    fireEvent.click(screen.getByRole('button',{name:'Confirm import replacement'}));
    expect(screen.getByRole('spinbutton',{name:'Leg 1 strike'})).toHaveProperty('value','100');
    expect(screen.getByText('₹110.00')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Add option leg'}));
    expect(screen.getAllByRole('spinbutton',{name:/strike/})).toHaveLength(2);
  });
  it('invalidates import confirmation when the JSON is edited and never exports incomplete scenarios',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);
    configureOneCall();
    fireEvent.click(screen.getByRole('button',{name:'Prepare configuration JSON'}));
    fireEvent.click(screen.getByRole('button',{name:'Import manual configuration'}));
    fireEvent.change(screen.getByRole('textbox',{name:'Research configuration JSON'}),{target:{value:'{"access_token":"refuse"}'}});
    expect(screen.queryByRole('group',{name:'Confirm replacement from configuration'})).toBeNull();
    expect(screen.getByRole('button',{name:'Import manual configuration'})).toBeDisabled();
    expect(screen.queryByRole('link',{name:'Download validated assumptions JSON'})).toBeNull();
    fireEvent.change(screen.getByRole('textbox',{name:'Scenario matrix expiry prices'}),{target:{value:'100,invalid'}});
    expect(screen.getByRole('button',{name:'Prepare configuration JSON'})).toBeDisabled();
  });

  it('starts stress inputs empty, previews explicit assumptions and confirms scenario replacement',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);configureOneCall();
    const prices=screen.getByLabelText('Scenario matrix expiry prices');
    expect(screen.getByLabelText('Stress reference price')).toHaveValue('');
    expect(screen.getByRole('button',{name:'Use stress prices'})).toBeDisabled();
    fireEvent.change(prices,{target:{value:'80,120'}});
    fireEvent.change(screen.getByLabelText('Stress reference price'),{target:{value:'100'}});
    fireEvent.change(screen.getByLabelText('Stress percentage changes'),{target:{value:'-10,0,+10'}});
    expect(screen.getByText('Preview expiry prices (₹): 90,100,110')).toBeTruthy();
    expect(prices).toHaveValue('80,120');
    fireEvent.click(screen.getByRole('button',{name:'Use stress prices'}));
    expect(screen.getByRole('group',{name:'Confirm scenario replacement'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Cancel scenario replacement'}));
    expect(prices).toHaveValue('80,120');
    fireEvent.click(screen.getByRole('button',{name:'Use stress prices'}));
    fireEvent.click(screen.getByRole('button',{name:'Confirm replace scenarios'}));
    expect(prices).toHaveValue('90,100,110');
    expect(screen.getByRole('row',{name:/₹90.00/})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Prepare configuration JSON'}));
    const saved=JSON.parse((screen.getByLabelText('Research configuration JSON') as HTMLTextAreaElement).value);
    expect(saved.scenarioPrices).toEqual([90,100,110]);
    expect(saved.provenance).toBe('manual-unverified');
  });
  it('invalidates stress replacement confirmation after input or matrix edits and rejects partial results',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);configureOneCall();
    fireEvent.change(screen.getByLabelText('Scenario matrix expiry prices'),{target:{value:'80'}});
    fireEvent.change(screen.getByLabelText('Stress reference price'),{target:{value:'100'}});
    fireEvent.change(screen.getByLabelText('Stress percentage changes'),{target:{value:'-10'}});
    fireEvent.click(screen.getByRole('button',{name:'Use stress prices'}));
    fireEvent.change(screen.getByLabelText('Stress percentage changes'),{target:{value:'0,0'}});
    expect(screen.queryByRole('group',{name:'Confirm scenario replacement'})).toBeNull();
    expect(screen.getByRole('button',{name:'Use stress prices'})).toBeDisabled();
    expect(screen.getByLabelText('Scenario matrix expiry prices')).toHaveValue('80');
    fireEvent.change(screen.getByLabelText('Stress percentage changes'),{target:{value:'10'}});
    fireEvent.click(screen.getByRole('button',{name:'Use stress prices'}));
    fireEvent.change(screen.getByLabelText('Scenario matrix expiry prices'),{target:{value:'90'}});
    expect(screen.queryByRole('group',{name:'Confirm scenario replacement'})).toBeNull();
  });
  it('imports tiny scenarios without exponent text, clears stress drafts and permits re-export',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);configureOneCall();
    fireEvent.change(screen.getByLabelText('Stress reference price'),{target:{value:'100'}});
    fireEvent.change(screen.getByLabelText('Stress percentage changes'),{target:{value:'0'}});
    fireEvent.click(screen.getByRole('button',{name:'Prepare configuration JSON'}));
    const field=screen.getByLabelText('Research configuration JSON') as HTMLTextAreaElement;
    const saved=JSON.parse(field.value);saved.scenarioPrices=[0.00000001,0];
    fireEvent.change(field,{target:{value:JSON.stringify(saved)}});
    fireEvent.click(screen.getByRole('button',{name:'Import manual configuration'}));
    fireEvent.click(screen.getByRole('button',{name:'Confirm import replacement'}));
    expect(screen.getByLabelText('Scenario matrix expiry prices')).toHaveValue('0.00000001,0');
    expect(screen.getByLabelText('Stress reference price')).toHaveValue('');
    expect(screen.getByLabelText('Stress percentage changes')).toHaveValue('');
    expect(screen.getByRole('button',{name:'Prepare configuration JSON'})).toBeEnabled();
    fireEvent.click(screen.getByRole('button',{name:'Prepare configuration JSON'}));
    expect(JSON.parse(field.value).scenarioPrices).toEqual([0.00000001,0]);
  });
  it('does not accept manual precision already lost during numeric coercion',()=>{
    render(<IndependentExpiryPayoffWorkbench/>);configureOneCall();
    fireEvent.change(screen.getByLabelText('Leg 1 premium'),{target:{value:'10.000000000000001'}});
    expect(screen.queryByText('Unbounded +∞')).toBeNull();
    expect(screen.getByRole('alert')).toBeTruthy();
  });

});
