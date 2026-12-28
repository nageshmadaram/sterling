import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {EnginePositionsPane} from '../EnginePositionsPane';
import {useEditionStore} from '../../../studio/editionStore';
const query=vi.hoisted(()=>({data:undefined as {positions:never[]}|undefined,isLoading:false,isError:true,isFetching:false,error:{status:503},refetch:vi.fn()}));
vi.mock('../../../hooks/useSterlingKiteEngine',()=>({useEngineOpenPositions:()=>query,useEngineSignals:()=>({data:{rows:[]}}),useCloseEnginePosition:()=>({mutate:vi.fn()})}));
vi.mock('../../../hooks/useKite',()=>({useKiteLtp:()=>({data:{}})}));
beforeEach(()=>{query.data=undefined;query.isError=true;query.error={status:503};query.refetch.mockClear();useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));});
afterEach(cleanup);
it('distinguishes a failed read from a verified empty inventory and retries the existing query',()=>{
 const view=render(<EnginePositionsPane/>);expect(screen.getByRole('alert')).toHaveTextContent('Engine positions unavailable');expect(screen.queryByText('No engine positions tracked')).not.toBeInTheDocument();fireEvent.click(screen.getByRole('button',{name:'Retry'}));expect(query.refetch).toHaveBeenCalledTimes(1);
 query.isError=false;query.data={positions:[]};view.rerender(<EnginePositionsPane/>);expect(screen.queryByRole('alert')).not.toBeInTheDocument();expect(screen.getByText('No engine positions tracked')).toBeInTheDocument();
});
it('shows denied access without offering a retry or claiming an empty account',()=>{
 query.error={status:403};render(<EnginePositionsPane/>);expect(screen.getByRole('alert')).toHaveTextContent('Access unavailable');expect(screen.queryByRole('button',{name:'Retry'})).not.toBeInTheDocument();expect(screen.queryByText('No engine positions tracked')).not.toBeInTheDocument();
});
it('does not treat a response without its inventory array as a verified empty account',()=>{
 query.isError=false;query.data={} as never;render(<EnginePositionsPane/>);expect(screen.getByRole('alert')).toHaveTextContent('Engine positions unavailable');expect(screen.queryByText('No engine positions tracked')).not.toBeInTheDocument();
});
it('hides cached records when Studio access is denied without changing the cached response',()=>{
 query.error={status:403};const cached={positions:[{symbol:'SAVED-PRIVATE',exchange:'NFO'}]};query.data=cached as never;render(<EnginePositionsPane/>);expect(screen.getByRole('alert')).toHaveTextContent('Access unavailable');expect(screen.queryByText('SAVED-PRIVATE')).not.toBeInTheDocument();expect(screen.queryByRole('table')).not.toBeInTheDocument();expect(query.data).toBe(cached);
});
it('retains the original Current rendering for an unsuccessful read',()=>{
 useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}}));render(<EnginePositionsPane/>);expect(screen.queryByRole('alert')).not.toBeInTheDocument();expect(screen.getByText('No engine positions tracked')).toBeInTheDocument();
});
