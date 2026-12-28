import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {useEditionStore} from '../../../../studio/editionStore';
import {StepUpDynamicMinuteHistory} from '../StepUpDynamicMinuteHistory';
import {StepUpObservedHistory} from '../StepUpObservedHistory';
const day=new Date(Date.now()+330*60000-86400000).toISOString().slice(0,10);
const archive={session_date:day,source:'dynamic_minute_close_proxy',status:'EMPTY',reason:null,research_only:true,actionable:false,live_execution:false,unified_live_qualified:false,option_economics_verified:false,profitability_verified:false,report:{rows:[],row_count:0,row_cap_reached:false,candidate_covered:0,reference_covered:0,context_counts:{},context_reasons:{},gate_audit_by_symbol:{},research_only:true,actionable:false,live_execution:false}};
const post=vi.hoisted(()=>vi.fn());
vi.mock('../../../../utils/api',()=>({api:{get:vi.fn(),post}}));
vi.mock('../../../../hooks/useKite',()=>({useKiteStatus:()=>({data:{account_id:'review',connected:false}})}));
vi.mock('../../../../store/useViewStore',()=>({useIsSimulation:()=>false}));
vi.mock('@tanstack/react-query',()=>({useQueryClient:()=>({setQueryData:vi.fn()}),useQuery:({queryKey}:{queryKey:string[]})=>({data:queryKey[0]==='stepup-observed-history'?{session_date:day,rows:[],reason:'NO_RECORDED_EVIDENCE',live_execution:false,research_only:true,active_state_restorable:false,capacity_reached:false}:queryKey[0]==='stepup-dynamic-minute-history'?archive:undefined,isError:false,isFetching:false,refetch:vi.fn()})}));
beforeEach(()=>{post.mockClear();useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));});
afterEach(cleanup);
it('shares Dynamic history side, search and context filters with Current without recovery requests',()=>{
 render(<StepUpDynamicMinuteHistory account="review" day={day} connected={false}/>);const side=screen.getByLabelText('Dynamic historical side'),search=screen.getByRole('searchbox');fireEvent.change(side,{target:{value:'PE'}});fireEvent.change(search,{target:{value:'Retain local search'}});fireEvent.change(screen.getByLabelText('Context outcome'),{target:{value:'CONTEXT_UNAVAILABLE'}});
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));expect(screen.getByRole('button',{name:'PE'})).toHaveAttribute('aria-pressed','true');expect(screen.getByRole('searchbox')).toBe(search);expect(search).toHaveValue('Retain local search');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));expect(screen.getByLabelText('Dynamic historical side')).toHaveValue('PE');expect(screen.getByLabelText('Context outcome')).toHaveValue('CONTEXT_UNAVAILABLE');expect(screen.getByRole('region',{name:'Dynamic candle research table'})).toHaveAttribute('tabindex','0');expect(post).not.toHaveBeenCalled();
});
it('shares recorded-history side filters with the original Current buttons',()=>{
 render(<StepUpObservedHistory day={day} mode="unified"/>);const side=screen.getByLabelText('Historical signal side'),controls=side.parentElement!;fireEvent.change(side,{target:{value:'CE'}});fireEvent.change(screen.getByRole('searchbox',{name:'Search historical signals'}),{target:{value:'Retained search'}});
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));expect(within(controls).getByRole('button',{name:'CE'})).toHaveAttribute('aria-pressed','true');fireEvent.click(within(controls).getByRole('button',{name:'PE'}));
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));expect(screen.getByLabelText('Historical signal side')).toHaveValue('PE');expect(screen.getByRole('searchbox',{name:'Search historical signals'})).toHaveValue('Retained search');expect(post).not.toHaveBeenCalled();
});
