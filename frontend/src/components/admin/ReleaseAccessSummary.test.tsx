import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,cleanup} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ReleaseAccessSummary} from './ReleaseAccessSummary';
const api=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../utils/api',()=>({api}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
function show(userId='member'){
 render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}>
  <ReleaseAccessSummary userId={userId} onEdit={()=>{}}/>
 </QueryClientProvider>);
}
it('reports view and fetch separately for active selected user',async()=>{
 api.get.mockResolvedValue({user_id:'member',active:true,administrator:false,revision:3,
  sections:{releases:{visible:true,grants:[{action:'refresh',resource_id:'own',expires_at_ms:null}]}}});
 show();
 expect((await screen.findAllByText('Enabled',{selector:'strong'}))).toHaveLength(2);
 expect(api.get).toHaveBeenCalledWith('/api/v1/auth/users/member/configuration-access');
});
it('does not infer permissions from another user or a missing section',async()=>{
 api.get.mockResolvedValue({user_id:'another',active:true,administrator:false,revision:1,sections:{}});
 show();
 expect((await screen.findAllByText('Unverified',{selector:'strong'}))).toHaveLength(2);
});
