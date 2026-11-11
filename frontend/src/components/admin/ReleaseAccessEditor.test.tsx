import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {AccessEditor} from './AccessEditor';
import {resetDraftGuard} from '../kite/config/unsavedDraftGuard';
const api=vi.hoisted(()=>({get:vi.fn(),put:vi.fn()}));
vi.mock('../../utils/api',()=>({api}));
afterEach(()=>{cleanup();resetDraftGuard();vi.clearAllMocks();});
it('administrator can grant viewer and time-bounded safe fetch separately',async()=>{
 const config={user_id:'member',revision:2,active:true,administrator:false,sections:{
  brokers:{visible:false,grants:[]},telegram:{visible:false,grants:[]},integrations:{visible:false,grants:[]},releases:{visible:false,grants:[]},
 }};
 api.get.mockImplementation(async(path:string)=>path.endsWith('/features')
  ? {user_id:'member',revision:2,features:{kite:false,radio:true,tv:true},visibility:{kite:true,radio:true,tv:true}} : config);
 api.put.mockResolvedValue({...config,revision:3,sections:{...config.sections,releases:{visible:true,grants:[{action:'refresh',resource_id:'own',expires_at_ms:null}]}}});
 render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><AccessEditor userId="member"/></QueryClientProvider>);
 fireEvent.click(await screen.findByRole('checkbox',{name:'Allow Release Control viewing'}));
 fireEvent.click(screen.getByRole('checkbox',{name:'Request safe release fetch'}));
 fireEvent.change(screen.getByLabelText('Safe fetch permission expiration'),{target:{value:'2030-01-01T10:00'}});
 fireEvent.click(screen.getByRole('button',{name:'Save Release Control permissions'}));
 await waitFor(()=>expect(api.put).toHaveBeenCalledWith('/api/v1/auth/users/member/configuration-access',{
  section:'releases',visible:true,expected_revision:2,
  grants:[{action:'refresh',resource_id:'own',expires_at_ms:new Date('2030-01-01T10:00').getTime()}],
 }));
});
