import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {GitHubAccountConnection,safeGitHubAuthorizationUrl} from '../GitHubAccountConnection';

const mock=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),delete:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:mock}));
let client:QueryClient;
const show=()=>render(<QueryClientProvider client={client}><GitHubAccountConnection/></QueryClientProvider>);
beforeEach(()=>{
 client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 mock.get.mockReset();mock.post.mockReset();mock.delete.mockReset();
 history.replaceState({},'','/github?view=setup');
});
afterEach(()=>{cleanup();client.clear();history.replaceState({},'','/');});

it('accepts only GitHub HTTPS authorization with expected PKCE and exact callback',()=>{
 const query=new URLSearchParams({
  client_id:'Iv1.syntheticClient',state:'s'.repeat(43),
  code_challenge:'p'.repeat(43),code_challenge_method:'S256',
  redirect_uri:'https://www.sterlinghq.me/api/v1/ops/github-connection/callback',
 });
 const good='https://github.com/login/oauth/authorize?'+query;
 expect(safeGitHubAuthorizationUrl(good)).toBe(true);
 for(const bad of [
  good.replace('github.com','github.attacker.test'),
  good.replace('https://','http://'),
  good.replace('S256','plain'),
  good.replace('www.sterlinghq.me','evil.test'),
  good.replace('s'.repeat(43),'short'),
  'javascript:alert(1)',
 ])expect(safeGitHubAuthorizationUrl(bad)).toBe(false);
});
it('shows one user-owned authorization action, no PEM or admin registration',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:true,can_connect:true,access_allowed:true});
 mock.post.mockRejectedValue(new Error('offline'));
 show();
 expect(await screen.findByRole('button',{name:'Continue with GitHub'})).toBeEnabled();
 expect(screen.queryByLabelText('GitHub App private-key file (.pem)')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Continue with GitHub'}));
 await waitFor(()=>expect(mock.post).toHaveBeenCalledWith('/api/v1/ops/github-connection/start',{}));
 expect(await screen.findByRole('alert')).toHaveTextContent('GitHub authorization could not start');
});
it('connected user sees only own handle and can disconnect own credentials',async()=>{
 mock.get.mockResolvedValueOnce({connected:true,configured:true,can_connect:true,access_allowed:true,login:'alice'})
   .mockResolvedValue({connected:false,configured:true,can_connect:true,access_allowed:true});
 mock.delete.mockResolvedValue({connected:false});
 show();
 expect(await screen.findByText('@alice')).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Disconnect GitHub'}));
 await waitFor(()=>expect(mock.delete).toHaveBeenCalledWith('/api/v1/ops/github-connection'));
 expect(await screen.findByText(/GitHub disconnected from your Sterling account/)).toBeInTheDocument();
});
it('fails closed for users without Releases permission and missing operator configuration',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:true,can_connect:false,access_allowed:false});
 show();expect(await screen.findByText(/Ask your Sterling administrator/)).toBeVisible();
 expect(screen.queryByRole('button',{name:'Continue with GitHub'})).toBeNull();
 cleanup();client.clear();
 client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 mock.get.mockResolvedValue({connected:false,configured:false,can_connect:false,access_allowed:true});
 show();
 expect(await screen.findByText(/not yet configured on the Sterling server/)).toBeVisible();
 expect(screen.queryByRole('button',{name:'Continue with GitHub'})).toBeNull();
});
