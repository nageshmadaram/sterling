import React from 'react';
import {beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {KiteAccessTokenPanel} from '../KiteAccessTokenPanel';

const requests=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:requests}));

beforeEach(()=>{
 cleanup();requests.get.mockReset();requests.post.mockReset();
 Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:vi.fn(async()=>{})}});
});
 
it('never requests a raw token when the connected account card is merely displayed',async()=>{
 requests.get.mockResolvedValue({configured:true});
 render(<KiteAccessTokenPanel accountId="owner-1"/>);
 await screen.findByRole('button',{name:'Reveal token'});
 expect(requests.get).toHaveBeenCalledWith('/api/v1/kite/accounts/owner-1/session-token-mfa');
 expect(requests.post).not.toHaveBeenCalled();
 expect(screen.getByLabelText('Masked access token')).toBeInTheDocument();
 expect(screen.getByRole('button',{name:'Copy'})).toBeDisabled();
});

it('requires a fresh code, masks token by default and clears it on window blur',async()=>{
 requests.get.mockResolvedValue({configured:true});
 requests.post.mockImplementation(async(path:string)=>{
  if(path.endsWith('/challenge'))return {challenge_id:'challenge-opaque-0123456789012345678901234567'};
  return {access_token:'opaque-active-kite-secret',expires_at_ms:1890000000000};
 });
 render(<KiteAccessTokenPanel accountId="owner-1"/>);
 await screen.findByRole('button',{name:'Reveal token'});
 expect(screen.getByRole('button',{name:'Reveal token'})).toBeDisabled();
 fireEvent.change(screen.getByLabelText('Authenticator code for token access'),{target:{value:'123456'}});
 fireEvent.click(screen.getByRole('button',{name:'Reveal token'}));
 await waitFor(()=>expect(screen.getByLabelText('Kite access token value')).toHaveValue('opaque-active-kite-secret'));
 const input=screen.getByLabelText('Kite access token value');
 expect(input).toHaveAttribute('type','password');
 expect(requests.post).toHaveBeenNthCalledWith(1,'/api/v1/kite/accounts/owner-1/session-token/challenge',{});
 expect(requests.post).toHaveBeenNthCalledWith(2,'/api/v1/kite/accounts/owner-1/session-token/reveal',{code:'123456',challenge_id:'challenge-opaque-0123456789012345678901234567'});
 expect(screen.getByRole('button',{name:'Copy'})).toBeEnabled();
 fireEvent.click(screen.getByRole('button',{name:'Show'}));
 expect(input).toHaveAttribute('type','text');
 fireEvent(window,new Event('blur'));
 expect(screen.queryByLabelText('Kite access token value')).toBeNull();
 expect(screen.getByRole('button',{name:'Copy'})).toBeDisabled();
});

it('requires password-confirmed authenticator setup before token reveal',async()=>{
 requests.get.mockResolvedValue({configured:false});
 requests.post.mockImplementation(async(path:string)=>{
  if(path.endsWith('/enroll'))return {secret:'BASE32MANUALSETUPKEY',expires_in_s:600};
  return {configured:true};
 });
 render(<KiteAccessTokenPanel accountId="owner-1"/>);
 await screen.findByRole('button',{name:'Set up authenticator'});
 expect(screen.queryByRole('button',{name:'Reveal token'})).toBeNull();
 fireEvent.change(screen.getByLabelText('Current Sterling password for token setup'),{target:{value:'not-real-password'}});
 fireEvent.click(screen.getByRole('button',{name:'Set up authenticator'}));
 expect(await screen.findByTestId('kite-mfa-setup-key')).toHaveTextContent('BASE32MANUALSETUPKEY');
 expect(requests.post).toHaveBeenCalledWith('/api/v1/kite/accounts/owner-1/session-token-mfa/enroll',{current_password:'not-real-password'});
 fireEvent.change(screen.getByLabelText('Authenticator code for token access'),{target:{value:'123456'}});
 fireEvent.click(screen.getByRole('button',{name:'Confirm authenticator'}));
 await screen.findByRole('button',{name:'Reveal token'});
 expect(screen.queryByTestId('kite-mfa-setup-key')).toBeNull();
});

it('never reveals or copies token when server refuses MFA',async()=>{
 requests.get.mockResolvedValue({configured:true});
 requests.post.mockRejectedValue(new Error('403'));
 render(<KiteAccessTokenPanel accountId="owner-1"/>);
 await screen.findByRole('button',{name:'Reveal token'});
 fireEvent.change(screen.getByLabelText('Authenticator code for token access'),{target:{value:'111111'}});
 fireEvent.click(screen.getByRole('button',{name:'Reveal token'}));
 expect(await screen.findByText(/Token reveal denied/)).toBeInTheDocument();
 expect(screen.queryByLabelText('Kite access token value')).toBeNull();
 expect(screen.getByRole('button',{name:'Copy'})).toBeDisabled();
});

it('does not display a late token response after the overlay loses focus',async()=>{
 requests.get.mockResolvedValue({configured:true});
 let completeReveal:(value:{access_token:string;expires_at_ms:number|null})=>void=()=>{};
 requests.post.mockImplementation(async(path:string)=>{
  if(path.endsWith('/challenge'))return {challenge_id:'opaque-reveal-challenge-01234567890123456789012345'};
  return await new Promise(resolve=>{completeReveal=resolve;});
 });
 render(<KiteAccessTokenPanel accountId="owner-1"/>);
 await screen.findByRole('button',{name:'Reveal token'});
 fireEvent.change(screen.getByLabelText('Authenticator code for token access'),{target:{value:'123456'}});
 fireEvent.click(screen.getByRole('button',{name:'Reveal token'}));
 await waitFor(()=>expect(requests.post).toHaveBeenCalledTimes(2));
 fireEvent(window,new Event('blur'));
 completeReveal({access_token:'must-not-reappear',expires_at_ms:null});
 await waitFor(()=>expect(screen.getByRole('button',{name:'Reveal token'})).toBeEnabled());
 expect(screen.queryByLabelText('Kite access token value')).toBeNull();
 expect(screen.getByRole('button',{name:'Copy'})).toBeDisabled();
});

it('does not send a reveal request if the card loses focus after challenge creation',async()=>{
 requests.get.mockResolvedValue({configured:true});
 let finishChallenge:(value:{challenge_id:string})=>void=()=>{};
 requests.post.mockImplementation(async()=>await new Promise(resolve=>{finishChallenge=resolve;}));
 render(<KiteAccessTokenPanel accountId="owner-1"/>);
 await screen.findByRole('button',{name:'Reveal token'});
 fireEvent.change(screen.getByLabelText('Authenticator code for token access'),{target:{value:'123456'}});
 fireEvent.click(screen.getByRole('button',{name:'Reveal token'}));
 await waitFor(()=>expect(requests.post).toHaveBeenCalledTimes(1));
 fireEvent(window,new Event('blur'));
 finishChallenge({challenge_id:'opaque-challenge-01234567890123456789012345'});
 await waitFor(()=>expect(screen.getByRole('button',{name:'Reveal token'})).toBeEnabled());
 expect(requests.post).toHaveBeenCalledTimes(1);
});
