import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,render,screen} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {StepUpQualifiedPane} from './StepUpQualifiedPane';
import {useEditionStore} from '../../../studio/editionStore';
import {api} from '../../../utils/api';
vi.mock('../../../utils/api',()=>({api:{get:vi.fn(),post:vi.fn()}}));
vi.mock('../../../hooks/useKite',()=>({useKiteStatus:()=>({data:{account_id:'qa-read-only',connected:true}})}));
vi.mock('../../../store/useViewStore',()=>({useIsSimulation:()=>false}));
const clients:QueryClient[]=[];
const snapshot={signal_source:'original',mode:'unified',market_open:true,live_execution:false,watches:[],original_ticker:null,fresh_count:0,reference_count:0,classification_issue:null,reason:null,evaluated_at:'2026-12-29T10:00:00+05:30',unified:{}};
beforeEach(()=>{vi.resetAllMocks();vi.spyOn(Date,'now').mockReturnValue(Date.parse('2026-12-29T10:00:00+05:30'));useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));vi.mocked(api.get).mockResolvedValue(snapshot as never);});
afterEach(()=>{cleanup();clients.splice(0).forEach(c=>c.clear());vi.restoreAllMocks();});
function show(cached?:unknown){const client=new QueryClient({defaultOptions:{queries:{retry:false}}});clients.push(client);if(cached)client.setQueryData(['stepup-original-scan','qa-read-only','unified'],cached);render(<QueryClientProvider client={client}><StepUpQualifiedPane mode="unified"/></QueryClientProvider>);}
it('does not turn missing ticker evidence into an empty-watch conclusion in Studio',async()=>{show();expect(await screen.findByText('Ticker evidence unavailable; no cached watches are shown.')).toBeInTheDocument();expect(screen.queryByText('No currently qualified watches.')).not.toBeInTheDocument();expect(vi.mocked(api.get).mock.calls[0][0]).toBe('/api/v1/stepup/dynamic-scan?account_id=qa-read-only&source=original&mode=unified&snapshot_only=true');expect(api.post).not.toHaveBeenCalled();});
it('keeps Current missing-ticker wording unchanged',async()=>{useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}}));show();expect(await screen.findByText('No currently qualified watches.')).toBeInTheDocument();expect(screen.queryByText('Ticker evidence unavailable; no cached watches are shown.')).not.toBeInTheDocument();});
it('keeps the existing failed-read guard and never renders cached watches after a read error',async()=>{let reject!:(reason:unknown)=>void;vi.mocked(api.get).mockImplementation(()=>new Promise((_resolve,r)=>reject=r) as never);const cached={...snapshot,original_ticker:{expected:1,supported:1,observed:1,unsupported:{},feed_blocked:false,raw_watch_count:1},watches:[{key:'NSE:SCHEMA-CONTRACT',symbol:'SCHEMA-CONTRACT',sector:null,watch_side:'CE',ltp:0,entry:0,stop:0,target:0,reward_risk:0,received_at:'2026-12-29T10:00:00+05:30',trigger_time:'10:00:00'}]};show(cached);expect(screen.getByRole('article',{name:'SCHEMA-CONTRACT CE underlying watch'})).toBeInTheDocument();await act(async()=>reject(new Error('Isolated read failure')));expect(await screen.findByText('Scanner unavailable; no cached watches are shown.')).toBeInTheDocument();expect(screen.queryByRole('article')).not.toBeInTheDocument();expect(clients.at(-1)?.getQueryData(['stepup-original-scan','qa-read-only','unified'])).toBe(cached);expect(api.post).not.toHaveBeenCalled();});
