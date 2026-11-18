import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {ExposureStudies} from '../research-workspace/ExposureStudies';
import type {ChainSnapshot} from '../research-workspace/chainAnalytics';

afterEach(cleanup);
it('renders finite visible model marks when only one verified strike is available',()=>{
  const expiry={expiry:'2026-11-26',call_oi:100,put_oi:200,pcr:2,rows:[{strike:100,call_oi:100,put_oi:200,call_iv:20,put_iv:20}]};
  const snapshot:ChainSnapshot={id:'one-strike',kind:'chain',underlying:'NIFTY',exchange:'NFO',source:'authenticated_broker_research_chain',coverage:'returned_strikes_only',asof_ms:Date.parse('2026-11-18T10:00:00+05:30'),spot:100,expiries:[expiry]};
  render(<ExposureStudies snapshot={snapshot} expiry={expiry}/>);
  fireEvent.click(screen.getByText('Greeks and GEX / DEX / VEX / CEX model proxies',{exact:true}));
  fireEvent.change(screen.getByLabelText('Exposure annual rate (%)'),{target:{value:'0'}});
  fireEvent.change(screen.getByLabelText('Exposure continuous yield (%)'),{target:{value:'0'}});
  fireEvent.change(screen.getByRole('combobox',{name:'Assumed provider OI units'}),{target:{value:'units'}});
  fireEvent.change(screen.getByRole('combobox',{name:'Assumed position direction'}),{target:{value:'long-all'}});
  fireEvent.change(screen.getByRole('combobox',{name:'Exposure volatility input'}),{target:{value:'reported'}});
  fireEvent.click(screen.getByRole('button',{name:'Calculate model proxies'}));
  const results=screen.getByRole('region',{name:'Model exposure results'});
  const chart=results.querySelector('svg')!;
  expect(chart.innerHTML).not.toContain('NaN');
  expect(chart.querySelectorAll('circle')).toHaveLength(1);
  expect(Number(chart.querySelector('circle')!.getAttribute('cx'))).toBeGreaterThan(0);
  expect(Number(chart.querySelector('circle')!.getAttribute('cx'))).toBeLessThan(640);
});
